# Using PhantomCam

## Windows setup

Use Windows 11 on an Intel or AMD x64 PC with a compatible physical webcam. Windows on ARM and 32-bit Windows are outside the supported target. Windows N editions may need the Media Feature Pack through Optional features. Keep the graphics driver current. OpenGL 3.3 is preferred and a reduced-detail CPU renderer is available.

Get the [Windows testing installer](../Download/README.md) from this repository. Check the version, SHA-256 and signature status. Initial candidates are unsigned and may be blocked. Respect Windows and administrator policy. The installer runs for your Windows account, checks the app and models, and offers a desktop shortcut. It includes Python and the models. The first-run window explains meeting support.

- **Continue locally** works without OBS or an internet connection. Try the sample first. Start the camera only when ready.
- **Download and set up OBS Studio** fetches the full official OBS installer (194 MB) over the internet. PhantomCam checks the file size, SHA-256 and Windows publisher. If you want OBS, confirm installation and approve the Windows administrator prompt. Setup uses default options for all users and checks automatically for OBS Virtual Camera for up to five minutes. Stopping this check leaves the installer running. Use **Check again** if registration is delayed. Verify delivery in the meeting preview.
- **Add support later** by stopping the camera and choosing Meeting setup. If OBS is already installed but the virtual camera is absent, repair the installation from the [OBS Project](https://obsproject.com/). Do not run two virtual camera producers together.

## Camera and effect setup

Choose the camera in Settings. **Balanced** looks for stable HD and can use a faster lower resolution. **Quality** favors viable HD. **Performance** favors measured speed. Manual formats bypass selection. Drivers sometimes ignore requests. Check the actual size and format in the performance tooltip. Input changes take effect at the next camera start. Output targets 1280 × 720 at 30 fps. Upscaling a lower-resolution input cannot restore lost detail.

Choose **Start preview**. Set the camera down, keep lighting steady and choose **Calibrate**. Step out of frame for the four-second countdown. Check for people or personal details in the captured background before choosing **Save empty room**. Use Retake if needed. Stop output before recapturing. The room is discarded when the camera stops.

**Normal** shows the camera without triggers. **Manual** enables selected effects through the panel or shortcuts. **Gesture** listens for enabled signs for 60 minutes. Use **Apply & watch** to see cues or **Apply & hide** to use the tray. Opening the panel preserves an armed session. Pause signs explicitly to stop recognition. Expiry leaves a hidden person hidden. Reset or changing to Normal brings back live video.

## Meeting checklist

1. Keep the physical webcam selected in PhantomCam. Close other apps using it. Leave OBS Studio's virtual camera stopped.
2. Test the room, one exit and one return privately. Stop Practice.
3. Choose **Start meeting output** and confirm. Any local app using OBS Virtual Camera can see this feed.
4. Choose **OBS Virtual Camera** in Meet's video settings. Disable additional background processing for the first test. Confirm orientation, detail, exit and return in self-view. The menu item **I verified this feed in Meet** records only your own check.
5. Stop output when finished. Stop camera or choose Quit in the tray to release the webcam. Switching the meeting camera off does not close PhantomCam.

**Practice during an active output session** keeps the underlying camera or hidden room in the call. Practice effects, landmarks and guides stay on the panel. Stop output before a fully private rehearsal. Avoid sharing the desktop if the controls must remain private.

## Default controls

| Ctrl + Alt + Shift with | Action |
| --- | --- |
| V | Show or hide panel |
| X | Emergency reset to live video |
| R | Reappear through the active effect |
| B | Start room capture |
| 1, 2, 3, 4 | Crow, Dove, Portal, Particles in Manual mode |

Save replacement keys in Settings if another app already uses a combination. The tray also provides Pause, Resume, Reappear, Reset, Reconnect OBS and Quit.

## Troubleshooting

| Symptom | Next check |
| --- | --- |
| Black preview | Check the lens cover, Windows camera privacy and other apps using the physical camera. Refresh devices, choose the camera again and try Auto. |
| Camera unplugged | Reconnect the same device. If its Windows identity or index changed, explicitly stop and reselect it. |
| OBS retrying | Stop other producers, check registration, then choose Reconnect OBS. Automatic retries back off to eight seconds. |
| Meet blurry | Compare the measured input with 720p output, try Quality after the call and inspect Meet's send resolution. Self-view cannot establish what another participant received. |
| Missed signs | Check mode, pause, session time, enabled effects and tracking speed. Rehearse with the [guide](GESTURES.md). |
| No update offered | Check Settings, network access and whether a compatible release is published. Updates are notifications. Download and installation require user action. |

Settings are stored under `%LOCALAPPDATA%\PhantomCam`. Existing Web Effects users can copy compatible shortcuts, effect preferences and Snap parameters from the menu. The old app is left intact. See [rollback instructions](RELEASING.md) for restoring a previous version.
