# tvOS support

What an app built on this fork has to know. Installation and the list of published modules
are in [README.md](README.md); building and releasing in
[docs/tvos-releasing.md](docs/tvos-releasing.md).

## For contributors

- A branch `tvos/<version>` is the upstream tag `v<version>` plus the commits prefixed
  `[tvOS]`. Moving to a new upstream release is a rebase onto its tag:
  `ai-skills/rebase-tvos-fork/SKILL.md`. A clean rebase proves nothing by itself: the tvOS
  copies of the scene classes have to be compared with their iOS originals again.
- Fork mode is `-Ppublication.coordinateRoot=ch.netplus.tv`: the build then uses
  `settings-fork.gradle`, `buildSrc-fork` and each module's `build-fork.gradle`, and publishes
  under `ch.netplus.tv.*`.
- The Siri Remote swipe handling can only be validated on an Apple TV: the simulator does not
  replay a swipe.

## Keyboard and focus scrolling

While the native keyboard is visible, remote input stays in UIKit. Compose's
mediator does not forward those events to the text field or focus navigation
behind the keyboard; it still consumes the paired Select event that opened it.

Foundation uses a 30% focus pivot on tvOS, matching Android TV. Focused items
scroll away from the viewport edge, including when returning toward the first
row. Other Skiko platforms retain minimum-distance scrolling. Applications may
still override `LocalBringIntoViewSpec` for a different layout policy.

## Root Back / Menu forwarding

The tvOS input bridge forwards the real Menu Began as soon as Compose leaves a
KeyDown unhandled, while still offering the KeyUp to Compose. UIKit only arms
its Home gesture on a Began delivered while the press is live, so a Began
replayed later from `pressesEnded` is ignored on the physical Apple TV: the
forward has to happen at KeyDown time, and the press stays pending until its
KeyUp is resolved.

An unconsumed KeyUp completes the pending press by forwarding its real Ended,
and the app goes Home. A KeyUp that an in-app Back handler consumes forwards
the press as Cancelled instead, from inside that same live call, so UIKit sees
Began then Cancelled and disarms the gesture rather than exiting. In-app Back
handlers may consume either KeyDown or KeyUp; consuming either phase keeps the
press in the app. The common pattern of acting on KeyUp alone therefore needs
no KeyDown handler. Native cancellations are forwarded as Cancelled too. Both
the overlay input view and hosting controller use the shared dispatch log to
avoid delivering forwarded presses to Compose twice.

Applications must leave root Back unconsumed when they want tvOS to return Home.
An always-consuming no-op exit callback prevents this system behavior.
