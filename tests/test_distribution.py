"""Device-free acceptance tests for the public distribution boundary."""
import json
import os
import struct
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QNetworkReply, QNetworkRequest
from app import engine, output, updates, prerequisites
from app.capture import choose, input_mode, AUTO
from app.control import EFFECTS
from app.desktop import preferences
from app.tutorial import Tutorial
from app.versioning import version, windows


def active():
    e = engine.Engine()
    e.camera = SimpleNamespace(error="",opened=1.)
    e.demo_only = False
    return e


def test_preview_practice_and_reconnect_need_opt_in(monkeypatch):
    e=active()
    monkeypatch.setattr(engine,"obs_installed",lambda: True)
    attempts=[]
    monkeypatch.setattr(e,"connect_output",lambda: attempts.append(True))
    for cmd in ("reconnect","practice","publish","practice","reconnect"):
        e.command((cmd,),object(),5.)
        e.send_output(object(),5.)
        assert not e.publishing
    assert not attempts
    e.command(("publish",),object(),6.)
    assert e.publishing
    e.command(("stop_output",),object(),7.)
    e.command(("reconnect",),object(),9.)
    e.send_output(object(),90.)
    assert not attempts and not e.publishing and not e.sending


@pytest.mark.parametrize("key",["stalled","camera_lost","demo_only","practice","review","pending","start_cal"])
def test_no_output_while_unready(monkeypatch,key):
    monkeypatch.setattr(engine,"obs_installed",lambda:True)
    e=active()
    setattr(e,key,True)
    e.command(("publish",),object(),1.)
    assert not e.publishing


def test_hidden_reconnect_and_stop(monkeypatch):
    e=active()
    e.room=object()
    live=object()
    e.s.phase="Hidden"
    e.s.active="Crow"
    monkeypatch.setattr(engine,"obs_installed",lambda:False)
    e.command(("publish",),live,3.)
    assert not e.publishing
    monkeypatch.setattr(engine,"obs_installed",lambda:True)
    e.command(("publish",),live,3.)
    sent=[]
    def reconnect():
        e.output=SimpleNamespace(send=sent.append,close=lambda:None)
    monkeypatch.setattr(e,"connect_output",reconnect)
    for t in [4.,6.]:
        e.command(("reconnect",),live,t)
        e.send_output(live,t)
        assert e.s.hidden and e.s.active=="Crow"
    e.command(("stop_output",),live,7.)
    e.send_output(live,10.)
    assert sent==[e.room,e.room]
    assert e.s.hidden and e.output is None and not e.health.remote


def test_recovery_rejects_replaced_device(monkeypatch):
    e=active()
    e.source_name="Webcam"
    e.source_path="old-device"
    e.camera=SimpleNamespace(index=1,quit=SimpleNamespace(set=lambda:None),is_alive=lambda:False)
    e.camera_lost=True
    e.camera_retry=0
    monkeypatch.setattr(engine,"device_inventory",lambda:([(1,"Webcam")],{1:"other-device"}))
    monkeypatch.setattr(engine,"Camera",lambda *a:pytest.fail("Changed device opened"))
    e.recover_camera(3.)
    assert e.camera_lost


def test_nv12_slots_are_ordered_and_preserve_orientation():
    buf=bytearray(output.SIZE)
    output.prepare(buf)
    assert struct.unpack_from("<9I4xQ",buf)==(0,0,1,*output.OFFSETS,0,1280,720,333333)
    for seq in (1,2,3,4,0xffffffff,0):
        bgr=np.zeros((720,1280,3),dtype=np.uint8)
        bgr[:,:640]=(35,87,217)
        bgr[:,640:]=(195,77,19)
        output.commit(buf,bgr,seq)
        assert struct.unpack_from("<3I",buf)==(seq,seq,output.READY)
        start=output.OFFSETS[seq%3]
        assert start%32==0 and struct.unpack_from("<Q",buf,start)[0]>0
        plane=np.frombuffer(buf,np.uint8,offset=start+32,count=1280*1080).reshape(1080,1280)
        recovered=cv2.cvtColor(plane,cv2.COLOR_YUV2BGR_NV12)
        assert cv2.absdiff(bgr,recovered).max()<=3
    with pytest.raises(ValueError):
        output.commit(buf,bgr[:30],1)


