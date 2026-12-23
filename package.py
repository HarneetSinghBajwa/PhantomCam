"""Build from a clean, hash-locked Windows environment. Never publish or install."""
import argparse
import hashlib
import importlib.metadata as metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw
import pefile

from app import BUILD
from app.preflight import verify
from app.versioning import windows

ROOT = Path(__file__).resolve().parent
OUT = ROOT/".build"
APP = OUT/"dist"/"PhantomCam"
RELEASE = OUT/"release"
STEM = f"PhantomCam-{BUILD}"
WIN = ".".join(map(str, windows(BUILD)))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build_env():
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(("PYTHON", "QT_", "QML"))}
    base = Path(sys.base_prefix)
    system = Path(os.environ["SystemRoot"])
    env.update(MPLBACKEND="Agg", PYTHONNOUSERSITE="1", PYTHONUTF8="1", PYTHONHASHSEED="0",
               PATH=os.pathsep.join(map(str, [Path(sys.executable).parent, base, base/"DLLs",
                                              system/"System32", system])))
    return env


def notices():
    inventory = {}
    for line in (ROOT/"requirements-lock.txt").read_text().splitlines():
        name, pin = line.split()[0].split("==")
        dist = metadata.distribution(name)
        if dist.version != pin:
            raise RuntimeError(f"Expected {name}=={pin}. Use requirements-lock.txt.")
        inventory[name] = dict(version=pin, sha256=line.split("sha256:")[1],
                               license=dist.metadata.get("License-Expression") or
                               (dist.metadata.get("License") or "See upstream notices").splitlines()[0][:120])
    return inventory


def copy_notices(inventory):
    directory = APP/"_internal"/"licenses"
    directory.mkdir(exist_ok=True)
    for src, dst in [(ROOT/"LICENSE","PhantomCam-GPL-3.txt"),
                     (ROOT/"installer"/"Notices.txt","Notices.txt"),
                     (Path(sys.base_prefix)/"LICENSE.txt","Python.txt"),
                     (ROOT/"models"/"LICENSE-APACHE-2.0.txt","MediaPipe-models.txt"),
                     (ROOT/"models"/"README.md","MediaPipe-models.md"),
                     (ROOT/"requirements-lock.txt","requirements-lock.txt"),
                     (ROOT/"THIRD_PARTY.md","THIRD_PARTY.md")]:
        shutil.copyfile(src, directory/dst)
    for name, info in inventory.items():
        listed = info["notice_files"] = []
        if name=="flatbuffers":
            # This wheel carries its copyright in the module header.
            (directory/"FlatBuffers.txt").write_text(
                "Copyright 2014 Google Inc. All rights reserved.\n"+
                (ROOT/"models"/"LICENSE-APACHE-2.0.txt").read_text(encoding="utf8"), encoding="utf8")
            listed.append("FlatBuffers.txt")
        dist = metadata.distribution(name)
        for item in dist.files or []:
            if ("licenses" not in item.parts and not item.name.lower().startswith(
                    ("license","copying","copyright","notice","authors"))):
                continue
            source = Path(dist.locate_file(item))
            if not source.is_file() or source.suffix.lower() in (".pyc",".py",".exe",".pyd",".dll"):
                continue
            dest = directory/name/f"{len(listed):02}-{item.name}"
            dest.parent.mkdir(exist_ok=True)
            shutil.copyfile(source, dest)
            listed.append(dest.relative_to(directory).as_posix())
    (directory/"environment.json").write_text(json.dumps(inventory, indent=2), encoding="utf8")


def payload_files():
    if APP.is_symlink() or APP.is_junction():
        raise RuntimeError("Unexpected linked payload directory")
    for path in sorted(APP.rglob("*")):
        if path.is_symlink() or path.is_junction():
            raise RuntimeError("Unexpected link in build output")
        if path.is_file():
            yield path


