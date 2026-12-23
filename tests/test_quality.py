import cv2
import numpy as np
import pytest
from app import capture
from app.quality import chart, chart_stats, tick
import threading


def test_codec_requested_last_and_explicit_choice_wins():
    calls=[]
    class Device:
        def set(self,key,value):
            calls.append((key,value))
    capture.configure(Device(),"720p MJPG")
    assert calls[-1]==(cv2.CAP_PROP_FOURCC,cv2.VideoWriter_fourcc(*"MJPG"))
    assert capture.input_mode({},"Integrated Webcam")==capture.AUTO
    assert capture.input_mode({"capture":"480p"},"Integrated Webcam")=="480p"
    assert capture.input_mode({},"USB")==capture.AUTO


@pytest.mark.parametrize("fps,height,ready",[(20,720,True),(10,720,False),(30,480,False)])
def test_hd_probe_checks_delivered_size_and_cadence(monkeypatch,fps,height,ready):
    clock=[0.]
    class Device:
        count=0
        def read(self):
            self.count+=1
            clock[0]+=1/fps
            return True,np.full((height,1280,3),self.count+4,np.uint8)
    monkeypatch.setattr(capture.time,"monotonic",lambda:clock[0])
    assert bool(capture.hd_ready(Device(),threading.Event()))==ready


def test_video_geometry():
    image=chart()
    assert capture.video_frame(image) is image
    low=cv2.resize(image,(640,360),interpolation=cv2.INTER_AREA)
    full=np.pad(low,((60,60),(0,0),(0,0)))
    assert np.array_equal(capture.video_frame(full),cv2.resize(low,(1280,720)))


def test_chart_detects_real_detail_loss():
    image=chart()
    tick(image,0)
    assert chart_stats(image)["marker"]==0
    tick(image,1)
    stats=chart_stats(image)
    assert stats["marker"]==1 and min(stats["contrast"].values())>.99
    tiny=cv2.resize(image,(640,360),interpolation=cv2.INTER_AREA)
    with pytest.raises(ValueError):
        chart_stats(tiny)
    assert chart_stats(capture.video_frame(tiny))["contrast"]["1"]<.03
    assert chart_stats(cv2.GaussianBlur(image,(7,7),2))["contrast"]["2"]<.15


def test_camera_probe_does_not_call_upsampling_hd(monkeypatch):
    class Fake:
        def isOpened(self): return True
        def set(self,*args): return True
        def get(self,key): return cv2.VideoWriter_fourcc(*"YUY2")
        frames=0
        released=False
        def read(self):
            self.frames+=1
            return True,np.full((480,640,3),self.frames,np.uint8)
        def release(self): self.released=True
    device=Fake()
    monkeypatch.setattr(capture.cv2,"VideoCapture",lambda *_:device)
    times=iter(k*.025 for k in range(400))
    monkeypatch.setattr(capture.time,"monotonic",lambda:next(times))
    stats=capture.probe(0,"720p MJPG")
    assert not stats["size_matches"] and stats["format"]=="YUY2"
    assert stats["size"]==[640,480] and stats["fps"]==20
    assert device.released
