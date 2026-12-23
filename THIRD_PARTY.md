# Third-party inventory

Original PhantomCam code, UI diagrams, procedural artwork and shaders are licensed under GPL-3.0-only. The unmodified [MediaPipe models](models/README.md) are supplied separately under Apache-2.0. See [LICENSE](LICENSE) and [the model license](models/LICENSE-APACHE-2.0.txt). The app uses the system Segoe UI font without distributing its files.

## Windows build environment

The following table records package-level evidence. The [locked wheel list](requirements-lock.txt) includes test, freeze and indirect dependencies. A build environment entry does not necessarily appear in the installer. The build generates an inventory of actual files, hashes and bundled notices. Source distributions and project links are available through each package entry.

| Package | Version | License evidence |
| --- | --- | --- |
| [mediapipe](https://pypi.org/project/mediapipe/0.10.35/) | 0.10.35 | Apache-2.0 |
| [numpy](https://pypi.org/project/numpy/2.5.3/) | 2.5.3 | BSD-3-Clause, 0BSD, MIT, Zlib, CC0-1.0 |
| [opencv-contrib-python](https://pypi.org/project/opencv-contrib-python/5.0.0.93/) | 5.0.0.93 | MIT packaging, Apache-2.0 core, additional terms |
| [cv2_enumerate_cameras](https://pypi.org/project/cv2_enumerate_cameras/1.4.0/) | 1.4.0 | MIT |
| [PySide6_Essentials](https://pypi.org/project/PySide6_Essentials/6.11.1/) | 6.11.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only in metadata |
| [shiboken6](https://pypi.org/project/shiboken6/6.11.1/) | 6.11.1 | Same choices in metadata |
| [moderngl](https://pypi.org/project/moderngl/5.13.0/) | 5.13.0 | MIT |
| [glcontext](https://pypi.org/project/glcontext/3.2.0/) | 3.2.0 | MIT |
| [pillow](https://pypi.org/project/pillow/13.0.0/) | 13.0.0 | MIT-CMU plus third-party notices |
| [certifi](https://pypi.org/project/certifi/2026.11.20/) | 2026.11.20 | MPL-2.0 |
| [sounddevice](https://pypi.org/project/sounddevice/0.5.6/) | 0.5.6 | MIT plus native dependencies |
| [cffi](https://pypi.org/project/cffi/2.1.1/) | 2.1.1 | MIT-0 |
| [matplotlib](https://pypi.org/project/matplotlib/3.11.2/) | 3.11.2 | Matplotlib PSF-derived license and third-party terms |
| [contourpy](https://pypi.org/project/contourpy/1.4.0/) | 1.4.0 | BSD-3-Clause |
| [cycler](https://pypi.org/project/cycler/0.12.1/) | 0.12.1 | BSD-3-Clause |
| [fonttools](https://pypi.org/project/fonttools/4.69.1/) | 4.69.1 | MIT plus external notices |
| [kiwisolver](https://pypi.org/project/kiwisolver/1.5.1/) | 1.5.1 | BSD-3-Clause |
| [packaging](https://pypi.org/project/packaging/26.4/) | 26.4 | Apache-2.0 OR BSD-2-Clause |
| [pyparsing](https://pypi.org/project/pyparsing/3.3.3/) | 3.3.3 | MIT |
| [python-dateutil](https://pypi.org/project/python-dateutil/4.0.0/) | 4.0.0 | BSD-3-Clause metadata, license file also includes Apache-2.0 |
| [tzdata](https://pypi.org/project/tzdata/2026.6/) | 2026.6 | Apache-2.0 plus data provenance |
| [absl-py](https://pypi.org/project/absl-py/2.5.1/) | 2.5.1 | Apache-2.0 |
| [flatbuffers](https://pypi.org/project/flatbuffers/25.12.19/) | 25.12.19 | Apache-2.0 |
| [pycparser](https://pypi.org/project/pycparser/3.12/) | 3.12 | BSD-3-Clause |
| [pyinstaller](https://pypi.org/project/pyinstaller/6.22.3/) | 6.22.3 | GPL with bootloader exception and Apache-covered files |
| [pyinstaller-hooks-contrib](https://pypi.org/project/pyinstaller-hooks-contrib/2026.11/) | 2026.11 | GPL-2.0-or-later with separate Apache-2.0 runtime hooks |
| [altgraph](https://pypi.org/project/altgraph/0.17.5/) | 0.17.5 | MIT |
| [pefile](https://pypi.org/project/pefile/2024.8.26/) | 2024.8.26 | MIT |
| [pywin32-ctypes](https://pypi.org/project/pywin32-ctypes/0.2.3/) | 0.2.3 | BSD-3-Clause |
| [setuptools](https://pypi.org/project/setuptools/84.2.1/) | 84.2.1 | MIT |
| [pytest](https://pypi.org/project/pytest/9.2.0/) | 9.2.0 | MIT |
| [iniconfig](https://pypi.org/project/iniconfig/2.3.1/) | 2.3.1 | MIT |
| [pluggy](https://pypi.org/project/pluggy/1.7.0/) | 1.7.0 | MIT |
| [colorama](https://pypi.org/project/colorama/0.4.6/) | 0.4.6 | BSD-3-Clause |
| [Pygments](https://pypi.org/project/Pygments/2.21.0/) | 2.21.0 | BSD-2-Clause |

## Native components and packaging

- The Windows x64 interpreter comes from [CPython 3.13.12](https://www.python.org/downloads/release/python-31312/). Include its license and bundled library notices. Use Windows' own Universal CRT. Audit application-local Microsoft C++ components for redistribution before shipping.
- PySide6 and shiboken6 are dynamically linked. Review the matching [Qt source archives](https://download.qt.io/archive/qt/) and each plugin's applicable terms. Provide the corresponding sources and preserve replacement of the dynamic libraries. Include notices for Qt's own dependencies.
- The Windows output implementation uses the [OBS Virtual Camera shared memory interface](https://github.com/obsproject/obs-studio/blob/33.0.3/plugins/win-dshow/shared-memory-queue.c). It does not bundle OBS, its drivers or pyvirtualcam. Users may install [OBS Studio](https://github.com/obsproject/obs-studio/releases/tag/33.0.3) independently, subject to the vendor's license.
- The build excludes the optional sounddevice path and unused OpenCV FFmpeg backend. Review the native MediaPipe, OpenCV, NumPy and image-library components, including compiled-in libraries. Check OpenBLAS and numerical runtime notices, Python/OpenSSL, graphics plugins and fonts. The wheel notices are a starting point.
- The installer uses [Inno Setup 6.7.4](https://github.com/jrsoftware/issrc/releases/tag/is-6_7_4). Review its terms in the compiler distribution and include the license with the installer. Review the bootloader exception and exact source of PyInstaller before distributing builds.

## Windows testing build 0.1.0-beta.4

- [Application source and build scripts](https://github.com/HarneetSinghBajwa/PhantomCam/tree/v0.1.0-beta.4) and [matching third-party source downloads](https://github.com/HarneetSinghBajwa/PhantomCam/releases/download/v0.1.0-beta.4/PhantomCam-0.1.0-beta.4-third-party-source.tar.gz). The separate archive contains unmodified upstream sources for Qt Base, SVG, Image Formats, PySide and Shiboken, certifi, PyInstaller and its community hooks, with checksums. It also includes the Mesa source. It is for developers and is optional for running PhantomCam.
- [Additional notices](installer/Notices.txt) accompany the application in `_internal/licenses`. These include the LGPL v3 text, Qt component credits, PyInstaller terms, Mesa, LLVM and OpenSSL. The Qt 6.11.1 libraries and Python bindings are used under their open-source terms. They remain replaceable in the version directory. Quit the app before swapping compatible libraries for testing. The application does not restrict debugging changes to these libraries.
- The virtual camera comes from a separate installation of [OBS Studio 33.0.3](https://github.com/obsproject/obs-studio/tree/33.0.3) with [its own license](https://github.com/obsproject/obs-studio/blob/33.0.3/COPYING). The user can decline it.

## Binary distribution gate

The testing build still needs an independent review of native redistribution terms and a clean rebuild. See the [release checks](docs/RELEASING.md) before promoting it to a supported release.
