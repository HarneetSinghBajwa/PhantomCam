# Download PhantomCam

## [Click Here to Download](https://github.com/HarneetSinghBajwa/PhantomCam/releases/download/v0.1.0-beta.4/PhantomCam-0.1.0-beta.4-Setup-x64.exe)

**Windows 11 x64** · 0.1.0-beta.4 · Unsigned beta

The link downloads `PhantomCam-0.1.0-beta.4-Setup-x64.exe` directly from GitHub Releases. **No Git, repository clone or separate Python installation is required.** The installer includes the runtime, vision models and all four effects. The source archives are only for developers.

**Upgrading?** Quit PhantomCam from its tray menu first. Closing the panel with × leaves the app running. Setup keeps the previous version and backs up settings. See [rollback instructions](../docs/RELEASING.md#upgrade-repair-and-rollback).

1. Open the downloaded `.exe` and follow the setup wizard. The beta is unsigned, so Windows may show a warning. [Verify the file](#verify-the-download) and follow your device’s security policy.
2. Open PhantomCam. If **OBS Virtual Camera** is already registered, you can use it directly. Otherwise, choose **Download and set up OBS Studio**. PhantomCam fetches the official installer (194 MB), verifies it, and asks for approval. Allow the Windows administrator prompt to install OBS with the default settings. PhantomCam checks for the camera automatically.
3. For offline practice, choose **Continue locally**. The camera starts off. Open **Gesture guide** for diagrams, then use **Start preview** and **Practice**.
4. For a meeting, stop practice, calibrate the empty room, select **Gesture** and choose **Apply & watch**. Click **Start meeting output** and choose **OBS Virtual Camera** in Meet. Leave OBS Studio’s own virtual camera stopped.

Test the preview before a call. Crow can miss overlapping hands. Use **Reappear** for a manual return and **Stop camera** for privacy. The × button hides PhantomCam in the system tray. To quit, right-click the tray icon and choose **Quit**.

### Verify the download

In PowerShell, open the folder where you saved the file and run

```powershell
Get-FileHash .\PhantomCam-0.1.0-beta.4-Setup-x64.exe -Algorithm SHA256
```

Compare the result with the installer line in [SHA256SUMS.txt](https://github.com/HarneetSinghBajwa/PhantomCam/releases/download/v0.1.0-beta.4/SHA256SUMS.txt). If it differs, do not run the file.

[Release notes](https://github.com/HarneetSinghBajwa/PhantomCam/releases/tag/v0.1.0-beta.4) · [Camera setup](../docs/SETUP.md) · [Gesture guide](../docs/GESTURES.md) · [Known limitations](../docs/VALIDATION.md) · [Source and licenses](../THIRD_PARTY.md)