def verify_payload():
    """Check the exact files Inno will read, including on a later smoke build."""
    manifest = json.loads((RELEASE/f"{STEM}-inventory.json").read_text(encoding="utf8"))
    entries = manifest["payload"]
    expected = {item["path"]: item for item in entries}
    if (manifest["version"] != BUILD or manifest["windows"] != WIN or
            not entries or len(expected) != len(entries)):
        raise RuntimeError("Wrong version or inconsistent inventory")
    for path in payload_files():
        relative = path.relative_to(APP).as_posix()
        item = expected.pop(relative, None)
        if not item or path.stat().st_size != item["size"] or digest(path) != item["sha256"]:
            raise RuntimeError(f"Unexpected or changed payload file {relative}")
    if expected:
        raise RuntimeError("Missing files from audited payload")
    if digest(APP/"_internal"/"licenses"/"requirements-lock.txt") != digest(ROOT/"requirements-lock.txt"):
        raise RuntimeError("Payload was built with a different dependency lock")
    return {item["path"]: item["sha256"] for item in entries}


def audit(inventory):
    from PyInstaller.archive.readers import CArchiveReader
    archive = CArchiveReader(str(APP/"PhantomCam.exe"))
    modules = archive.open_embedded_archive("PYZ.pyz").toc
    if {"PIL.ImageMath", "PIL._imagingmath"}.intersection(modules):
        raise RuntimeError("Unexpected Pillow ImageMath module")
    records = []
    for path in payload_files():
        relative = path.relative_to(APP).as_posix()
        name = path.name.lower()
        if name.startswith(("api-ms-","ext-ms-","ucrtbase.","libheif","jxrlib","libportaudio",
                            "pyvirtualcam","opencv_videoio_ffmpeg","_imagingmath.","imagemath.")) or name.endswith(
                                (".lnk",".log",".pyc",".mp4",".avi",".pem.key",".tmp")) or name == "settings.json":
            raise ValueError(f"Unexpected payload {relative}")
        item = dict(path=relative, size=path.stat().st_size, sha256=digest(path))
        if path.suffix.lower() in (".exe",".pyd",".dll"):
            pe = pefile.PE(str(path),fast_load=True)
            try:
                if pe.FILE_HEADER.Machine != 0x8664:
                    raise ValueError(f"Non-x64 component {relative}")
                item["arch"] = "amd64"
            finally:
                pe.close()
        records.append(item)
    names = {Path(item["path"]).name.lower() for item in records}
    for required in ("phantomcam.exe","python313.dll","libmediapipe.dll","qwindows.dll",
                     "vcruntime140.dll","vcruntime140_1.dll","msvcp140.dll"):
        if required not in names:
            raise RuntimeError(f"Missing {required}")
    details = dict(version=BUILD, windows=WIN, python=platform.python_version(),
                   target="Windows 11 x64", environment=inventory, payload=records)
    (RELEASE/f"{STEM}-inventory.json").write_text(json.dumps(details,indent=2),encoding="utf8")
    print("Payload", len(records), "files,", sum(r["size"] for r in records)//1048576, "MiB")


def bundle():
    if verify() != 0:
        raise RuntimeError("Preflight failed. Check the models and dependencies.")
    inventory = notices()
    fields = windows(BUILD)
    (OUT/"version.txt").write_text(f"""VSVersionInfo(
ffi=FixedFileInfo(filevers={fields},prodvers={fields},mask=63,flags={2 if '-beta.' in BUILD else 0},
OS=0x40004,fileType=1,subtype=0,date=(0,0)),
kids=[StringFileInfo([StringTable('040904B0',[
StringStruct('FileDescription','PhantomCam'),StringStruct('FileVersion','{WIN}'),
StringStruct('ProductName','PhantomCam'),StringStruct('ProductVersion','{BUILD}'),
StringStruct('OriginalFilename','PhantomCam.exe')])]),VarFileInfo([VarStruct('Translation',[1033,1200])])])""")
    icon = OUT/"PhantomCam.ico"
    im = Image.new("RGBA",(256,256),(0,0,0,0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0,0,255,255),54,fill="#1a1925")
    for poly,tint in [([(23,69),(236,33),(156,113),(78,119)],"#ccbeff"),
                      ([(82,142),(207,120),(138,187),(101,188)],"#ad95ff"),
                      ([(108,205),(157,197),(121,236)],"#9876ed")]:
        d.polygon(poly,fill=tint)
    im.save(icon)
    cmd = [sys.executable,"-B","-m","PyInstaller","--windowed","--onedir","--noconfirm",
           "--noupx","--name","PhantomCam","--icon",str(icon),"--version-file",str(OUT/"version.txt"),
           "--specpath",str(OUT),"--workpath",str(OUT/"work"),"--distpath",str(OUT/"dist"),
           "--add-data",str(ROOT/"assets"/"composite.glsl")+";assets",
           "--collect-binaries","mediapipe","--hidden-import","glcontext.wgl",
           "--hidden-import","matplotlib.backends.backend_agg",
           "--hidden-import","cv2_enumerate_cameras._windows_backend"]
    for mask in ("*.task","*.tflite"):
        cmd.extend(["--add-data",str(ROOT/"models"/mask)+";models"])
    for module in ("sounddevice","pytest","tkinter","IPython","setuptools","pip",
                   "PIL.ImageMath","PIL._imagingmath"):
        cmd.extend(["--exclude-module",module])
    subprocess.run([*cmd,str(ROOT/"PhantomCam.py")], cwd=ROOT, env=build_env(), check=True)
    # Only DirectShow capture is used. Do not ship the unused FFmpeg plugin.
    for path in (APP/"_internal").rglob("opencv_videoio_ffmpeg*.dll"):
        if not path.resolve().is_relative_to(APP.resolve()):
            raise RuntimeError("Unexpected link inside build output")
        path.unlink()
    # MediaPipe and cv2 can load before Qt initializes its private DLL path.
    internal = APP/"_internal"
    for dll in (internal/"PySide6").glob("MSVCP140*.dll"):
        if not (internal/dll.name).exists():
            shutil.copyfile(dll, internal/dll.name)
    copy_notices(inventory)
    audit(inventory)
    binary = APP/"PhantomCam.exe"
    subprocess.run([binary,"--preflight"],env=build_env(),timeout=90,check=True)
    subprocess.run([binary,"--self-test","--report",OUT/"selftest.json"],
                   env=build_env(),timeout=180,check=True)
    if not json.loads((OUT/"selftest.json").read_text())["ok"]:
        raise RuntimeError("Self-test failed")


def installer(smoke=False):
    compiler = OUT/"Inno"/"ISCC.exe"
    if not compiler.is_file():
        raise RuntimeError("Run tools/bootstrap-inno.ps1 first")
    launcher = verify_payload()["PhantomCam.exe"]
    extra = ["/DSmoke=1"] if smoke else []
    subprocess.run([compiler,"/Qp",f"/DAppVersion={BUILD}",f"/DWinVersion={WIN}",
                    f"/DLauncherHash={launcher}",*extra,
                    ROOT/"installer"/"PhantomCam.iss"],check=True,cwd=ROOT,env=build_env())
    if not smoke:
        files = [RELEASE/f"{STEM}-Setup-x64.exe",RELEASE/f"{STEM}-inventory.json"]
        (RELEASE/"SHA256SUMS.txt").write_text(
            "".join(f"{digest(p)}  {p.name}\n" for p in files),encoding="ascii")


if __name__ == "__main__":
    if (sys.prefix == sys.base_prefix or platform.machine().upper() != "AMD64" or
            sys.platform != "win32" or sys.version_info[:3] != (3,13,12)):
        raise SystemExit("Use the dedicated CPython 3.13.12 x64 Windows virtual environment.")
    parser = argparse.ArgumentParser()
    parser.add_argument("--installer",action="store_true")
    parser.add_argument("--smoke",action="store_true")
    args = parser.parse_args()
    RELEASE.mkdir(exist_ok=True,parents=True)
    bundle()
    if args.installer or args.smoke:
        installer(args.smoke)
