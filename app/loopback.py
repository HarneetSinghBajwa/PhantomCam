"""Explicit OBS loopback using only the generated scene. No physical webcam."""
import json
import queue
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from cv2_enumerate_cameras import enumerate_cameras

from .control import EFFECTS
from .engine import Engine
from .renderer import Renderer
from .sample import sample
from .scene import Scene
from .quality import chart, chart_stats, tick


def receive(stop, results):
    devices=[d for d in enumerate_cameras(cv2.CAP_DSHOW)
             if d.name.casefold()=="obs virtual camera"]
    if len(devices)!=1:
        results.put("OBS Virtual Camera unavailable")
        return
    cap=cv2.VideoCapture(devices[0].index,cv2.CAP_DSHOW)
    try:
        cap.set(cv2.CAP_PROP_FRAME_WIDTH,1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT,720)
        while not stop.is_set():
            ok,frame=cap.read()
            if not ok:
                break
            # Only the newest observations matter. Never write images to disk.
            if results.full():
                try:
                    results.get_nowait()
                except queue.Empty:
                    pass
            results.put_nowait((time.monotonic(),frame))
    finally:
        cap.release()


def verify():
    engine=Engine()
    engine.demo_only=False
    engine.publishing=True
    scene=sample()
    renderer=Renderer()
    results=queue.Queue(maxsize=3)
    done=threading.Event()
    report={"ok":False,"matches":{},"received":0}
    reader=threading.Thread(target=receive,args=(done,results),daemon=True)

    def observe(name, reference, timeout):
        target=cv2.resize(reference,(160,90),interpolation=cv2.INTER_AREA)
        start=time.monotonic()
        consecutive=0
        markers=set()
        contrasts=[]
        while time.monotonic()-start<timeout:
            now=time.monotonic()
            if name=="chart":
                tick(reference,int((now-start)*5))
            engine.send_output(reference,now)
            if not reader.is_alive():
                raise RuntimeError("OBS reader stopped")
            while not results.empty():
                item=results.get()
                if isinstance(item,str):
                    raise RuntimeError(item)
                stamp,frame=item
                if stamp<=start:
                    continue
                report["received"]+=1
                small=cv2.resize(frame,(160,90),interpolation=cv2.INTER_AREA)
                error=float(cv2.absdiff(small,target).mean())
                # Also check the central area occupied by the subject.
                center=float(cv2.absdiff(small[:,54:106],target[:,54:106]).mean())
                consecutive=consecutive+1 if error<8 and center<9 else 0
                if name=="chart" and consecutive:
                    report["received_size"]=list(frame.shape[1::-1])
                    stats=chart_stats(frame)
                    markers.add(stats["marker"])
                    contrasts.append(stats["contrast"])
                    report["distinct_markers"]=len(markers)
                    if len(markers)<2:
                        continue
                    report["line_contrast"]={k:min(sample[k] for sample in contrasts)
                                             for k in stats["contrast"]}
                    report["detail_preserved"]=min(report["line_contrast"].values())>=.80
                if consecutive>=5 and engine.sending:
                    report["matches"][name]=dict(error=round(error,2),ms=round(1000*(stamp-start)))
                    return
            time.sleep(max(0,.033-(time.monotonic()-now)))
        raise RuntimeError(f"No matching stream for {name}. "+engine.output_error)

    try:
        engine.send_output(scene[0],time.monotonic())
        if not engine.sending:
            raise RuntimeError(engine.output_error)
        reader.start()
        observe("live",scene[0],9)
        observe("chart",chart(),4)
        for name in EFFECTS:
            renderer.load(Scene(name,*scene))
            observe(name,renderer.render(.4),3)
        engine.s.phase,engine.s.active="Hidden","Crow"
        engine.room=scene[1]
        observe("hidden",engine.room,3)
        # Force a real failed send. Only the saved room is supplied during retry.
        engine.output.close()
        engine.send_output(engine.room,time.monotonic())
        if not engine.health.failures:
            engine.close_output()
            engine.retry_at=time.monotonic()+1
        report["send_errors"]=engine.health.failures
        observe("hidden_reconnected",engine.room,10)
        engine.s.phase="Live"
        observe("return",scene[0],4)
        report["ok"]=True
    except Exception as exc:
        report["error"]=str(exc)
    finally:
        done.set()
        if reader.is_alive():
            reader.join(1)
        engine.close_output()
        renderer.close()
    return report


if __name__=="__main__":
    import sys
    report=verify()
    output=json.dumps(report,indent=2)
    if len(sys.argv)>1:
        Path(sys.argv[1]).write_text(output,encoding="utf-8")
    print(output)
    sys.exit(0 if report["ok"] else 1)
