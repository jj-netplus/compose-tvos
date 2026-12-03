#!/usr/bin/env python3
"""Generates and verifies the release ledger the tvOS fork publishes from.

A ledger pins one Compose Multiplatform release: the JetBrains version of every library group
the fork builds, and, for every artifact of those groups, what upstream already ships for tvOS
on Maven Central. scripts/publish_set.py derives the publish set from it, so nothing else in
this repository types a version.

  ledger.py generate --cmp 1.13.0 --kotlin 2.4.20 \\
      --lib COMPOSE=1.13.0 --lib COMPOSE_MATERIAL3=1.13.0 ... --out scripts/release-ledger/1.13.0.json
  ledger.py verify scripts/release-ledger/1.13.0.json
  ledger.py mappings scripts/release-ledger/*.json --out <fork-versions.json>

The library versions come from the "Dependencies" table of the JetBrains release notes
(https://github.com/JetBrains/compose-multiplatform/releases). `generate` enumerates the
artifacts from buildSrc-fork's JetBrainsPublication.kt and reads their Gradle module metadata
from Maven Central; `verify` regenerates the artifact list and fails when it differs, which
is how a ledger is refreshed after a publication (`forkOnCentral` flips to true).

The fork publishes each artifact at the JetBrains version plus `forkRevision` as a fourth
number (1.13.0 revision 1 is 1.13.0.1), so a fix of the fork can be released between two
upstream versions: raise `forkRevision` in the ledger and publish the core again. `mappings`
writes the table the settings plugin ships to turn a requested JetBrains version into that
fork version.

Per artifact:
  tvos.advertised  tvOS targets the upstream module metadata lists
  tvos.usable      those whose platform module really exists on Central
  forkOnCentral    whether the fork's twin is already published at its fork version
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

CENTRAL = "https://repo1.maven.org/maven2"
UPSTREAM_ROOT = "org.jetbrains"
FORK_ROOT = "ch.netplus.tv"
TVOS_TARGETS = ("tvos_arm64", "tvos_simulator_arm64")
PUBLICATION_KT = os.path.join(
    "buildSrc-fork", "public", "src", "main", "kotlin", "org", "jetbrains", "androidx", "build",
    "JetBrainsPublication.kt")
USER_AGENT = "compose-tvos-ledger"


def die(msg):
    sys.stderr.write("ledger.py: error: %s\n" % msg)
    sys.exit(1)


def fetch(url):
    """Returns the body, or None on 404. Any other failure aborts: a ledger is never guessed."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        die("%s answered HTTP %d" % (url, e.code))
    except urllib.error.URLError as e:
        die("%s: %s" % (url, e.reason))


def exists(url):
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30):
            return True
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        die("%s answered HTTP %d" % (url, e.code))
    except urllib.error.URLError as e:
        die("%s: %s" % (url, e.reason))


def module_url(group, artifact, version, ext="module"):
    return "%s/%s/%s/%s/%s-%s.%s" % (
        CENTRAL, group.replace(".", "/"), artifact, version, artifact, version, ext)


def registered_components(repo_root):
    """Returns [(library key, project path)] in declaration order, from buildSrc-fork."""
    path = os.path.join(repo_root, PUBLICATION_KT)
    try:
        with open(path) as fh:
            src = fh.read()
    except OSError:
        die("cannot read %s" % path)
    m = re.search(r"libraryToComponents[^=]*=\s*mapOf\((.*?)\n    \)", src, re.S)
    if not m:
        die("cannot parse libraryToComponents in %s" % path)
    out, key = [], None
    for line in m.group(1).splitlines():
        k = re.match(r'\s{8}"([A-Z0-9_]+)" to ', line)
        if k:
            key = k.group(1)
        for p in re.findall(r'"(:[a-z0-9:\-]+)"', line):
            if key and p.count(":") >= 2:
                out.append((key, p))
    if not out:
        die("no component found in %s" % path)
    return out


def coordinates_for(project_path, root):
    # Mirrors JetBrainsPublication.mavenGroupFor.
    parts = project_path.lstrip(":").split(":")
    if parts[0] == "compose":
        return "%s.compose.%s" % (root, ".".join(parts[1:-1])), parts[-1]
    return "%s.androidx.%s" % (root, ".".join(parts[:-1])), parts[-1]


def tvos_state(group, artifact, version):
    """Returns (published upstream, advertised targets, usable targets)."""
    body = fetch(module_url(group, artifact, version))
    if body is None:
        return False, [], []
    advertised, usable = [], []
    for variant in json.loads(body).get("variants", []):
        target = (variant.get("attributes") or {}).get("org.jetbrains.kotlin.native.target")
        if target not in TVOS_TARGETS or target in advertised:
            continue
        advertised.append(target)
        at = variant.get("available-at")
        if at is None:
            # Single-module layout: the klib sits next to the umbrella metadata.
            usable.append(target)
        elif exists(module_url(at["group"], at["module"], at["version"], "pom")):
            usable.append(target)
    return True, sorted(advertised), sorted(usable)


def fork_version(version, revision):
    """The version the fork publishes its build of JetBrains [version] at."""
    return "%s.%d" % (version, revision) if revision else version