@pytest.mark.skipif(os.name!="nt",reason="Windows file mappings")
def test_private_windows_mapping_exclusive(monkeypatch):
    # Never use OBS's mapping or any real capture filter.
    from uuid import uuid4
    monkeypatch.setattr(output,"NAME","Local\\PhantomCam-test-"+uuid4().hex)
    channel=output.ObsOutput()
    try:
        with pytest.raises(RuntimeError,match="busy"):
            output.ObsOutput()
        channel.send(np.zeros((720,1280,3),np.uint8))
        assert struct.unpack_from("<3I",channel.buf)==(1,1,2)
    finally:
        channel.close()
    channel.close()
    with pytest.raises(RuntimeError):
        channel.send(None)
    output.ObsOutput().close()


def release(v):
    filename=f"PhantomCam-{v}-Setup-x64.exe"
    return dict(tag_name="v"+v,prerelease="beta" in v,draft=False,
                body=updates.MARKER+"\nFixes for camera setup",
                assets=[dict(name=filename,state="uploaded",
                         browser_download_url=f"{updates.RELEASES}/download/v{v}/{filename}")])


@pytest.mark.parametrize("invalid",["2.1","01.4.0","1.0.0-beta.0","2.1.1-alpha.3",
                                    "0.1.0-beta.65535","65536.1.1",None,"1.2.3\n"])
def test_version_rejects_invalid_or_out_of_bounds(invalid):
    assert version(invalid) is None
    with pytest.raises(ValueError):
        windows(invalid)


def test_upgrade_channels_and_numeric_order():
    ordered=["0.1.0-beta.2","0.1.0-beta.10","0.1.0","0.1.1-beta.1"]
    assert sorted(ordered[::-1],key=windows)==ordered
    entries=[release(v) for v in ordered]
    assert updates.select_release(entries,"0.1.0-beta.1")[0]=="v0.1.1-beta.1"
    assert updates.select_release(entries,"0.0.9")[0]=="v0.1.0"
    assert updates.select_release(entries,"0.1.0") is None


@pytest.mark.parametrize("change",[dict(body="Withdrawn"),dict(prerelease=True),dict(draft=True),
                                  dict(assets=[]),dict(tag_name="v1.2.3/other")])
def test_rejects_unpublished_assets(change):
    assert updates.select_release([{**release("1.2.3"),**change}]) is None
    entry=release("1.2.3")
    entry["assets"][0]["browser_download_url"]="https://example.org/app.exe"
    assert updates.select_release([entry]) is None


@pytest.fixture(scope="module")
def qt():
    yield QApplication.instance() or QApplication([])


def test_real_qt_request_construction_no_network(qt):
    class Owner(QObject):
        data={"updates":False}
        def cache(self):
            self.cached=True

    class Reply(QObject):
        finished=Signal()
        readyRead=Signal()
        def bytesAvailable(self): return 5
        def abort(self): pass
        def error(self): return QNetworkReply.NetworkError.NoError
        def attribute(self,attr): return 200
        def readAll(self): return json.dumps([release("1.2.3")]).encode()

    calls=[]
    def send(request):
        calls.append(request.url().toString())
        assert bytes(request.rawHeader("User-Agent"))==b"PhantomCam-Windows"
        assert request.attribute(QNetworkRequest.Attribute.RedirectPolicyAttribute)==QNetworkRequest.RedirectPolicy.ManualRedirectPolicy
        return Reply()
    owner=Owner()
    client=updates.Updates(owner)
    client.net=SimpleNamespace(get=send)
    client.check()
    assert not calls
    owner.data["updates"]=True
    client.check()
    assert calls==[updates.API]
    client.pending.finished.emit()
    client.check()
    assert len(calls)==1 and owner.cached and client.offer[0]=="v1.2.3"


