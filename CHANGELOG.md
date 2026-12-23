# Changes

## 0.1.0-beta.4 — Windows testing beta

- Cancelling an OBS download now dismisses a late completion. Closing PhantomCam during confirmation prevents setup from starting.
- Camera interruptions clear the manual **Meet checked** status. Check the receiving preview again after recovery.
- A failed or oversized settings save preserves the last readable copy. Saved calibration and keyboard shortcuts use the existing format.
- Updated Pillow, excluded its unused ImageMath modules and added integrity checks before packaging and during setup. See [validation and scope](docs/VALIDATION.md).
- Gesture timing, sign rules and animations are unchanged.

## 0.1.0-beta.3 — Windows testing beta

- First launch can download and install OBS Studio with explicit approval, then detect registration automatically. Existing OBS installations are preserved. No OBS scene setup is required.
- Included additional third-party notices and linked the Windows setup file from the [Download folder](Download/README.md).
- Camera, meeting output and gesture recognition remain separate controls. The four effects use the beta.2 recognition and rendering code.

## 0.1.0-beta.2 — source preview

- Verified the official OBS file from a PowerShell 7 environment. Use Windows PowerShell's own security modules for the publisher check and keep the second verification off the UI thread.
- Retained the two publisher checks, explicit confirmation and offline practice path.

## 0.1.0-beta.1 — source preview

- Added the PhantomCam desktop identity, private setup flow, illustrated gesture guide and a separate meeting output confirmation.
- Kept the half-second Deliberate Snap, alternate profiles and numeric calibration. Preserved Crow, Dove, Portal and Particles with gesture or manual returns.
- Added measured camera profiles, device recovery checks, an independent NV12 sender, output status and optional startup update notifications.
- Added a versioned per-user installer, pinned Windows build environment, offline self-tests, source checks, inventory, license notices and manual release steps.

Crow remains sensitive to hand overlap. See the [validation matrix](docs/VALIDATION.md) for open checks.
