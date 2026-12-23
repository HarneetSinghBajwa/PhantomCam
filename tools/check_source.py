"""Check the Git index before a public push, without printing sensitive matches."""
import ast
from hashlib import sha256
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.preflight import MODELS_SHA256, SHADER_SHA256

ROOT_FILES={"Download/README.md","README.md","LICENSE","SECURITY.md","CONTRIBUTING.md","CHANGELOG.md",
            "THIRD_PARTY.md",".gitignore",".gitattributes","PhantomCam.py","package.py",
            "requirements-lock.txt","requirements.txt"}
FOLDERS={"app":{".py"},"assets":{".glsl"},"tests":{".py"},"docs":{".md",".png"},
         ".github":{".md",".yml"},"installer":{".iss",".txt"},"tools":{".py",".ps1"},
         "models":{".txt",".md"}}
IMAGES={"docs/"+name+".png" for name in ("panel","Crow","Dove","Portal","Snap")}
DENY=re.compile(r"(?i)(?:[A-Z]:[\\/]+users[\\/]|/home/[a-z0-9._-]+/|"
                r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_)[a-z0-9_]{20,}|"
                r"AKIA[0-9A-Z]{16}|meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}|"
                r"[\w.+-]+@(?:gmail|outlook|hotmail|yahoo)\.com\b)")


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)


def validate():
    files=git("ls-files","-z","--stage").decode().split("\0")
    found=set()
    errors=[]
    for entry in filter(None,files):
        mode,raw=entry.split("\t",1)
        path=PurePosixPath(raw)
        found.add(raw)
        if not mode.startswith(("100644 ","100755 ")) or len(path.parts)>3:
            errors.append((raw,"link, nested repository or unexpected depth"))
            continue
        data=git("show",":"+raw)
        if path.parent.as_posix()=="models" and path.name in MODELS_SHA256:
            if sha256(data).hexdigest()!=MODELS_SHA256[path.name]:
                errors.append((raw,"model checksum"))
            continue
        if raw=="assets/composite.glsl" and sha256(data).hexdigest()!=SHADER_SHA256:
            errors.append((raw,"shader checksum"))
        if raw not in ROOT_FILES and path.suffix not in FOLDERS.get(path.parts[0],set()):
            errors.append((raw,"not on source allowlist"))
            continue
        if len(data)>1024*1024:
            errors.append((raw,"oversize"))
            continue
        if raw in IMAGES:
            import io
            from PIL import Image
            with Image.open(io.BytesIO(data)) as image:
                if image.format!="PNG" or image.getexif() or image.text:
                    errors.append((raw,"unexpected image or embedded metadata"))
                image.load()
            continue
        try:
            text=data.decode("utf-8-sig")
            if "\x00" in text or DENY.search(text):
                errors.append((raw,"private data pattern or binary bytes"))
            if path.suffix==".py":
                ast.parse(text,filename=raw)
        except (UnicodeError,SyntaxError):
            errors.append((raw,"unexpected encoding or syntax"))
    needed=ROOT_FILES|IMAGES|{'assets/composite.glsl'}|{"models/"+name for name in MODELS_SHA256}
    errors.extend((s,"missing") for s in sorted(needed-found))
    if errors:
        for name,reason in errors:
            print(name,reason)
        raise SystemExit(1)
    print(f"Checked {len(found)} tracked paths including {len(IMAGES)} demo screenshots and {len(MODELS_SHA256)} pinned models.")


if __name__=="__main__":
    validate()