@pytest.mark.parametrize("name",EFFECTS)
def test_diagram_tutorial_navigation_and_privacy(qt,name):
    parent=QWidget()
    parent.engine=SimpleNamespace(view={})
    dialog=Tutorial(parent)
    dialog.tabs[name].click()
    assert dialog.effect==name and dialog.picture.renderer().isValid()
    assert dialog.picture.accessibleName() and all(x.text() for x in dialog.steps)
    assert dialog.action.isEnabled() and "sample" in dialog.action.text()
    parent.engine.view.update(camera=True,publishing=False)
    dialog.select(name)
    assert dialog.action.text()=="Try in Practice"
    parent.engine.view["publishing"]=True
    dialog.select(name)
    assert not dialog.action.isEnabled()
    dialog.close()
    parent.close()


def test_private_settings_import_is_bounded(tmp_path):
    target=tmp_path/"settings.json"
    target.write_text(json.dumps(dict(enabled=["Dove","invalid"],profile="Personalized",
        personal=dict(gap=.31,pull=.3,travel=.36,speed=3,raw="private"),notice="true",
        camera=True,publishing=True,formats={"USB":[]},preset="wild")))
    assert preferences(tmp_path)==dict(enabled=["Dove"],profile="Personalized",formats={},
                                      personal=dict(gap=.31,pull=.3,travel=.36,speed=3))
    target.write_text('{"schema":2}')
    assert preferences(tmp_path)=={"read_only":True}


def test_capture_preferences_and_speed():
    rates={"720p":10,"480p":29}
    assert choose(rates,"Balanced")=="480p"
    assert choose(rates,"Quality")=="720p"
    assert choose(rates,"Performance")=="480p"
    assert choose({"720p":1},"Quality") is None
    assert input_mode({"formats":{"A":"480p"}},"B")==AUTO


@pytest.mark.parametrize("case", ["short", "oversize", "wrong-hash", "redirect", "timeout", "cancel", "valid"])
def test_download_integrity_and_cleanup(qt, monkeypatch, tmp_path, case):
    from hashlib import sha256
    from io import BytesIO
    expected = b"vendor bytes"
    content = {"short": expected[:-1], "oversize": expected+b"!", "wrong-hash": b"X"+expected[1:]}.get(case, expected)
    worker = prerequisites.Fetch()
    class Response(BytesIO):
        status = 200
        def geturl(self):
            return "https://example.org" if case=="redirect" else prerequisites.URL
        def read(self, size):
            if case=="timeout":
                raise TimeoutError
            return super().read(size)
    monkeypatch.setattr(prerequisites, "PROFILE", tmp_path)
    monkeypatch.setattr(prerequisites, "SIZE", len(expected))
    monkeypatch.setattr(prerequisites, "SHA256", sha256(expected).hexdigest())
    monkeypatch.setattr(prerequisites.urllib.request, "build_opener",
                        lambda *a: SimpleNamespace(open=lambda *a, **kw: Response(content)))
    monkeypatch.setattr(worker, "isInterruptionRequested", lambda: case=="cancel")
    signatures = []
    def publisher(*args, **kwargs):
        signatures.append(True)
        return SimpleNamespace(returncode=0, stdout=prerequisites.SIGNER.encode())
    monkeypatch.setattr(prerequisites.subprocess, "run", publisher)
    worker.run()
    assert signatures == ([True] if case=="valid" else [])
    if case=="valid":
        assert worker.path.read_bytes()==expected and not worker.error
    else:
        assert worker.path is None and not list((tmp_path/"Setup").iterdir())
        assert bool(worker.error) == (case!="cancel")


