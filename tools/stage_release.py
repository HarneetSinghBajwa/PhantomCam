"""Prepare reviewed files for a future GitHub draft. No network or publication."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app import BUILD, REPO
from app.versioning import windows

CHECKS=("clean_install","optional_obs","upgrade","rollback","uninstall","native_licenses",
        "corresponding_source","obs_loopback","hidden_recovery","meet_all_effects",
        "minimized","zero_exposure","accessible_ui","release_review")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,text=True).strip()


def stage(review):
    windows(BUILD)
    commit=git("rev-parse","HEAD")
    if git("status","--porcelain"):
        raise ValueError("Use a clean checkout of the reviewed release commit")
    subprocess.run([sys.executable,ROOT/"tools/check_source.py"],cwd=ROOT,check=True)
    folder=ROOT/".build"/"release"
    name=f"PhantomCam-{BUILD}"
    files=[folder/f"{name}-Setup-x64.exe",folder/f"{name}-inventory.json",
           folder/f"{name}-third-party-source.tar.gz"]
    data=json.loads(review.read_text(encoding="utf8"))
    if data.get("commit")!=commit or data.get("version")!=BUILD:
        raise ValueError("Review does not match this build")
    for check in CHECKS:
        if data.get(check) is not True:
            raise ValueError(f"Review required for {check}")
    for file in files:
        if file.is_symlink() or not file.is_file() or digest(file)!=data.get(file.name):
            raise ValueError(f"Missing or changed after review: {file.name}")
    manifest=json.loads(files[1].read_text(encoding="utf8"))
    if manifest.get("version")!=BUILD or not manifest.get("payload"):
        raise ValueError("Inventory does not match")
    folder_out=ROOT/".build"/f"reviewed-{BUILD}"
    folder_out.mkdir(exist_ok=False)
    for file in files:
        dest=folder_out/file.name
        shutil.copyfile(file,dest)
        if digest(dest)!=data[file.name]:
            raise RuntimeError("Copied artifact differs from review")
    src=folder_out/f"{name}-source.tar.gz"
    git("archive","--format=tar.gz",f"--prefix={name}/",f"--output={src}",commit)
    info=dict(repository=REPO,tag="v"+BUILD,commit=commit,version=BUILD,
              target="Windows 11 x64",signed=False,python=manifest.get("python"))
    (folder_out/"build.json").write_text(json.dumps(info,indent=2),encoding="utf8")
    sums="".join(f"{digest(p)}  {p.name}\n" for p in sorted(folder_out.iterdir()))
    (folder_out/"SHA256SUMS.txt").write_text(sums,encoding="ascii")
    print("Staged for manual draft review:",folder_out)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review",type=Path)
    opts=parser.parse_args()
    stage(opts.review)
