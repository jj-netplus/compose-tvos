/*
 * Copyright 2026 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 */

@file:OptIn(ExperimentalMediaQueryApi::class)

package androidx.compose.ui.platform

import androidx.compose.runtime.MutableState
import androidx.compose.runtime.State
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.ExperimentalMediaQueryApi
import androidx.compose.ui.UiMediaScope
import androidx.compose.ui.uikit.InterfaceOrientation
import androidx.compose.ui.unit.Dp
import org.jetbrains.skiko.SystemTheme
import platform.UIKit.UIUserInterfaceStyle
import platform.UIKit.UIWindow

/**
 * tvOS counterpart of the iOS `IosUiMediaScope`. It keeps the same name and surface so the tvOS
 * copies of the scene classes stay line-compatible with their iOS originals.
 *
 * A TV has a fixed interface orientation, no on-screen keyboard that overlaps the scene, and is
 * driven by a remote rather than a pointing device, so most of the values are constants.
 */
internal class IosUiMediaScope(val windowInfo: WindowInfo) : UiMediaScope {

    // tvOS has no interface orientation: the value never changes.
    internal val interfaceOrientationState: State<InterfaceOrientation> =
        mutableStateOf(InterfaceOrientation.Portrait)

    private val systemThemeState: MutableState<SystemTheme> = mutableStateOf(SystemTheme.UNKNOWN)

    fun updateInterfaceOrientationState() {}

    fun updateUserInterfaceStyle(style: UIUserInterfaceStyle) {
        systemThemeState.value = style.asComposeSystemTheme()
    }

    fun onDidMoveToWindow(window: UIWindow?) {}

    val systemTheme: SystemTheme
        get() = systemThemeState.value

    fun startObserving() {}

    fun stopObserving() {}

    override val windowPosture: UiMediaScope.WindowPosture = UiMediaScope.WindowPosture(emptyList())
    override val windowWidth: Dp
        get() = windowInfo.containerDpSize.width

    override val windowHeight: Dp
        get() = windowInfo.containerDpSize.height

    // The Siri Remote moves focus; it does not point at the screen.
    override val pointerPrecision: UiMediaScope.PointerPrecision
        get() = UiMediaScope.PointerPrecision.None

    // The tvOS keyboard is a full-screen system UI, never an overlay of the scene.
    override val keyboardKind: UiMediaScope.KeyboardKind
        get() = UiMediaScope.KeyboardKind.None

    override val hasMicrophone: Boolean
        get() = false

    override val hasCamera: Boolean
        get() = false

    override val viewingDistance: UiMediaScope.ViewingDistance
        get() = UiMediaScope.ViewingDistance.Far
}

private fun UIUserInterfaceStyle.asComposeSystemTheme(): SystemTheme {
    return when (this) {
        UIUserInterfaceStyle.UIUserInterfaceStyleLight -> SystemTheme.LIGHT
        UIUserInterfaceStyle.UIUserInterfaceStyleDark -> SystemTheme.DARK
        else -> SystemTheme.UNKNOWN
    }
}
