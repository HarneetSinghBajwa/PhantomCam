# PhantomCam

**Gesture-controlled webcam effects for Windows 11 x64.** Disappear in a flock of birds, open a portal or dissolve into particles. Come back with a sign or a keyboard shortcut. Practice locally before sending video to a meeting.

## [Click Here to Download](https://github.com/HarneetSinghBajwa/PhantomCam/releases/download/v0.1.0-beta.3/PhantomCam-0.1.0-beta.3-Setup-x64.exe)

**Windows 11 x64** · 107.3 MiB · 0.1.0-beta.3 · Unsigned beta · [Installation and checksum](Download/README.md)

Run the downloaded installer. It includes the Python runtime, vision models and effects. You can skip Git, cloning the repository and installing Python. The source code is here for developers who want to inspect or change PhantomCam.

[Learn the signs](docs/GESTURES.md) · [Set up a meeting](docs/SETUP.md) · [Privacy](SECURITY.md)

![PhantomCam desktop showing the camera-off mountain scene and the four effects](docs/panel.png)

## Try it

On first launch, PhantomCam checks for OBS Virtual Camera. If needed, choose **Download and set up OBS Studio**, confirm installation, and approve the Windows prompt. PhantomCam downloads OBS over the internet and checks for the virtual camera automatically. Choose **Continue locally** to practice offline.

1. Open PhantomCam. The camera starts off. Click an effect name to preview its exit and return on the sample artwork.
2. Open **Gesture guide** for illustrated instructions. Choose **Start preview** and **Practice** to try the signs privately. OBS is optional for practice.
3. For meetings, choose **Meeting setup** with the camera stopped. Reuse OBS Virtual Camera or choose the verified OBS Studio download. Keep OBS Studio's own virtual camera stopped.
4. Start preview, calibrate the empty room, review it and choose **Save empty room**. Select **Gesture** or **Manual**, then **Apply & watch**.
5. Choose **Start meeting output**, confirm, then select **OBS Virtual Camera** in the meeting app. Check your self-view before joining.

## The four signs

| Effect | Exit | Return |
| --- | --- | --- |
| Crow | Bring upright index fingers together, holding both wrists in view | Repeat Crow or snap |
| Dove | Spread both hands and cross the wrists | Repeat Dove or snap |
| Portal | Draw one complete anticlockwise circle in the mirrored preview | Draw clockwise or snap |
| Particles | Hold right thumb and middle finger together for half a second, then flick after green | Snap again |

![Illustrated Snap lesson showing the contact ring and flick](docs/Snap.png)

Lower your hands between gestures. **Reappear** reverses the current effect. **Reset** immediately requests live video and disarms signs. **Stop output** stops sending to the virtual camera. **Stop camera** also ends capture. The × hides the panel to the tray.

## Before a real call

Gesture recognition can miss or misclassify a movement. Crow is especially sensitive to hands hiding one another. Practice first and keep the manual return shortcut available. Hiding is a visual effect. For privacy, turn the camera off. Meeting apps can rescale or compress the picture. Real-world verification of this particular Windows sender is pending.

PhantomCam processes webcam frames locally and does not record video or use the microphone. MediaPipe can send usage metrics. GitHub startup update checks can be turned off in Settings. See [security and data handling](SECURITY.md).

## Development

- [Build, test and package](docs/BUILD.md)
- [How the video pipeline works](docs/ARCHITECTURE.md)
- [Release and rollback procedure](docs/RELEASING.md)
- [Changes](CHANGELOG.md) and [contribution guidelines](CONTRIBUTING.md)

PhantomCam's original code and artwork are licensed under [GPL-3.0-only](LICENSE). The [models](models/README.md) and [other components](THIRD_PARTY.md) retain their own terms. This is an independent project.
