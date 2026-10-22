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

// tvOS fork: tells the directional key events of a touch-surface swipe from those of a press.

package androidx.compose.ui.input.remote

import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.input.key.KeyEvent
import androidx.compose.ui.input.key.internal

/**
 * The finger contact on the touch surface of a remote that a directional [KeyEvent] was made from.
 * Every step of one contact, its momentum included, carries the same instance.
 *
 * A swipe that a [Modifier.remoteSwipe][androidx.compose.ui.input.remote.remoteSwipe] takes sends
 * no key event, so it has no contact to read.
 */
@ExperimentalComposeUiApi
public class RemoteSwipeContact internal constructor(
    /** Identifies the finger contact on the touch surface, unique within the process. */
    public val contactId: Long,
)

/**
 * The touch-surface contact this key event was made from, or `null` for a key from a press,
 * including a click on the clickpad of a Siri Remote.
 */
@ExperimentalComposeUiApi
public val KeyEvent.remoteSwipeContact: RemoteSwipeContact?
    get() = internal.nativeEvent as? RemoteSwipeContact

private var lastContactId = 0L

/** A new finger contact. Contacts only begin on the main thread. */
internal fun newRemoteSwipeContact(): RemoteSwipeContact = RemoteSwipeContact(++lastContactId)
