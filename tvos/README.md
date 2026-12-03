# tvOS fork: what lives outside the core

```
tvos/
  gradle-plugin/      the ch.netplus.tv.compose-tvos settings plugin (its own Gradle build)
  companions/         upstream releases the fork re-publishes with tvOS targets
    versions.sh       the upstream tag of each
    <name>.patch      the fork's change on top of that tag
  build-all.sh        builds the core and all of the above into one local Maven repository
  no-sign.gradle      init script: local builds publish unsigned
```

`docs/tvos-releasing.md` is the release procedure. This page covers the companions.

## Why patches

compose-multiplatform, Coil and Koin need a few dozen lines each: tvOS targets, the fork's
coordinates, the settings plugin applied to their own build. A patch on a public upstream
tag keeps that reviewable in one file and avoids three more forked repositories.
`build-all.sh` clones the tag into `build/tvos-companions/<name>` and applies the patch.

## Bumping a companion

1. Set the new tag in `companions/versions.sh`.
2. Check the tag out in a scratch clone and apply the current patch with
   `git apply -3 tvos/companions/<name>.patch`; resolve what no longer applies.
3. Build that part: `tvos/build-all.sh --repo <dir> --only <part>`.
4. Regenerate the patch from the scratch clone: `git diff --binary <tag> > <name>.patch`.

## Known pins

- Coil 3.6.3 builds its libraries against Compose 1.13.0 but keeps the Compose Gradle plugin
  at 1.12.0: its `buildSrc` uses a task the 1.13.0 plugin removed.
- Koin 4.2.2 is built with Kotlin 2.3.20, which cannot read Compose 1.13 klibs. Its two
  Compose modules are compiled against the last `dev.sajidali` Compose 1.12.0 artifacts on
  Maven Central; what they publish only names `org.jetbrains.compose` and `io.insert-koin`
  coordinates, which the settings plugin redirects in the consumer. This goes away with the
  first Koin release on Kotlin 2.4.