@pytest.mark.parametrize("case", ["withdrawn", "timeout", "oversize", "invalid", "active", "valid"])
def test_update_review_rechecks_before_opening(qt, monkeypatch, case):
    owner = QObject()
    owner.data = {}
    owner.cache = lambda: None
    owner.can_notify = lambda: case!="active"
    client = updates.Updates(owner)
    entry = release("1.2.3")
    client.offer = updates.select_release([entry])
    client.opening = client.offer[0]
    if case=="withdrawn":
        entry["body"]="Withdrawn"
    payload = b"{" if case=="invalid" else json.dumps([entry]).encode()
    opened = []
    deleted = []
    monkeypatch.setattr(updates.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    reply = SimpleNamespace(error=lambda: QNetworkReply.NetworkError.NoError,
        bytesAvailable=lambda: updates.MAX_BYTES+1 if case=="oversize" else len(payload),
        attribute=lambda attr: 503 if case=="timeout" else 200, rawHeader=lambda key: b"",
        readAll=lambda: payload, deleteLater=lambda: deleted.append(True))
    client.finish(reply, True)
    assert deleted and client.opening is None
    assert opened == ([updates.RELEASES+"/tag/v1.2.3"] if case=="valid" else [])


def test_vendor_download_rejects_unknown_assets(tmp_path):
    assert prerequisites.allowed(prerequisites.URL)
    for url in ("http://github.com/", "https://github.com.invalid/", "https://github.com@invalid/"):
        assert not prerequisites.allowed(url)
    path=tmp_path/"invalid.exe"
    path.write_bytes(b"invalid")
    with pytest.raises(ValueError,match="unrecognized"):
        prerequisites.validate(path)


@pytest.mark.parametrize("valid",[True,False])
def test_publisher_check_uses_windows_security_modules(monkeypatch,tmp_path,valid):
    from hashlib import sha256
    from pathlib import Path
    path=tmp_path/"vendor's signed file.exe"
    content=b"test vendor bytes"
    path.write_bytes(content)
    monkeypatch.setattr(prerequisites,"SIZE",len(content))
    monkeypatch.setattr(prerequisites,"SHA256",sha256(content).hexdigest())
    monkeypatch.setenv("PSModulePath","unrelated-parent-modules")
    def fake(cmd,env,**kwargs):
        assert Path(env["PSModulePath"])==Path(cmd[0]).parent/"Modules"
        assert env["PHANTOMCAM_VENDOR_FILE"]==str(path.resolve())
        assert str(path) not in cmd[-1]
        assert "Get-AuthenticodeSignature" in cmd[-1]
        assert "-NoProfile" in cmd
        return SimpleNamespace(returncode=0,stdout=(prerequisites.SIGNER if valid else "OTHER").encode())
    monkeypatch.setattr(prerequisites.subprocess,"run",fake)
    if valid:
        prerequisites.validate(path)
    else:
        with pytest.raises(ValueError,match="publisher"):
            prerequisites.validate(path)


@pytest.mark.parametrize("valid",[True,False])
def test_installer_launch_requires_second_validation(qt,monkeypatch,tmp_path,valid):
    filename=vendor_file(monkeypatch,tmp_path)
    actions=[]
    def validate(path):
        actions.append("verify")
        if not valid:
            raise ValueError
    monkeypatch.setattr(prerequisites,"validate",validate)
    monkeypatch.setattr(prerequisites.os,"startfile",lambda path,op,params,cwd:actions.append((path,op,params)))
    states=iter([False,True])
    monkeypatch.setattr(prerequisites,"obs_installed",lambda:next(states))
    worker=prerequisites.Launch(None,filename)
    worker.run()
    assert actions==(["verify",(str(filename),"runas","/S")] if valid else ["verify"])
    assert ("registered" in worker.message) is valid


def vendor_file(monkeypatch,tmp_path):
    monkeypatch.setattr(prerequisites,"PROFILE",tmp_path)
    monkeypatch.setattr(prerequisites,"obs_installed",lambda:False)
    monkeypatch.setattr(prerequisites,"studio_present",lambda:False)
    monkeypatch.setattr(prerequisites,"validate",lambda path:None)
    monkeypatch.setattr(prerequisites.os,"startfile",lambda *a,**k:pytest.fail("unexpected launch"))
    path=tmp_path/"Setup"/prerequisites.NAME
    path.parent.mkdir()
    path.write_bytes(b"test fixture")
    return path


@pytest.mark.parametrize("case",["registered","existing","declined","timeout","wrong-path"])
def test_automatic_obs_setup_guards(qt,monkeypatch,tmp_path,case):
    path=vendor_file(monkeypatch,tmp_path)
    if case=="registered":
        monkeypatch.setattr(prerequisites,"obs_installed",lambda:True)
    elif case=="existing":
        monkeypatch.setattr(prerequisites,"studio_present",lambda:True)
    elif case=="declined":
        def deny(*args,**kwargs):
            error=OSError()
            error.winerror=1223
            raise error
        monkeypatch.setattr(prerequisites,"request_install",deny)
    elif case=="timeout":
        monkeypatch.setattr(prerequisites,"request_install",lambda p:None)
        stamps=iter([0,301])
        monkeypatch.setattr(prerequisites,"time",SimpleNamespace(monotonic=lambda:next(stamps)))
    else:
        path=path.rename(tmp_path/prerequisites.NAME)
    worker=prerequisites.Launch(None,path)
    worker.run()
    expected={"registered":"already registered","existing":"Repair","timeout":"Check again",
              "declined":"declined","wrong-path":"Could not verify"}
    assert expected[case] in worker.message


def test_installer_stays_readable_and_immutable(tmp_path):
    path=tmp_path/"fixture.bin"
    path.write_bytes(b"test")
    with prerequisites.locked_file(path):
        assert path.read_bytes()==b"test"
        with pytest.raises(PermissionError):
            path.write_bytes(b"changed")
        with pytest.raises(PermissionError):
            path.rename(tmp_path/"new")
    path.write_bytes(b"after")


@pytest.mark.parametrize("mode",["missing","repair","registered","decline","cancel","closing"])
def test_setup_choices_and_consent(qt,monkeypatch,tmp_path,mode):
    from PySide6.QtCore import QTimer
    path=vendor_file(monkeypatch,tmp_path)
    monkeypatch.setattr(prerequisites,"studio_present",lambda:mode=="repair")
    panel=QWidget()
    panel.stopping=False
    panel.poll=QTimer(panel)
    commands=[]
    panel.engine=SimpleNamespace(view=dict(camera=False,obs=mode=="registered"),post=commands.append)
    dialog=prerequisites.Setup(panel)
    dialog.show()
    qt.processEvents()
    assert dialog.install.isVisible()==(mode in ("missing","decline","cancel","closing"))
    if mode in ("decline","cancel","closing"):
        answers=[]
        def decline(*args):
            if mode=="closing":
                panel.stopping=True
                return prerequisites.QMessageBox.StandardButton.Yes
            answers.append("no")
            return prerequisites.QMessageBox.StandardButton.No
        monkeypatch.setattr(prerequisites.QMessageBox,"question",decline)
        # A completed thread can report no interruption while finished is queued.
        monkeypatch.setattr(prerequisites,"Launch",lambda *a:pytest.fail("unexpected setup"))
        dialog.fetch=SimpleNamespace(path=path,error="",isInterruptionRequested=lambda:False,
                                     requestInterruption=lambda:None,deleteLater=lambda:None)
        if mode=="cancel":
            dialog.reject()
        dialog.finished_download()
        assert not dialog.fetch and answers==(["no"] if mode=="decline" else [])
    assert commands==["refresh_devices"]
    dialog.close()
    from PySide6.QtCore import QEvent
    qt.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    panel.close()
    qt.processEvents()
