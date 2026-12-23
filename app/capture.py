"""Local, explicit webcam throughput comparison. No output or frame recording."""
import time
import cv2
import numpy as np

MODES = {"720p": (1280,720,None), "720p MJPG": (1280,720,"MJPG"),
         "480p": (640,480,None), "480p MJPG": (640,480,"MJPG")}
AUTO="Auto · HD first"


PRESETS = ("Quality", "Balanced", "Performance")


def input_mode(data,device):
    saved = data.get("formats",{}).get(device,data.get("capture"))
    return saved if saved in MODES else AUTO


def choose(rates, preset):
    """Compare delivered rates only. Manual choices bypass this function."""
    hd = [k for k in rates if k.startswith("720") and rates[k] >= 7]
    if hd and preset != "Performance":
        best = max(hd, key=rates.get)
        if preset == "Quality" or rates[best] >= 15:
            return best
    return recommend(rates) if rates and max(rates.values()) >= 7 else None


def sample_rate(cap, stop):
    stamps, previous = [], None
    deadline = time.monotonic()+1.45
    while not stop.is_set() and time.monotonic() < deadline:
        ok, frame = cap.read()
        if not ok:
            break
        patch = frame[::16,::16]
        if patch.max() <= 2 or np.array_equal(patch,previous):
            continue
        previous = patch.copy()
        stamps.append(time.monotonic())
        if len(stamps) == 10:
            break
    if len(stamps)<7 or max(np.diff(stamps[2:])) >= .18:
        return 0
    return (len(stamps)-3)/max(.001,stamps[-1]-stamps[2])


def open_stream(index, mode, preset, stop):
    automatic = mode == AUTO
    candidates = ["720p MJPG","720p","480p","480p MJPG"] if automatic else [mode]
    rates = {}
    cap = None
    # Bound retries, release every unsuccessful DirectShow handle before reopening.
    deadline = time.monotonic()+5.6
    try:
        for name in candidates:
            if stop.is_set() or (rates and time.monotonic() >= deadline):
                break
            cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
            if not cap.isOpened():
                raise RuntimeError("Camera busy or blocked. Close other camera apps and retry.")
            configure(cap,name)
            if not automatic:
                chosen,cap = cap,None
                return chosen,name,"Manual format"
            fps = sample_rate(cap,stop)
            actual = tuple(round(cap.get(k)) for k in (cv2.CAP_PROP_FRAME_WIDTH,cv2.CAP_PROP_FRAME_HEIGHT))
            if actual == MODES[name][:2] and fps:
                rates[name] = fps
                if ((preset != "Performance" and fps >= 15 and name.startswith("720")) or
                        (preset == "Performance" and fps >= 27 and name.startswith("720"))):
                    chosen,cap = cap,None
                    return chosen,name,f"Stable HD · {fps:.1f} fresh fps"
            cap.release()
            cap=None
            if name=="480p" and rates.get(name,0)>=27:
                break
        winner=choose(rates,preset)
        if not winner or stop.is_set():
            raise RuntimeError("No stable camera signal. Check the lens or choose a format in Settings.")
        cap=cv2.VideoCapture(index,cv2.CAP_DSHOW)
        if not cap.isOpened():
            raise RuntimeError("Camera is in use.")
        configure(cap,winner)
        chosen,cap=cap,None
        return chosen,winner,f"{preset} · "+", ".join(f"{k} {v:.1f} fps" for k,v in rates.items())
    finally:
        if cap is not None:
            cap.release()


def hd_ready(cap,stop):
    """Short startup probe before any camera image reaches the compositor."""
    stamps=[]
    previous=None
    started=time.monotonic()
    while not stop.is_set() and time.monotonic()-started<1.6:
        ok,frame=cap.read()
        if not ok or frame.shape[:2]!=(720,1280):
            break
        sample=frame[::16,::16]
        if sample.max()<=2 or np.array_equal(previous,sample):
            continue
        previous=sample.copy()
        stamps.append(time.monotonic())
        if len(stamps)==10:
            # Skip startup buffers before estimating fresh frame delivery.
            return stamps[-1]-stamps[2]<=7/15 and max(np.diff(stamps[2:]))<.18
    return False


def configure(cap, name):
    width, height, code = MODES.get(name, MODES["720p"])
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    cap.set(cv2.CAP_PROP_FPS, 30)
    # DirectShow can revert to uncompressed YUY2 on a size or FPS change.
    # Select the codec last and verify it *after* reading the first frame.
    if code:
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*code))


def format_name(cap):
    """Only for diagnostics. Some DirectShow drivers do not report the codec."""
    try:
        raw=int(cap.get(cv2.CAP_PROP_FOURCC))
        code=raw.to_bytes(4,"little").decode("ascii")
        return code if code.isprintable() and code.strip() else "unknown"
    except (ValueError, OverflowError, AttributeError, cv2.error):
        return "unknown"


def video_frame(frame, width=1280, height=720):
    """Central 16:9 crop. No resampling at native output size."""
    h,w=frame.shape[:2]
    if (w,h)==(width,height):
        return frame
    cw,ch=min(w,int(h*width/height)),min(h,int(w*height/width))
    x,y=(w-cw)//2,(h-ch)//2
    return cv2.resize(frame[y:y+ch,x:x+cw],(width,height),
                      interpolation=cv2.INTER_AREA if cw>width else cv2.INTER_LINEAR)


def recommend(rates):
    valid = {k:v for k,v in rates.items() if k in MODES and v>=7}
    if not valid:
        return "720p"
    best = max(valid.values())
    # Prefer higher resolution when the speed difference is small.
    return next(k for k in MODES if valid.get(k,0) >= best*.85)


def probe(index,mode,preview=None):
    cap=cv2.VideoCapture(index,cv2.CAP_DSHOW)
    stats={"fresh":0,"duplicates":0,"black":0}
    try:
        if not cap.isOpened():
            return dict(stats,error="unavailable")
        configure(cap,mode)
        start=time.monotonic()
        stamps=[]
        prev=None
        while time.monotonic()-start<6:
            ok,frame=cap.read()
            if not ok:
                break
            now=time.monotonic()
            if "size" not in stats:
                stats.update(size=list(frame.shape[1::-1]),format=format_name(cap))
            patch=frame[::16,::16]
            if patch.max()<=2:
                stats["black"]+=1
            elif np.array_equal(prev,patch):
                stats["duplicates"]+=1
            else:
                stamps.append(now)
                if preview:
                    preview(mode,video_frame(frame))
                if now-stamps[0]>=3.8:
                    break
            prev=patch.copy()
        if stamps:
            stamps=[s for s in stamps if s-stamps[0]>=.8]
        stats["fresh"]=len(stamps)
        if len(stamps)<12 or stamps[-1]-stamps[0]<1.5:
            return dict(stats,error="insufficient fresh frames")
        stats.update(fps=round((len(stamps)-1)/(stamps[-1]-stamps[0]),1),
                     max_gap_ms=round(max(np.diff(stamps))*1000),
                     size_matches=stats["size"]==list(MODES[mode][:2]))
        return stats
    finally:
        cap.release()


def compare(index,preview=None):
    modes={mode:probe(index,mode,preview) for mode in MODES}
    rates={k:v["fps"] for k,v in modes.items() if v.get("size_matches") and
           (not MODES[k][2] or v["format"]==MODES[k][2])}
    return {"fps":rates,"recommended":recommend(rates) if rates and max(rates.values())>=7 else None,
            "modes":modes}
