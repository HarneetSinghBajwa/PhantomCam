# Build on Windows 11 x64

Use a short, clean checkout. Install Git and 64-bit [CPython 3.13.12](https://www.python.org/downloads/release/python-31312/) with the Python launcher. Run these PowerShell commands from the repository root. No OBS installation or webcam is needed for the tests.

```powershell
py -3.13 -m venv .build/venv
$python = '.build/venv/Scripts/python.exe'
& $python -m pip install --only-binary=:all: --require-hashes -r requirements-lock.txt
& $python -m pip check
& $python -B tools/check_source.py
& $python -B PhantomCam.py --preflight
& $python -B -m pytest -q -p no:cacheprovider
& $python -B PhantomCam.py --self-test --report .build/source-test.json
```

The lock covers 35 direct, transitive, build and test distributions for this interpreter and architecture. Do not install another OpenCV wheel alongside the contributor build. The shorter requirements file records the top-level dependencies. Use the hash-locked file for builds. Model files are checked in with the [expected hashes](../app/preflight.py).

The source guard reads the Git index. Run it in a Git checkout after staging the intended files. A source archive without Git metadata can run every other command. The preflight imports the runtime and checks assets without starting the camera, model tasks or global shortcuts. The self-test runs the four animations and loads vision tasks on generated images. MediaPipe may attempt to send utilization metrics. The app does not require those requests to succeed.

```powershell
& $python -B PhantomCam.py
```

## Package a candidate

```powershell
./tools/bootstrap-inno.ps1
& $python -B package.py --installer
& $python -B -c "import package; package.installer(True)"
./tools/test-installer.ps1
```

The bootstrap uses a portable, hash-pinned Inno Setup compiler with a Windows signature check. Never bypass script or publisher policies. If local PowerShell scripts are blocked, use a managed build machine. The package script uses a restricted tool search path, freezes a windowed directory, collects notices and checks model integrity, architecture, core DLLs and unwanted payloads. Matplotlib uses the Agg backend because MediaPipe imports drawing utilities. Optional audio and the OpenCV FFmpeg plugin are excluded. The Windows backend uses DirectShow.

When changing the compositor shader, review its contents and update the LF file digest in `app/preflight.py`. Packaging checks the embedded Python archive and rejects the unused Pillow ImageMath extension. Before either installer is compiled, every payload file must match the audited inventory and the included dependency lock must match the checkout. Setup checks the installed launcher digest before running offline preflight. The isolated smoke test compares all installed files with the inventory and the Inno Setup license. These checks detect accidental drift. Publisher authentication still requires a signed release.

| Local output | Purpose |
| --- | --- |
| `.build/dist/PhantomCam` | Testable standalone folder. Keep the internal directory next to the EXE. |
| `.build/selftest.json` | Packaged camera-free test result. Review before doing anything else. |
| `.build/release/PhantomCam-<version>-Setup-x64.exe` | Unsigned installer candidate. |
| `.build/release/PhantomCam-<version>-inventory.json` | Environment versions, wheel hashes, extracted notices and per-file binary inventory. |
| `.build/release/SHA256SUMS.txt` | SHA-256 for the installer and inventory. |
| `.build/release/Smoke.exe` | Test-only installer with no shortcuts, autorun or uninstaller registration. Never distribute. |

If the installer rehearsal fails, inspect the local log in `.build`. Keep it private. It contains paths. The smoke run stages the same runtime under a unique directory, checks preflight, then runs the installed self-test. Full installer shortcuts, upgrade, rollback and uninstall must still be tested on disposable Windows machines.

To update a dependency, review the upstream release and terms, regenerate the Windows wheel hashes in a clean environment, retest and update [THIRD_PARTY.md](../THIRD_PARTY.md). Do not copy libraries from the development machine or user's installed applications.
