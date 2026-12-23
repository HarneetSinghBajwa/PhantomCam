# Security and privacy

## Reporting

Use [private vulnerability reporting](https://github.com/HarneetSinghBajwa/PhantomCam/security/advisories/new) if available. If it is unavailable, ask the maintainer for a private reporting channel in a public issue without including sensitive details. Report the affected version, Windows edition, visible state and minimal steps using sample data. Exclude identifying footage, personal diagnostics, tokens and meeting links. This project is in pre-release testing.

## Assets and trust boundaries

The protected data includes camera images, the saved empty room, masks, hand and face landmarks, calibration values, device identifiers and the user's visibility in a meeting. The build process also protects source history, dependencies, release metadata and executable integrity.

- **Private camera.** Startup uses a generated mountain scene. Device enumeration checks availability. Webcam capture requires a user action and a first-use notice. No microphone input. Stop camera and Quit clear the session. Images, room samples and landmark sequences stay in process memory during normal use. The OS, drivers and third-party applications have separate policies.
- **Meeting output.** Start meeting output and its confirmation are independent from preview, gesture arming and practice. Only the engine's final unmirrored frame goes to the virtual camera. Overlays, frame counters, calibration review and practice effects stay local. Practice during existing output leaves the underlying feed running. The user must stop output for complete isolation. Desktop sharing can reveal the panel.
- **Visibility.** The physical camera continues running while hidden to detect a return. Output should contain the saved room while hidden, including reconnection. Hidden session expiry must never re-expose a person. Reset, switching to Normal and an accepted return intentionally restore live video. Treat a false reveal or a guide visible in output as a release blocker. This is an effect, not a camera privacy shutter.
- **Windows devices.** The writer uses a shared Windows mapping with a fixed layout and refuses an existing producer. Other software with local access to the mapping or virtual camera may receive the video. No per-recipient permission is possible here. A sent frame does not prove receipt. The receiver confirmation is manual.
- **Local files.** Preferences under the user's LocalAppData include shortcuts, device choice, optional derived numeric Snap calibration and update settings. These are plain files under the user's account. Imported settings are filtered. Do not copy settings or test reports into the repository. Only explicitly exported aggregate reports should leave a test PC after review.
- **Network.** GitHub release checks request public metadata with no account token. Checks do not execute downloads. Turn startup checks off in Settings. The separately requested OBS download is limited to approved HTTPS hosts, an exact size, SHA-256 and a verified Windows publisher certificate. A second confirmation precedes elevation. Verification failure keeps practice available. Google describes on-device input processing and usage metrics in its [MediaPipe privacy notice](https://developers.google.com/edge/mediapipe/solutions/privacy). Disabling GitHub checks has no effect on that SDK.
- **Build and delivery.** CI uses read-only repository permissions and pinned inputs. No production credentials belong in PR jobs. Review native payloads and license notices before sharing binaries. This beta candidate is unsigned. Respect Windows and organization policy. Checksums alone cannot authenticate a publisher. Never bypass a failed publisher check or substitute a mirror.

## Changes requiring review

Test changes to the compositor, permissions, hidden state, recovery, native mapping, network clients, update parsing, settings migration, installer and CI against these boundaries. Keep package publication separate from source verification. See [the validation matrix](docs/VALIDATION.md) and [maintainer checklist](docs/RELEASING.md).
