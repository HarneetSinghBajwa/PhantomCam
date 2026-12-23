# Windows validation

## 0.1.0-beta.4

The beta.3 baseline passed 330 tests. All 358 tests passed locally on Windows after the patch. The new cases include late cancellation, closing during consent, an incomplete shader, interrupted and oversized settings writes, stale Meet confirmation, download errors, update withdrawal and changed build files. The source self-test exercised four animations and four guides with generated images. It opened no camera and published zero frames.

All 35 locked wheel digests matched PyPI. The build uses Pillow 13.0.0. A [published ImageMath advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) still applies to the development wheel. The Windows build excludes the unused Python module and native extension and checks for both during packaging. The cached official OBS installer passed the size, hash and Windows publisher checks. Confirmation, elevation and registration were simulated.

This is an unsigned testing beta. The additional laptop install was reported for beta.3. Fresh-device OBS installation, live meeting quality, upgrade and uninstall on other machines, and independent native license review remain open for beta.4. See the [release notes](https://github.com/HarneetSinghBajwa/PhantomCam/releases/tag/v0.1.0-beta.4) for checks on the specific distributed files.

## 0.1.0-beta.3

**Testing build.** The setup flow is new. On a development PC the official OBS installer passed Windows verification with an active read lock. The system already had OBS. The automated tests use a substitute launch function to check the approved installation command, delayed detection, timeout, declined permission, existing installations and wrong files without changing Windows. The setup-dialog tests cover local practice, a missing camera, registration and refusal.

Actual automatic OBS installation on a fresh Windows account, the Meet matrix, servicing and independent native licensing review remain open. Test privately before relying on the effects. No user footage or settings are distributed.

## 0.1.0-beta.2

- All 320 local automated tests passed. Four new cases cover Windows PowerShell module selection, publisher mismatches and the second validation immediately before launching a vendor installer.
- With a PowerShell 7 parent, the Windows PowerShell 5.1 subprocess inherited an incompatible module search path. The fix uses the built-in Windows modules and fails closed if the publisher cannot be verified. The real official OBS Studio 33.0.3 installer passed size, SHA-256, Authenticode validity and signer checks. No vendor installation was performed.
- A live, read-only metadata check against the official GitHub repository succeeded with no compatible installer offered. No settings were saved and no asset was downloaded by the check.

## 0.1.0-beta.1

**Source preview. Public installer gate remains closed.** The following are local results on one Windows x64 development PC. The checks used generated artwork, simulated landmarks and private test buffers. No personal footage or diagnostic exports are included.

| Check | Result |
| --- | --- |
| CPython 3.13.12 x64, hash-locked environment | 35 distributions pinned. Dependency consistency check passed. |
| Automated tests | Local Windows and [GitHub Actions](https://github.com/HarneetSinghBajwa/PhantomCam/actions/runs/51247283475) each reported 316 passed, including private preview, gesture timing, recovery, hidden output, update filtering, tutorial navigation and settings migration. |
| Windows output layout | Synthetic NV12 frames decoded with correct color and orientation. A uniquely named private Windows mapping passed open, duplicate producer rejection, close and reopen checks. |
| Source and frozen self-tests | Loaded the three vision models, verified the Qt TLS backend, rendered all four diagrams and completed Crow, Dove, Portal and Particles exit, hidden, return and live steps. No webcam opened. Zero frames published. |
| PyInstaller inventory | 1,145 application files. Native architecture and prohibited payload checks passed. License files collected for the locked environment. Full native review remains open. |
| Inno Setup | Production unsigned installer compiled. The isolated test variant installed under a disposable build directory and passed runtime preflight and the installed self-test. It intentionally omits real shortcuts, uninstall registration and automatic launch. |
| Independent Windows runner | GitHub Actions completed the source self-test on CPU fallback with all four guides and zero published frames. |
| Private source boundary | Use `tools/check_source.py` and `git diff --cached --check` before pushing. Public screenshots are generated from the sample scene and Qt graphics. |

The first packaging attempt omitted plotting utilities imported by MediaPipe. Restoring Matplotlib with its noninteractive backend fixed runtime loading. A startup test also timed out waiting for the short Hidden phase. The revised test records the sequence at the compositor boundary and checks each step in order. It does not infer success from the final live state.

## Required before a supported release

| Gate | Required evidence |
| --- | --- |
| Clean Windows installation | Independent Windows 11 x64 accounts, non-admin setup, standard and N editions, high DPI, small displays, keyboard and screen-reader checks, integrated graphics and forced CPU fallback. Exercise missing media components and a computer without Python. |
| Meeting prerequisites | Existing OBS, absent OBS, offline, cancellation, invalid signature or checksum, elevation denied, successful installation and re-detection. Private practice must remain usable without OBS. |
| Real camera | Actual source size, format and fresh FPS, changed index, unplug, frozen or black feed, camera in use and fallback. Never silently change to another camera. |
| Real OBS | Run the explicitly opted-in loopback with no call active. Verify actual 1280 × 720 frames, colors, movement, orientation, loss, resource contention, restart and hidden-state recovery within ten seconds of availability. |
| Actual Meet | Select OBS Virtual Camera. Check all four effects in both Manual and Gesture modes. Exercise visible, minimized and tray operation, pause, expiry, reset, hidden interruptions and a 30-minute call. Distinguish local preview from received video. |
| Recognition | Record deliberate attempts and controls independently. Initial targets are at least 49 of 50 Snap attempts, 19 of 20 per sign and direction, 19 of 20 cross-effect Snap returns, and 20 consecutive cycles per effect. Record false activations over 60 minutes, including face touches. No wrong effect or unintended reveal is acceptable. Report sample sizes, not a generalized reliability percentage. |
| Performance | Record camera, inference, render and output FPS separately. Target at least 27 local animation FPS and recognition-to-animation p95 below 300 ms. Receiver quality is a separate measurement. |
| Servicing | Exercise upgrade through two beta versions, interrupted setup, previous executable and preference restoration, removal with and without preferences, and continued availability of OBS. |
| Redistribution | Check all source and native file rights, notice and corresponding-source completeness. Rebuild the source as an independent user. Review public release notes and exact bytes before authorization. |

## Operator-only checks

Only run the following when out of calls, other producers are stopped and anyone with access to the virtual camera is expecting a test chart. The chart and generated effects will be visible to consumers of OBS Virtual Camera. This command is outside the automatic suite.

```powershell
.build/venv/Scripts/python.exe -B -m app.loopback .build/loopback.json
```

Do not attach logs, local paths, frame data or meeting links to public issues. Record aggregate results and state which checks were actually run. Earlier builds and private trials do not qualify this release.
