#!/usr/bin/env python3
"""Turns a local Maven repository into a signed Maven Central Portal bundle.

Every part of the fork (core, settings plugin, Compose Gradle plugin, Resources, Coil, Koin)
publishes unsigned into one local repository, the one a consumer project is tested against.
This script packages exactly those files: it copies the ch.netplus.tv tree to a staging
directory, adds what Central requires, signs with the local gpg keyring and zips.

  central_bundle.py --repo <maven repo dir> [--out build/central-bundle.zip]
                    [--key <gpg key id>] [--check-only] [--include-published]

It never uploads: scripts/publish-central.py does, on an explicit human run.

Per component (one directory holding <artifact>-<version>.pom):
  - a SNAPSHOT or -dev version is refused;
  - a version already on Maven Central is left out (a published version is immutable),
    unless --include-published asks for the full view;
  - the POM must carry name, description, url, licenses, developers and scm;
  - a component that is not pom-packaged must have a -sources.jar, and gets a placeholder
    -javadoc.jar when it has none (Central checks the file is there, not what it holds);
  - every file gets a detached .asc signature and .md5 / .sha1 checksums.

--check-only stops before signing and reports what the bundle would hold. The signing key
never passes through this script: gpg asks its agent for the passphrase.
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
import zipfile

CENTRAL = "https://repo1.maven.org/maven2"
NAMESPACE_DIR = os.path.join("ch", "netplus", "tv")
SIDE_FILES = (".asc", ".md5", ".sha1", ".sha256", ".sha512")
REQUIRED_POM_TAGS = ("name", "description", "url", "licenses", "developers", "scm")
JAVADOC_NOTE = (
    "No API documentation is generated for this Kotlin/Native or resource-only artifact.\n"
    "This placeholder exists because Maven Central requires a -javadoc.jar per component.\n")
USER_AGENT = "compose-tvos-bundle"


def die(msg):
    sys.stderr.write("central_bundle.py: error: %s\n" % msg)
    sys.exit(1)


def on_central(rel_pom):
    url = "%s/%s" % (CENTRAL, rel_pom.replace(os.sep, "/"))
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


def components(repo):
    """Yields (directory relative to the repo, artifact, version) per published component."""
    root = os.path.join(repo, NAMESPACE_DIR)
    if not os.path.isdir(root):
        die("%s holds no %s tree" % (repo, NAMESPACE_DIR.replace(os.sep, ".")))
    for dirpath, _, files in sorted(os.walk(root)):
        version = os.path.basename(dirpath)
        artifact = os.path.basename(os.path.dirname(dirpath))
        if "%s-%s.pom" % (artifact, version) in files:
            yield os.path.relpath(dirpath, repo), artifact, version


def payload_files(directory, artifact, version):
    prefix = "%s-%s" % (artifact, version)
    return sorted(
        f for f in os.listdir(directory)
        if f.startswith(prefix) and not f.endswith(SIDE_FILES))


def check_pom(path):
    with open(path, encoding="utf-8") as fh:
        pom = fh.read()
    missing = [t for t in REQUIRED_POM_TAGS if not re.search(r"<%s>" % t, pom)]
    return missing, "<packaging>pom</packaging>" in pom


def write_stub_javadoc(path):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as jar:
        jar.writestr(zipfile.ZipInfo("README.txt", date_time=(1980, 1, 1, 0, 0, 0)), JAVADOC_NOTE)


def sign(path, key):
    cmd = ["gpg", "--batch", "--yes", "--armor", "--detach-sign"]
    if key:
        cmd += ["--local-user", key]
    result = subprocess.run(cmd + ["--output", path + ".asc", path], stderr=subprocess.PIPE, text=True)
    if result.returncode:
        die("gpg could not sign %s: %s" % (path, result.stderr.strip()))


def write_checksums(path):
    with open(path, "rb") as fh:
        data = fh.read()
    for algo in ("md5", "sha1"):
        with open("%s.%s" % (path, algo), "w") as fh:
            fh.write(hashlib.new(algo, data).hexdigest())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="local Maven repository the builds published into")
    ap.add_argument("--out", default=os.path.join("build", "central-bundle.zip"))
    ap.add_argument("--key", default=os.environ.get("TVOS_SIGNING_KEY_ID"),
                    help="gpg key id or fingerprint (default: $TVOS_SIGNING_KEY_ID, else gpg's default key)")
    ap.add_argument("--check-only", action="store_true", help="validate and list, sign nothing")
    ap.add_argument("--include-published", action="store_true",
                    help="keep components whose version is already on Maven Central")
    args = ap.parse_args()
    if os.environ.get("CI", "false") != "false" or os.environ.get("GITHUB_ACTIONS"):
        die("Maven Central bundles are prepared by hand, outside CI")

    repo = os.path.abspath(args.repo)
    selected, skipped, problems = [], [], []
    for rel_dir, artifact, version in components(repo):
        coordinate = "%s:%s:%s" % (
            os.path.dirname(os.path.dirname(rel_dir)).replace(os.sep, "."), artifact, version)
        directory = os.path.join(repo, rel_dir)
        pom_name = "%s-%s.pom" % (artifact, version)
        if "SNAPSHOT" in version or "-dev" in version:
            problems.append("%s: not a release version" % coordinate)
            continue
        if not args.include_published and on_central(os.path.join(rel_dir, pom_name)):
            skipped.append(coordinate)
            continue
        missing, pom_only = check_pom(os.path.join(directory, pom_name))
        if missing:
            problems.append("%s: POM lacks %s" % (coordinate, ", ".join(missing)))
        if not pom_only and "%s-%s-sources.jar" % (artifact, version) not in os.listdir(directory):
            problems.append("%s: no -sources.jar" % coordinate)
        selected.append((rel_dir, artifact, version, pom_only, coordinate))

    for coordinate in skipped:
        print("  already on Central, left out: %s" % coordinate)
    for _, _, _, _, coordinate in selected:
        print("  %s" % coordinate)
    print("%d component(s) to bundle, %d already on Central" % (len(selected), len(skipped)))
    if problems:
        die("the repository is not releasable:\n  " + "\n  ".join(problems))
    if not selected:
        die("nothing to bundle")
    if args.check_only:
        return

    out = os.path.abspath(args.out)
    staging = os.path.splitext(out)[0] + "-staging"
    if os.path.exists(staging):
        shutil.rmtree(staging)
    if os.path.exists(out):
        os.remove(out)
    bundled = []
    for rel_dir, artifact, version, pom_only, _ in selected:
        source, target = os.path.join(repo, rel_dir), os.path.join(staging, rel_dir)
        os.makedirs(target)
        for name in payload_files(source, artifact, version):
            shutil.copy2(os.path.join(source, name), os.path.join(target, name))
        javadoc = os.path.join(target, "%s-%s-javadoc.jar" % (artifact, version))
        if not pom_only and not os.path.exists(javadoc):
            write_stub_javadoc(javadoc)
        for name in payload_files(target, artifact, version):
            path = os.path.join(target, name)
            sign(path, args.key)
            write_checksums(path)
            rel = os.path.join(rel_dir, name)
            bundled += [rel, rel + ".asc", rel + ".md5", rel + ".sha1"]

    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as bundle:
        for rel in sorted(bundled):
            bundle.write(os.path.join(staging, rel), rel.replace(os.sep, "/"))
    print("wrote %s (%d files, %.1f MB)" % (out, len(bundled), os.path.getsize(out) / 1e6))
    print("Nothing uploaded. To publish this bundle: python3 scripts/publish-central.py --bundle %s" % out)


if __name__ == "__main__":
    main()
