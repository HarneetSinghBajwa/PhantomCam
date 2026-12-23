"""Optional --self-test runs a camera-free check in the packaged environment."""
import json
from pathlib import Path
import sys
import time
import traceback

def verify(app):
    from . import BUILD
    result={"ok":False,"build":BUILD,"camera_opened":False}
    panel=None
    try:
        from .ui import Panel
        from .vision import Vision
        from .control import EFFECTS
        from .desktop import DEFAULTS,Hotkeys
        panel=Panel(testing=True)
        panel.show()
        def wait(predicate,timeout=35):
            end=time.monotonic()+timeout
            while not predicate():
                if time.monotonic()>end:
                    raise RuntimeError(f"Engine timeout at {panel.engine.sample_steps!r}. "+panel.last_msg)
                app.processEvents()
                time.sleep(.01)
        wait(lambda:panel.engine.view.get("ready"))
        result["renderer"]=panel.engine.view["renderer"]
        result["obs_registered"]=panel.engine.view["obs"]
        result["camera_count"]=len(panel.engine.view["devices"])
        result["backend"]="OBS NV12 / Windows x64"
        result["key_count"]=len({Hotkeys.parse(k) for k in DEFAULTS.values()})
        v=Vision()
        try:
            src=panel.engine.demo[1]
            v.mask(src)
            v.hands(src,1)
            v.exclusion_zone(src,1.)
            v.eyes(src)
        finally:
            v.close()
        result["models_loaded"]=True
        from .tutorial import Tutorial
        from PySide6.QtNetwork import QSslSocket
        guide=Tutorial(panel)
        result["tls"]=QSslSocket.supportsSsl()
        if not result["tls"]:
            raise RuntimeError("No working Qt HTTPS backend")
        for name in EFFECTS:
            guide.tabs[name].click()
            if not guide.picture.renderer().isValid() or guide.effect!=name:
                raise RuntimeError("Invalid tutorial diagram for "+name)
            # Collect at compositor publication time so a slow UI poll cannot
            # skip a short hidden interval on the way back to live.
            panel.engine.sample_steps=[]
            panel.cards[name].title.click()
            wait(lambda:("", "Live") in panel.engine.sample_steps and
                 (name, "Returning") in panel.engine.sample_steps and
                 panel.engine.sample_steps[-1]==("", "Live"))
            expected=[(name,"Exiting"),(name,"Hidden"),(name,"Returning"),("","Live")]
            if panel.engine.sample_steps[-4:]!=expected:
                raise RuntimeError(f"Unexpected effect sequence {panel.engine.sample_steps!r}")
            if panel.engine.camera or panel.engine.publishing or panel.engine.health.sent:
                raise RuntimeError("Sample was not isolated")
            result[name]="passed"
        guide.close()
        result["guides"]=len(EFFECTS)
        result["frames_published"]=panel.engine.health.sent
        result["graphics_warning"]=panel.engine.view["problem"]
        result["ok"]=True
    except Exception:
        result["error"]=traceback.format_exc()
    finally:
        if panel:
            panel.shutdown()
        log=json.dumps(result,indent=2)
        if sys.stdout is not None:
            print(log)
        if "--report" in sys.argv:
            Path(sys.argv[sys.argv.index("--report")+1]).write_text(log,encoding="utf-8")
    return 0 if result["ok"] else 1
