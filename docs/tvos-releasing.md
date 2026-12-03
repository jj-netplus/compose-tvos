# Releasing the tvOS fork

A release is six parts published under `ch.netplus.tv` on Maven Central:

| Part | Source | Coordinates |
| --- | --- | --- |
| core | this repository | `ch.netplus.tv.compose.*`, `ch.netplus.tv.androidx.*` |
| settings plugin | `tvos/gradle-plugin` | `ch.netplus.tv:compose-tvos`, plugin id `ch.netplus.tv.compose-tvos` |
| Compose Gradle plugin | JetBrains/compose-multiplatform + patch | `ch.netplus.tv.compose:compose-gradle-plugin` |
| Compose Resources | JetBrains/compose-multiplatform + patch | `ch.netplus.tv.compose.components:components-resources` |
| Coil | coil-kt/coil + patch | `ch.netplus.tv.coil3:*` |
| Koin | InsertKoinIO/koin + patch | `ch.netplus.tv.koin:koin-compose`, `koin-compose-viewmodel` |

The core modules carry the JetBrains version they stand in for plus the fork revision as a
fourth number (1.13.0 revision 1 is 1.13.0.1); the companions carry the upstream version as it
is, and the settings plugin has its own. Publishing is manual: no workflow uploads anything,
and the two Central entry points refuse to run in CI. A published version can never be
replaced or removed, which is what the revision is for: see
[Releasing a fix of the fork](#releasing-a-fix-of-the-fork).

Requirements: macOS, Xcode with the tvOS SDK, a JDK 21 in `JAVA_HOME`, Python 3, GnuPG with
the release key in the local keyring.

## 1. Pin the versions

The ledger names the JetBrains version of every library group of one Compose Multiplatform
release, and records what upstream already ships for tvOS. The versions come from the
"Dependencies" table of the JetBrains release notes.

```bash
python3 scripts/ledger.py generate --cmp 1.13.0 --kotlin 2.4.20 \
  --lib COMPOSE=1.13.0 --lib COMPOSE_MATERIAL3=1.13.0 \
  --lib COMPOSE_MATERIAL3_ADAPTIVE=1.4.0-alpha01 \
  --lib NAVIGATION=2.10.0 --lib NAVIGATION_3=1.2.0 --lib NAVIGATION_EVENT=1.1.0 \
  --out scripts/release-ledger/1.13.0.json
python3 scripts/publish_set.py --ledger scripts/release-ledger/1.13.0.json
```

`publish_set.py` prints what the core will publish: every artifact upstream has no usable
tvOS variant for, minus the ones already on Central. `generate` starts the ledger at
`forkRevision` 1 (`--revision` sets another).

The settings plugin ships the table from JetBrains versions to fork versions. Regenerate it
whenever a ledger is added or its revision moves, and commit both:

```bash
python3 scripts/ledger.py mappings scripts/release-ledger/*.json \
  --out tvos/gradle-plugin/src/main/resources/ch/netplus/tv/compose/tvos/fork-versions.json
```

The companions are pinned in `tvos/companions/versions.sh`; see `tvos/README.md` to bump one.

## 2. Build everything into one local repository

```bash
tvos/build-all.sh --repo ~/compose-tvos-maven --ledger scripts/release-ledger/1.13.0.json
```

Nothing is signed at this stage. `--only core,plugin,...` rebuilds a subset; the arguments
after `--` go to the core build (memory settings, `--max-workers`).

## 3. Test a real project against it

Point a consumer at the repository, ahead of Maven Central, in both `pluginManagement` and
`dependencyResolutionManagement`:

```kotlin
maven {
    url = uri("/Users/me/compose-tvos-maven")
    content { includeGroupByRegex("ch\\.netplus\\.tv.*") }
}
```

Compile and link its tvOS target, then run it on an Apple TV: the simulator does not replay
a Siri Remote swipe. A module rebuilt at the same version is read again by the consumer only
with `--refresh-dependencies`.

## 4. Bundle and upload

```bash
bash scripts/release-central.sh --repo ~/compose-tvos-maven \
  --ledger scripts/release-ledger/1.13.0.json --key <gpg key id>
```

This verifies the ledger against Maven Central, runs the script tests, and writes
`build/central-bundle.zip`: the files step 3 tested, with a placeholder `-javadoc.jar` where
Central wants one, a detached signature and checksums per file. Versions Central already has
are left out, so a later release that only moves one part bundles only that part. gpg asks
its agent for the passphrase; no key or passphrase passes through the scripts.

`python3 scripts/central_bundle.py --repo <dir> --check-only` lists the bundle without
signing anything.

Uploading needs the Portal's user token (`CENTRAL_TOKEN`, base64 of `username:password`):

```bash
CENTRAL_TOKEN=... bash scripts/release-central.sh --repo ~/compose-tvos-maven \
  --ledger scripts/release-ledger/1.13.0.json --key <gpg key id> --publish
```

Central validates the deployment and then waits: publish or drop it from
<https://central.sonatype.com/publishing/deployments>. `--automatic` publishes right after
validation instead. The upload is never retried: after a timeout, check the Portal, then
resume polling with `python3 scripts/publish-central.py --deployment-id <id>`.

After the release, `python3 scripts/ledger.py verify --update <ledger>` records the new
`forkOnCentral` state; commit it and tag the release.

## Releasing a fix of the fork

A change of the fork between two upstream releases is published as the next revision:

1. Raise `forkRevision` in the ledger of that release, regenerate the plugin's table (step 1)
   and raise the plugin version in `tvos/gradle-plugin/gradle.properties`.
2. `tvos/build-all.sh --only core,plugin` into a fresh repository, test a project against it,
   then bundle and upload as above. The whole core is published again at the new revision,
   so every module of one revision comes from one commit; the companions are not rebuilt.
3. A project gets the fix by moving to the new plugin version. It keeps requesting the same
   JetBrains version.

## Checks for release tooling changes

```bash
python3 -m unittest discover -s scripts/tests -v
bash -n scripts/release-central.sh scripts/publish-tvos-fork.sh tvos/build-all.sh
(cd tvos/gradle-plugin && ./gradlew test)
```

Source documentation: [Sonatype Publisher API](https://central.sonatype.org/publish/publish-portal-api/).
