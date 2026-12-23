"""Windows integrations kept separate from the video path."""
import ctypes
import json
import os
import sys
import tempfile
from pathlib import Path
from ctypes import wintypes
from PySide6.QtGui import QKeySequence
from PySide6.QtCore import Qt
from .paths import PROFILE
from .control import EFFECTS

MAX_SETTINGS=128*1024
KEYS=dict(zip(("Panel","Reset","Return","Calibrate",*EFFECTS),"VXRB1234"))
DEFAULTS={name:"Ctrl+Alt+Shift+"+key for name,key in KEYS.items()}

def preferences(folder=PROFILE):
    """Import only bounded, known preferences. Never restore a camera session."""
    from .profiles import LIMITS, lab_profile, resolve
    from .capture import AUTO, MODES, PRESETS
    try:
        path=folder/"settings.json"
        with path.open("rb") as stream:
            content=stream.read(MAX_SETTINGS+1)
        if len(content)>MAX_SETTINGS:
            return {}
        raw=json.loads(content.decode("utf-8"))
        if not isinstance(raw,dict):
            return {}
        if type(raw.get("schema",1)) is not int or raw.get("schema",1)>1:
            return {"read_only":True}
        data={k:raw[k] for k in ("notice","onboarded","golden","glow","snap_return","updates")
              if type(raw.get(k)) is bool}
        keys=raw.get("keys")
        if isinstance(keys,dict) and all(isinstance(keys.get(k),str) and len(keys[k])<=64 for k in DEFAULTS):
            data["keys"]={k:keys[k] for k in DEFAULTS}
        if isinstance(raw.get("enabled"),list):
            data["enabled"]=[e for e in EFFECTS if e in raw["enabled"]]
        if isinstance(raw.get("formats"),dict):
            data["formats"]={k:v for k,v in raw["formats"].items()
                             if len(k)<512 and isinstance(v,str) and (v in MODES or v==AUTO)}
        for key in ("capture","device_name"):
            if isinstance(raw.get(key),str) and len(raw[key])<512:
                data[key]=raw[key]
        if raw.get("preset") in PRESETS:
            data["preset"]=raw["preset"]
        for key in ("device","last_check"):
            if type(raw.get(key)) is int and 0<=raw[key]<2**40:
                data[key]=raw[key]
        if resolve("Personalized",raw.get("personal")).name=="Personalized":
            data["personal"]={k:raw["personal"][k] for k in LIMITS}
        if "profile" in raw:
            data["profile"]=lab_profile(raw).name
        return data
    except (OSError,ValueError,RecursionError):
        return {}


def save(data):
    if data.get("read_only"):
        raise OSError("Settings belong to a newer release")
    PROFILE.mkdir(parents=True,exist_ok=True)
    content=json.dumps({**data,"schema":1},indent=2).encode("utf-8")
    if len(content)>MAX_SETTINGS:
        raise OSError("Preferences exceed the size limit")
    # Write beside the destination so replacement is atomic on this volume.
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=PROFILE,prefix="settings-",suffix=".tmp",delete=False) as stream:
            temp=Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(PROFILE/"settings.json")
        temp=None
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

class Hotkeys:
    def __init__(self,hwnd):
        self.hwnd=wintypes.HWND(int(hwnd))
        self.bound={}
        self.api=ctypes.windll.user32 if sys.platform=="win32" else None

    @staticmethod
    def parse(text):
        seq=QKeySequence(text)
        if seq.count()!=1:
            raise ValueError("Use one shortcut per action.")
        combo=seq[0]
        vk=combo.key().value
        mods=combo.keyboardModifiers()
        ctrl=bool(mods & Qt.KeyboardModifier.ControlModifier)
        alt=bool(mods & Qt.KeyboardModifier.AltModifier)
        shift=bool(mods & Qt.KeyboardModifier.ShiftModifier)
        if not (ctrl and alt) or mods & Qt.KeyboardModifier.MetaModifier or not (48<=vk<=57 or 65<=vk<=90):
            raise ValueError("Use Ctrl + Alt, optional Shift, then a letter or digit.")
        return (0x4000|1|2|(4 if shift else 0),vk)

    def clear(self):
        for ident in self.bound:
            self.api.UnregisterHotKey(self.hwnd,ident)
        self.bound.clear()

    def bind(self,keys):
        pairs=[self.parse(keys[name]) for name in KEYS]
        if len(set(pairs))!=len(pairs):
            raise ValueError("Each action needs its own shortcut.")
        self.clear()
        conflicts=[]
        for i,(name,(mods,vk)) in enumerate(zip(KEYS,pairs),42):
            if self.api and self.api.RegisterHotKey(self.hwnd,i,mods,vk):
                self.bound[i]=name
            else:
                conflicts.append(name)
        return conflicts

    def message(self,ptr):
        msg=wintypes.MSG.from_address(int(ptr))
        if msg.message==0x0312:
            return self.bound.get(msg.wParam)

def singleton():
    if sys.platform!='win32':
        return None
    k=ctypes.WinDLL("kernel32",use_last_error=True)
    k.CreateMutexW.restype=wintypes.HANDLE
    obj=k.CreateMutexW(None,False,"Local\\PhantomCamDesktop_4ea71")
    if obj and ctypes.get_last_error()==183:
        return False
    return obj
