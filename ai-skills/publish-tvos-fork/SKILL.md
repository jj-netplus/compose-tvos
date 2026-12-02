---
name: publish-tvos-fork
description: Use when building or releasing the tvOS fork (ch.netplus.tv coordinates) — building the core and its companions into a local Maven repository, testing a consumer against it, preparing the signed Maven Central bundle, or diagnosing a publish failure.
version: 2.0.0
---

The procedure is `docs/tvos-releasing.md`; the companions (Compose Gradle plugin, Resources,
Coil, Koin) are described in `tvos/README.md`. Read both before running anything.

## The four steps

1. **Ledger** — `scripts/ledger.py generate ...` pins the JetBrains version of every library
   group; `scripts/publish_set.py --ledger <json>` shows what the core will publish.
2. **Build** — `tvos/build-all.sh --repo <dir> --ledger <json>` builds every part, unsigned,
   into one local Maven repository. `--only <part>` rebuilds a subset.
3. **Test** — a consumer project resolves `ch.netplus.tv.*` from that directory, compiles and
   links its tvOS target, and runs on an Apple TV.
4. **Bundle** — `scripts/release-central.sh --repo <dir> --ledger <json>` signs and zips the
   tested files. Only `--publish`, on an explicit human request, uploads.

## Rules

- Never upload, and never pass `--publish`, without the maintainer asking for that upload:
  a version on Maven Central cannot be replaced or removed.
- Never read, print or store a signing key, a passphrase or `CENTRAL_TOKEN`. gpg signs from
  the local keyring through its agent.
- Publishing the core needs `--no-configuration-cache` and every
  `-Pjetbrains.publication.version.<KEY>` on each invocation: `publish-tvos-fork.sh` passes
  them from the ledger. A key without a version silently publishes `9999.0.0-SNAPSHOT`.
- One heavy Gradle build at a time: the core build alone needs most of a 16 GB machine.

## Failures seen

| Symptom | Cause |
| --- | --- |
| A consumer still reports a fork module as missing after it was published | Gradle caches a file repository per version: rerun the consumer with `--refresh-dependencies` |
| Published metadata names a version like `source set fooVersion` | a `build-fork.gradle` uses a `$fooVersion` it does not define; Groovy creates a source set of that name instead of failing |
| `Unresolved reference` in Coil's `buildSrc` | the Compose Gradle plugin pin moved past what that Coil release supports (`tvos/README.md`) |
| `publish_set.py`: "no jetbrainsVersion for KEY" | the build registers a library key the ledger lacks: regenerate the ledger with `--lib KEY=...` |
