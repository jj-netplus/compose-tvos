package ch.netplus.tv.compose.tvos

import org.gradle.testkit.runner.GradleRunner
import org.junit.jupiter.api.io.TempDir
import java.io.File
import kotlin.test.Test
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/**
 * Regression test for the 1.4.0 shared-source-set metadata fix -- see
 * [TvosVariantInjectionRule.mapForkDependenciesToOfficial] for the mechanism, and
 * `docs/how-it-works.md`'s "Shared source sets and the visibility identity gate" section for
 * the root cause this addresses.
 *
 * Unlike every other functional test in this suite, this one cannot run against the synthetic
 * [ch.netplus.tv.compose.tvos.fixtures.FixtureRepo]: the defect this fix addresses lives inside
 * Kotlin Gradle Plugin's `SourceSetVisibilityProvider.getVisibleSourceSets`, which only runs
 * as part of a REAL `compileCommonMainKotlinMetadata` invocation (Kotlin's granular metadata
 * transformation) -- not during plain Gradle dependency-graph resolution, which is all
 * `FixtureRepo`'s zero-byte dummy artifacts and the `resolveGraph` task exercise elsewhere in
 * this suite. Reproducing it needs genuine, compileable klibs with genuine
 * `kotlin-project-structure-metadata.json` content, which only real `org.jetbrains.compose`
 * (Maven Central) and `ch.netplus.tv.compose` (the fork's own Maven Central publish)
 * coordinates provide. So this test hits the network (`mavenCentral()` + `google()`, for
 * Compose's own AndroidX common-metadata dependencies -- see the `ui` module's
 * `metadataApiElements` variant, which genuinely depends on `androidx.collection`,
 * `androidx.annotation`, etc.) and downloads a full Gradle distribution plus the Kotlin/Native
 * compiler, unlike the rest of this suite; it is deliberately isolated in its own
 * class/file/Gradle-version for that reason, and pinned to real, already-released coordinates
 * (Compose Multiplatform 1.12.0) rather than a moving "latest" version.
 *
 * Shape: a minimal KMP project targeting iosArm64 + tvosArm64 (deliberately no
 * `composeTvos {}` config block beyond what the plugin defaults to -- proving the fix needs no
 * consumer opt-in), with `commonMain` depending ONLY on
 * `org.jetbrains.compose.foundation:foundation` (never `org.jetbrains.compose.ui:ui`
 * directly) and referencing `androidx.compose.ui.Modifier`, a symbol that only exists in the
 * TRANSITIVELY-pulled `ui` module. Before this fix, `compileCommonMainKotlinMetadata` failed
 * with hundreds of "unresolved reference" errors for exactly this shape: the fork's
 * `foundation-tvosarm64` platform module depended on `ch.netplus.tv.compose.ui:ui` (a different
 * `group:module` identity than the `org.jetbrains.compose.ui:ui` every other participating
 * platform compilation saw), so Kotlin's visibility gate dropped `ui` -- and everything it
 * carries, including `Modifier` -- from `commonMain`'s metadata classpath entirely.
 */
class GranularMetadataVisibilityFunctionalTest {

    @Test
    fun `commonMain metadata compile resolves a symbol from a transitive Compose dependency across an iosArm64 plus tvosArm64 hierarchy`(
        @TempDir projectDir: File
    ) {
        writeConsumerProject(projectDir)

        val metadataResult = runner(projectDir, "compileCommonMainKotlinMetadata").build()
        assertFalse(
            metadataResult.output.contains("unresolved reference", ignoreCase = true),
            "commonMain must see the transitively-pulled Modifier symbol through the rewritten " +
                "official-umbrella dependency edge; got:\n${metadataResult.output}"
        )

        // Must not have regressed the native-target-constrained compile paths this suite's
        // other tests already cover (against the fixture repo) for the fork platform modules
        // themselves.
        runner(projectDir, "compileKotlinTvosArm64").build()
        runner(projectDir, "compileKotlinIosArm64").build()
    }

    private fun runner(projectDir: File, vararg arguments: String): GradleRunner =
        GradleRunner.create()
            .withProjectDir(projectDir)
            .withTestKitDir(testKitDir)
            .withGradleVersion(GRADLE_VERSION)
            .withArguments(*arguments, "--console=plain")

    private fun writeConsumerProject(projectDir: File) {
        projectDir.resolve("settings.gradle.kts").writeText(
            """
            pluginManagement {
                repositories {
                    maven { url = uri("${pluginRepo.toURI()}") }
                    gradlePluginPortal()
                    google()
                    mavenCentral()
                }
            }

            plugins {
                id("ch.netplus.tv.compose-tvos") version "$pluginVersion"
            }

            dependencyResolutionManagement {
                repositories {
                    google()
                    mavenCentral()
                }
            }

            rootProject.name = "metadata-visibility-consumer"
            """.trimIndent()
        )

        projectDir.resolve("build.gradle.kts").writeText(
            """
            plugins {
                kotlin("multiplatform") version "$KOTLIN_VERSION"
            }

            kotlin {
                iosArm64()
                tvosArm64()

                sourceSets.commonMain.dependencies {
                    implementation("org.jetbrains.compose.foundation:foundation:$COMPOSE_VERSION")
                }
            }
            """.trimIndent()
        )

        val commonMain = File(projectDir, "src/commonMain/kotlin").apply { mkdirs() }
        File(commonMain, "Uses.kt").writeText(
            """
            import androidx.compose.ui.Modifier

            fun describe(modifier: Modifier): Modifier = modifier
            """.trimIndent()
        )

        projectDir.resolve("gradle.properties").writeText("org.gradle.jvmargs=-Xmx2g\n")
    }

    companion object {
        // Deliberately newer than the rest of this suite's KOTLIN_VERSION (2.0.21): real
        // Compose Multiplatform 1.12.0 klibs require Kotlin >= 2.2.20 (per its own module
        // metadata), and Kotlin 2.4.10 is the version this fix was validated against (see the
        // task brief's kmpalette/haze reproductions). Gradle 8.13 (this plugin project's own
        // wrapper, which GradleRunner would otherwise inherit) warns that KGP 2.4.10 needs a
        // newer Gradle, so this test pins its own, newer Gradle version explicitly instead.
        private const val KOTLIN_VERSION = "2.4.10"
        private const val COMPOSE_VERSION = "1.12.0"
        private const val GRADLE_VERSION = "8.14.4"

        private val pluginRepo = File(requireNotNull(System.getProperty("functionalTest.pluginRepo")))
        private val pluginVersion = requireNotNull(System.getProperty("functionalTest.pluginVersion"))
        private val testKitDir = File(requireNotNull(System.getProperty("functionalTest.testKitDir")))
    }
}