def build(cmp_version, kotlin, versions, revision, repo_root, log=sys.stderr):
    components = registered_components(repo_root)
    keys = list(dict.fromkeys(k for k, _ in components))
    missing = [k for k in keys if k not in versions]
    if missing:
        die("no version given for: %s" % ", ".join(missing))
    unknown = [k for k in versions if k not in keys]
    if unknown:
        die("not a library this build registers: %s" % ", ".join(unknown))
    artifacts = []
    for key, path in components:
        version = versions[key]
        group, artifact = coordinates_for(path, UPSTREAM_ROOT)
        published, advertised, usable = tvos_state(group, artifact, version)
        if not published:
            die("%s:%s:%s is not on Maven Central: wrong version for %s?"
                % (group, artifact, version, key))
        fork_group, _ = coordinates_for(path, FORK_ROOT)
        entry = {
            "group": group,
            "artifact": artifact,
            "version": version,
            "library": key,
            "tvos": {"advertised": advertised, "usable": usable},
            "forkOnCentral": exists(
                module_url(fork_group, artifact, fork_version(version, revision))),
        }
        artifacts.append(entry)
        log.write("  %-64s tvOS upstream: %-9s fork on Central: %s\n" % (
            "%s:%s:%s" % (group, artifact, version),
            "usable" if usable else ("dangling" if advertised else "none"),
            "yes" if entry["forkOnCentral"] else "no"))
    return {
        "schema": 1,
        "cmpVersion": cmp_version,
        "kotlin": kotlin,
        "forkRevision": revision,
        "libraries": {k: {"jetbrainsVersion": versions[k]} for k in keys},
        "artifacts": artifacts,
    }


def version_mappings(ledgers):
    """`group:jetbrainsVersion -> forkVersion` for every group the fork builds an artifact of."""
    mappings = {}
    for ledger in ledgers:
        revision = ledger.get("forkRevision") or 0
        if not revision:
            continue
        for a in ledger["artifacts"]:
            if (a.get("tvos") or {}).get("usable"):
                continue
            key = "%s:%s" % (a["group"], a["version"])
            target = fork_version(a["version"], revision)
            if mappings.setdefault(key, target) != target:
                die("%s maps to both %s and %s" % (key, mappings[key], target))
    return {"schema": 2, "mappings": dict(sorted(mappings.items()))}


def dump(ledger, fh):
    json.dump(ledger, fh, indent=2)
    fh.write("\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo-root", default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    sub = ap.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="write a ledger from library versions")
    gen.add_argument("--cmp", required=True, help="Compose Multiplatform version, e.g. 1.13.0")
    gen.add_argument("--kotlin", required=True, help="Kotlin version the release is built with")
    gen.add_argument("--lib", action="append", default=[], metavar="KEY=VERSION",
                     help="JetBrains version of a library group (repeatable)")
    gen.add_argument("--revision", type=int, default=1,
                     help="fork revision appended to every published version (default 1)")
    gen.add_argument("--out", required=True)
    ver = sub.add_parser("verify", help="check a ledger against Maven Central")
    ver.add_argument("ledger")
    ver.add_argument("--update", action="store_true", help="rewrite the ledger when it differs")
    mapping = sub.add_parser("mappings", help="write the version table the settings plugin ships")
    mapping.add_argument("ledgers", nargs="+")
    mapping.add_argument("--out", required=True)
    mapping.add_argument("--check", action="store_true",
                         help="fail when --out differs instead of writing it")
    args = ap.parse_args()
    repo_root = os.path.abspath(args.repo_root)

    if args.command == "generate":
        versions = {}
        for item in args.lib:
            if "=" not in item:
                die("--lib expects KEY=VERSION, got %s" % item)
            key, version = item.split("=", 1)
            versions[key] = version
        if args.revision < 1:
            die("--revision starts at 1")
        ledger = build(args.cmp, args.kotlin, versions, args.revision, repo_root)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w") as fh:
            dump(ledger, fh)
        print("wrote %s (%d artifacts)" % (args.out, len(ledger["artifacts"])))
        return

    if args.command == "mappings":
        ledgers = []
        for path in args.ledgers:
            with open(path) as fh:
                ledgers.append(json.load(fh))
        text = json.dumps(version_mappings(ledgers), indent=2) + "\n"
        if args.check:
            with open(args.out) as fh:
                if fh.read() != text:
                    die("%s is out of date: rerun ledger.py mappings" % args.out)
            print("%s matches the ledgers" % args.out)
            return
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w") as fh:
            fh.write(text)
        print("wrote %s" % args.out)
        return

    with open(args.ledger) as fh:
        current = json.load(fh)
    versions = {k: v["jetbrainsVersion"] for k, v in (current.get("libraries") or {}).items()}
    fresh = build(current.get("cmpVersion"), current.get("kotlin"), versions,
                  current.get("forkRevision") or 0, repo_root)
    if fresh == current:
        print("%s matches Maven Central" % args.ledger)
        return
    if args.update:
        with open(args.ledger, "w") as fh:
            dump(fresh, fh)
        print("updated %s" % args.ledger)
        return
    die("%s differs from Maven Central (rerun with --update to refresh it)" % args.ledger)


if __name__ == "__main__":
    main()
