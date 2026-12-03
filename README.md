# Compose Multiplatform for tvOS

A fork of [JetBrains/compose-multiplatform-core](https://github.com/JetBrains/compose-multiplatform-core)
that adds Apple tvOS (`tvosArm64`, `tvosSimulatorArm64`) to Compose Multiplatform, together
with the Gradle settings plugin that makes a project use it.

It continues the work of [Sajid Ali](https://github.com/sajidalidev): see [Credits](#credits).
It is unofficial: not affiliated with or endorsed by JetBrains or Google.

## Status

Maintained by net+ for its own Apple TV app, on the stable lines that app uses. There is no
release schedule and no support commitment. Pull requests are welcome.

Current line: **Compose Multiplatform 1.13.0** (Kotlin 2.4.20).

## Using it

Apply the settings plugin and keep the stock `org.jetbrains.compose.*` and
`org.jetbrains.androidx.*` coordinates:

```kotlin
// settings.gradle.kts
plugins {
    id("ch.netplus.tv.compose-tvos") version "2.0.0"
}
```

Then declare `tvosArm64()` / `tvosSimulatorArm64()` in the Kotlin Multiplatform modules. When a
tvOS configuration resolves, the plugin attaches the tvOS variants published by this fork
under `ch.netplus.tv.*`; every other target keeps resolving the official artifacts. It also
swaps the Compose Gradle plugin for the fork's build, which packages Compose Resources for
tvOS.

A project keeps requesting the JetBrains version. The fork publishes its build of it with a
revision of its own as a fourth number, so a fix of the fork can be released between two
upstream versions: `org.jetbrains.compose.foundation:foundation:1.13.0` gets its tvOS variant
from `ch.netplus.tv.compose.foundation:foundation:1.13.0.1`. The plugin ships that table, and a
newer revision comes with a newer plugin. What JetBrains already ships for tvOS (runtime,
lifecycle, savedstate, navigation-common and -runtime, window-core) is left alone. The
companions, which are upstream releases rebuilt with tvOS targets, keep the upstream version.

| Published under `ch.netplus.tv` | Stands in for | Version |
|---|---|---|
| `compose.{ui,foundation,animation,material,material3}` | `org.jetbrains.compose.*` 1.13.0 | 1.13.0.1 |
| `compose.material3.adaptive` | `org.jetbrains.compose.material3.adaptive` 1.4.0-alpha01 | 1.4.0-alpha01.1 |
| `androidx.navigation:navigation-compose` | `org.jetbrains.androidx.navigation` 2.10.0 | 2.10.0.1 |
| `androidx.navigation3:navigation3-ui` | `org.jetbrains.androidx.navigation3` 1.2.0 | 1.2.0.1 |
| `androidx.navigationevent:navigationevent-compose` | `org.jetbrains.androidx.navigationevent` 1.1.0 | 1.1.0.1 |
| `compose.components:components-resources` | `org.jetbrains.compose.components` | 1.13.0 |
| `coil3:*` | `io.coil-kt.coil3` | 3.6.3 |
| `koin:koin-compose`, `koin-compose-viewmodel` | `io.insert-koin` | 4.2.2 |

## What the fork changes

- A tvOS UIKit scene stack under `compose/ui/ui/src/tvosMain/.../scene/`, sharing the frame
  choreographer of the iOS one, and the sources both platforms share moved to `uiKitMain`.
- Siri Remote input: D-pad focus traversal, swipes turned into focus moves with momentum,
  `KeyEvent.isRepeat`, Menu routed to `Key.Back`, clickpad press told apart from a swipe.
  `KeyEvent.remoteSwipeContact` and `Modifier.onRemoteTap` expose the touch surface.
- A scene density squared for a screen read from the sofa.
- tvOS text input, opened by the Select press that starts an input session.
- tvOS `actual`s for foundation (clipboard, magnifier, text selection), `ui-text` font
  resolution, the default transitions of navigation-compose and navigation3's `NavDisplay`.
- `:demo-tvos`, a sample module that runs on the Apple TV simulator.

[TVOS.md](TVOS.md) describes the behaviours an app has to know about.

## Repository layout

| Path | Contents |
|---|---|
| the upstream tree | Compose Multiplatform core with the `[tvOS]` commits on top of an upstream release tag |
| `tvos/gradle-plugin` | the `ch.netplus.tv.compose-tvos` settings plugin |
| `tvos/companions` | patches that add tvOS to compose-multiplatform, Coil and Koin releases |
| `scripts/`, `tvos/build-all.sh` | build and release tooling |
| `ai-skills/` | runbooks: rebasing onto an upstream release, publishing |

A branch `tvos/<version>` sits on the upstream tag `v<version>`.

## Building

A JDK 21 in `JAVA_HOME`, Xcode with the tvOS SDK, Python 3:

```bash
tvos/build-all.sh --repo ~/compose-tvos-maven --ledger scripts/release-ledger/1.13.0.json
```

builds the core and every companion into a local Maven repository a project can resolve
from. [docs/tvos-releasing.md](docs/tvos-releasing.md) is the full procedure, up to Maven
Central.

## Credits

The tvOS port is the work of [Sajid Ali](https://github.com/sajidalidev): the tvOS scene stack,
the Siri Remote input and its swipe momentum, the tvOS `actual`s, the settings plugin and the
tvOS builds of the Compose Gradle plugin, Coil and Koin all come from his
[compose-multiplatform-core fork](https://github.com/sajidalidev/compose-multiplatform-core)
and its companion repositories, published under `dev.sajidali` up to Compose Multiplatform
1.12.0. His commits keep his authorship in this repository's history. net+ picked the fork up
from there: the move to 1.13.0, the `ch.netplus.tv` coordinates, and the changes its Apple TV
app needed.

## License

Same as upstream: [Apache License 2.0](LICENSE.txt). Copyright for the upstream code remains
with the Android Open Source Project and JetBrains s.r.o.
