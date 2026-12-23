import time
from PySide6.QtWidgets import QGridLayout, QSystemTrayIcon, QMessageBox, QSizePolicy
from PySide6.QtCore import QTimer, QUrl, QEvent
from PySide6.QtGui import QDesktopServices
from .widgets import (QApplication,QWidget,QFrame,QVBoxLayout,QMenu,Qt,QSize,STYLE,
                      row,icon,label,button,tool,Card,Stage,Options)
from .desktop import Hotkeys, DEFAULTS, preferences, save
from .control import EFFECTS,MODES
from .engine import Engine
from .profiles import lab_profile
from . import BUILD
from .capture import input_mode
from .updates import Updates, RELEASES
from .paths import BASE, PROFILE
from .tutorial import Tutorial
from .prerequisites import Setup
from PySide6.QtWidgets import QFileDialog, QScrollArea
import json

HELP="""1. Start a private preview. In Meeting setup install OBS if needed. Leave the OBS app’s own virtual camera stopped.

2. Press Calibrate. Step out of view for four seconds and confirm the empty room. Keep the laptop still.

3. Choose Manual or Gesture and enable effects. Apply & watch keeps this panel open. Apply & hide runs in the tray. Pause signs stays in effect until you resume. Opening the panel keeps recognition active.

4. Choose Start meeting output when ready. In Meet select OBS Virtual Camera and disable background blur. Confirm your self-view. Stop output leaves the private camera running.

Crow     Start with both hands apart at chest height. Curl the other fingers and bring your upright index fingers side by side. Keep both wrists visible and hold briefly.
Dove     Cross wrists and spread your fingers like wings.
Portal     Choose Practice and Portal guide to learn both directions. Point with one index finger. Trace a full circle back to the green dot. Anticlockwise exits and clockwise returns in the mirrored preview.
Particles     In Deliberate, use your right hand on your right side, away from your face. Hold thumb to middle finger for half a second. When the ring turns green, flick into your palm. Repeat to return.

Lower hands during the animation. Once Hidden, repeat the original sign or snap to reverse that same effect. Snap-to-return works even when Particles exits are off. You can disable it in Settings.

Lower your hands briefly to arm. Practice plays private animations in either direction. The existing camera output continues. No microphone or video recording. Google MediaPipe processes frames locally and may send performance metrics.

Normal and Emergency reset show you live. Turning video off in Meet does not stop the physical camera. Use Stop camera or Quit. The panel can be seen during desktop sharing."""

class Panel(QWidget):
    def __init__(self,testing=False):
        super().__init__(None,Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint)
        self.testing=testing
        self.setObjectName("shell")
        self.setWindowTitle("PhantomCam")
        self.setWindowIcon(icon("logo",size=36))
        self.setStyleSheet(STYLE)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.data={} if testing else preferences()
        self.keys=self.data.get("keys",DEFAULTS.copy())
        self.mode="Normal"
        self.engine=Engine()
        self.conflicts=[]
        self.popup=None
        self.last_msg=""
        self.until=0
        self.stopping=False
        self.applying=False
        self.cal_notice=""
        self.last_status=None
        self.shortcuts=None
        self.layout_widgets()
        area=self.screen().availableGeometry()
        self.setMinimumSize(min(560,area.width()-8),min(640,area.height()-24))
        self.resize(min(594,area.width()-8),min(824,area.height()-24))
        self.move(self.screen().availableGeometry().center()-self.rect().center())
        self.shortcuts=Hotkeys(self.winId())
        self.tray=QSystemTrayIcon(self.windowIcon(),self)
        self.trayMenu=QMenu(self)
        self.trayMenu.addAction("Open PhantomCam",self.reveal)
        self.pauseAction=self.trayMenu.addAction("Pause signs",self.toggle_pause)
        self.reconnectAction=self.trayMenu.addAction("Reconnect OBS",lambda:self.engine.post("reconnect"))
        self.stopOutputAction=self.trayMenu.addAction("Stop meeting output",lambda:self.engine.post("stop_output"))
        self.extendAction=self.trayMenu.addAction("Extend by 60 minutes",self.extend)
        self.trayMenu.addAction("Reappear",lambda:self.engine.post("return"))
        self.trayMenu.addAction("Reset to live video",lambda:self.engine.post("reset"))
        self.trayMenu.addAction("Stop camera",lambda:self.engine.post("stop"))
        self.trayMenu.addSeparator()
        self.trayMenu.addAction("Quit",self.finish)
        self.tray.setContextMenu(self.trayMenu)
        self.tray.activated.connect(self.tray_clicked)
        self.tray.messageClicked.connect(self.reveal)
        if not testing:
            self.tray.show()
            self.bind()
        self.send_options()
        self.engine.start()
        self.updater=Updates(self)
        self.updater.result.connect(self.update_notice)
        self.pending_offer=""
        self.setup_dialog=None
        self.poll=QTimer(self)
        self.poll.timeout.connect(self.refresh)
        self.poll.start(33)
        QApplication.instance().aboutToQuit.connect(self.shutdown)
        self.choose("Normal")
        if not testing:
            QTimer.singleShot(1200,self,self.updater.check)
            if not self.data.get("onboarded"):
                QTimer.singleShot(600,self,self.meeting_setup)

    def layout_widgets(self):
        shell=QVBoxLayout(self)
        shell.setContentsMargins(1,1,1,1)
        scroll=QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea, QScrollArea>QWidget>QWidget{background:#14151b}")
        scroll.setWidgetResizable(True)
        body=QWidget()
        scroll.setWidget(body)
        shell.addWidget(scroll)
        root=QVBoxLayout(body)
        root.setContentsMargins(20,12,20,16)
        root.setSpacing(10)
        head=row(6)
        mark=label("")
        mark.setPixmap(icon("logo",size=28).pixmap(28,28))
        head.addWidget(mark)
        head.addWidget(label("PhantomCam","name"))
        head.addWidget(label(BUILD))
        head.addStretch()
        self.state=label("Camera off","studio")
        head.addWidget(self.state)
        head.addSpacing(6)
        head.addWidget(tool("gear","Camera, colors and shortcuts",self.options))
        self.more=tool("more","Setup, controls and quit",self.menu)
        head.addWidget(self.more)
        head.addWidget(tool("close","Hide to tray",self.conceal))
        root.addLayout(head)
        self.banner=QFrame()
        self.banner.setObjectName("card")
        banner=row(4)
        banner.setContentsMargins(10,5,8,5)
        self.banner.setLayout(banner)
        self.news=label("")
        self.news.setWordWrap(True)
        banner.addWidget(self.news,1)
        banner.addWidget(button("Download on GitHub",lambda:self.updater.review()))
        banner.addWidget(button("Later",self.dismiss,"plain"))
        root.addWidget(self.banner)
        self.banner.hide()
        self.stage=Stage()
        root.addWidget(self.stage,1)
        self.metrics=label("")
        self.metrics.setStyleSheet("color:#b8c5d8;font:600 11px 'Segoe UI';")
        self.metrics.hide()
        root.addWidget(self.metrics)
        actions=row()
        self.camera=button("Start preview",self.toggle_camera,"primary","Open your webcam privately. Meeting output stays off.")
        self.room=button("Calibrate",self.calibrate)
        self.training=button("Practice",self.practice,tip="Try signs or click an effect here. Only your preview changes.")
        self.reset=button("Reset",self.reset_live,"danger","Immediately show real camera video and disable gestures")
        for b,stretch in [(self.camera,3),(self.room,2),(self.training,2),(self.reset,1)]:
            b.setFixedHeight(34)
            actions.addWidget(b,stretch)
        root.addLayout(actions)
        hdr=row()
        self.book=button("Gesture guide",self.tutorial,"plain")
        self.book.setIcon(icon("Gesture"))
        hdr.addWidget(self.book)
        self.publish=button("Meeting setup",self.toggle_output)
        hdr.addWidget(self.publish)
        hdr.addStretch()
        self.time=button("",self.extend,"plain")
        self.time.setFixedHeight(23)
        hdr.addWidget(self.time)
        root.addLayout(hdr)
        bar=QFrame()
        bar.setObjectName("bar")
        bar.setFixedHeight(44)
        group=row(4)
        group.setContentsMargins(4,4,4,4)
        self.modes={}
        for name in MODES:
            b=button("  "+name,lambda name=name:self.choose(name),"seg")
            b.setIcon(icon(name))
            b.setIconSize(QSize(17,17))
            b.setCheckable(True)
            b.setFixedHeight(34)
            self.modes[name]=b
            group.addWidget(b,1)
        bar.setLayout(group)
        root.addWidget(bar)
        self.description=label("")
        root.addWidget(self.description)
        eh=row()
        eh.addWidget(label("EFFECTS","label"))
        eh.addStretch()
        self.info=label("")
        eh.addWidget(self.info)
        root.addLayout(eh)
        grid=QGridLayout()
        grid.setSpacing(8)
        self.cards={}
        for i,name in enumerate(EFFECTS):
            card=Card(i,lambda name=name:self.play(name))
            card.toggle.setChecked(name in self.data.get("enabled",EFFECTS))
            grid.addWidget(card,i//2,i%2)
            self.cards[name]=card
        root.addLayout(grid)
        self.feedback=label("")
        self.feedback.setWordWrap(True)
        self.feedback.setFixedHeight(36)
        root.addWidget(self.feedback)
        foot=row()
        self.keylabel=label("")
        foot.addWidget(self.keylabel,1)
        self.snap_button=button("Calibrate Snap",self.snap_calibration)
        self.snap_button.setFixedSize(145,39)
        self.snap_button.hide()
        foot.addWidget(self.snap_button)
        self.watch=button("Apply && watch",self.toggle_watch)
        self.watch.setFixedSize(146,39)
        self.watch.hide()
        foot.addWidget(self.watch)
        self.guide=button("Portal guide",lambda:self.engine.post("portal_guide"),
                          tip="Practice an anticlockwise exit followed by a clockwise return. Only the preview changes.")
        self.guide.setFixedSize(146,39)
        self.guide.hide()
        foot.addWidget(self.guide)
        self.apply=button("Apply && hide",self.commit,"primary")
        self.apply.setFixedSize(164,39)
        foot.addWidget(self.apply)
        root.addLayout(foot)

    def nativeEvent(self,kind,message):
        if getattr(self,"shortcuts",None):
            command=self.shortcuts.message(message)
            if command:
                QTimer.singleShot(0,lambda:self.hotkey(command))
                return True,0
        return False,0

    def bind(self):
        try:
            self.conflicts=self.shortcuts.bind(self.keys)
        except (KeyError,ValueError):
            self.keys=DEFAULTS.copy()
            self.conflicts=self.shortcuts.bind(self.keys)
        if self.conflicts:
            self.note("Keys in use: "+", ".join(self.conflicts)+". Change them in Settings.",True)

    def hotkey(self,name):
        if name=="Reset":
            self.reset_live()
        elif QApplication.activeModalWidget():
            return
        elif name=="Panel":
            self.conceal() if self.isVisible() and not self.isMinimized() else self.reveal()
        elif name=="Return":
            self.engine.post("return")
        elif name=="Calibrate":
            self.reveal()
            self.engine.post("calibrate")
        elif name in EFFECTS:
            self.engine.post("manual",name)

    def send_options(self):
        device=self.data.get("device")
        available=self.engine.available
        name=dict(available).get(device,available[0][1] if available else "")
        self.engine.post("settings",self.data.get("golden",False),self.data.get("glow",True),
                         self.data.get("snap_return",True),lab_profile(self.data).name,
                         self.data.get("personal"),input_mode(self.data,name),self.data.get("preset","Balanced"))

    def cache(self):
        if self.testing:
            return
        try:
            save(self.data)
        except OSError:
            self.note("Could not save preferences. Changes apply this session only.",True)

    def note(self,s,alert=False):
        self.last_msg=s
        self.until=time.monotonic()+(9 if alert else 5)
        self.feedback.setToolTip(s)
        if not self.isVisible() and not self.testing:
            self.tray.showMessage("PhantomCam",s)

    def options(self):
        dlg=Options(self,self.keys,self.engine.view.get("devices",[]),self.data)
        if dlg.exec():
            self.keys=dlg.keys
            self.data.setdefault("formats",{})[dlg.device.currentText()]=dlg.capture.currentText()
            self.data.update(preset=dlg.preset.currentText(),updates=dlg.updates.isChecked(),
                             device_name=dlg.device.currentText())
            self.data.pop("capture",None)
            if not self.data["updates"]:
                self.dismiss()
            self.data.update(keys=self.keys,golden=dlg.gold.isChecked(),glow=dlg.glow.isChecked(),
                             device=dlg.device.currentData(),snap_return=dlg.snap_return.isChecked(),
                             profile=dlg.profile.currentText())
            if not self.testing:
                self.bind()
            self.cache()
            self.send_options()
            active=self.engine.view.get("health",{}).get("source",{}).get("mode")
            if active and (active!=dlg.capture.currentText() or self.engine.view["health"]["source"].get("preset")!=dlg.preset.currentText()):
                self.note("Input saved. After your call, stop and restart the camera, then check room alignment.")
            if dlg.calibrate:
                self.snap_calibration()

    def snap_calibration(self):
        self.cal_notice=""
        if not self.engine.view.get("camera"):
            self.note("Start camera, then choose Practice → Calibrate Snap.")
            return
        if self.engine.view.get("publishing"):
            self.note("Stop meeting output before personal calibration.")
            return
        self.engine.post("snap_cal")

    def toggle_pause(self):
        self.engine.post("pause",not self.engine.view.get("paused"))

    def choose(self,mode):
        self.mode=mode
        for name,b in self.modes.items():
            b.setChecked(mode==name)
        self.description.setText({
            "Normal":"Live video only. Gesture tracking and effect shortcuts are off.",
            "Manual":"Apply & watch, then click an effect or use its shortcut. Tracking stays off.",
            "Gesture":"Apply & watch for live signs here, or run in the tray for 60 minutes."
        }[mode])

    def play(self,name):
        v=self.engine.view
        if not v.get("camera"):
            self.engine.post("demo",name)
        elif v["practice"]:
            self.engine.post("rehearse",name)
        elif not v["calibrated"]:
            self.note("Use Practice to preview this effect, or calibrate for live output.")
        elif v["countdown"] or v["review"]:
            self.note("Finish the room capture first.")
        elif v["mode"]=="Manual" and self.mode=="Manual" and self.cards[name].toggle.isChecked() and name in v["enabled"]:
            self.engine.post("manual",name)
        elif not self.cards[name].toggle.isChecked():
            self.note("Switch on "+name+" before applying Manual mode.")
        else:
            self.note("Choose Manual and Apply & watch to click effects. Use Practice for private previews.")

    def toggle_watch(self):
        v=self.engine.view
        if self.mode==v.get("mode")=="Gesture" and set(v["enabled"])=={n for n,c in self.cards.items() if c.toggle.isChecked()}:
            self.toggle_pause()
        else:
            self.commit(True)

    def commit(self,watch=False):
        v=self.engine.view
        if v.get("review"):
            self.engine.post("accept")
            return
        if v.get("countdown") or v.get("practice"):
            self.engine.post("cancel")
            return
        enabled=[n for n,c in self.cards.items() if c.toggle.isChecked()]
        if (not watch and self.mode==v.get("mode")=="Gesture" and
                set(enabled)==v["enabled"] and v["calibrated"]):
            # Hiding an unchanged session must not throw away a partial hold.
            self.conceal()
            return
        self.pending=enabled
        self.applying=True
        self.engine.post("apply",self.mode,enabled,watch)

    def reset_live(self):
        self.engine.post("reset")
        self.choose("Normal")

    def extend(self):
        if self.engine.view.get("mode")=="Gesture":
            self.engine.post("extend")

    def meeting_setup(self):
        if self.setup_dialog or self.stopping:
            return
        if self.engine.view.get("camera"):
            self.note("Stop the camera before changing meeting setup.")
            return
        self.setup_dialog=Setup(self)
        self.setup_dialog.exec()
        self.setup_dialog=None
        self.data["onboarded"]=True
        self.cache()
        self.engine.post("refresh_devices")

    def toggle_output(self):
        v=self.engine.view
        if v.get("publishing"):
            self.engine.post("stop_output")
        elif not v.get("camera") or not v.get("obs"):
            self.meeting_setup()
        elif QMessageBox.question(self,"Start meeting output?",
                "Apps using OBS Virtual Camera will see the composed video. In Meet choose OBS Virtual Camera. "
                "Private guides and controls stay on this panel. Start sending?",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
            self.engine.post("publish")

    def tutorial(self):
        dlg=Tutorial(self)
        if not dlg.exec():
            return
        view=self.engine.view
        if view.get("publishing"):
            return
        if not view.get("camera"):
            self.engine.post("demo",dlg.effect)
        else:
            if not view.get("practice"):
                self.engine.post("practice")
            if dlg.effect=="Portal" and view.get("guide_clockwise") is None:
                self.engine.post("portal_guide")
            self.note("Practice "+dlg.effect+" privately. Lower your hands first.")

    def can_notify(self):
        v=self.engine.view
        return (self.isVisible() and not self.isMinimized() and not self.stopping
                and not QApplication.activeModalWidget() and v.get("ready",False)
                and not v["camera"] and not v.get("publishing") and v["phase"]=="Live")

    def update_notice(self,tag,summary,manual):
        if not manual and not self.data.get("updates",True):
            return
        self.pending_offer=tag
        if tag:
            self.news.setText(f"{tag} available · Check signature status on GitHub.\n{summary}")
            if manual and not self.can_notify():
                self.note("Update available. Stop the camera to review it.")
        elif manual and self.isVisible() and not self.isMinimized():
            self.note(summary)

    def dismiss(self):
        self.updater.later=self.pending_offer
        self.pending_offer=""
        self.banner.hide()

    def about(self):
        msg=QMessageBox(self)
        msg.setWindowTitle("About PhantomCam")
        msg.setText(f"PhantomCam {BUILD}   /   Windows 11 x64\nUnsigned beta · GPLv3\n"
                    "The models run locally. MediaPipe may send usage metrics to Google. "
                    "Startup checks contact GitHub. Disable them in Settings.")
        licenses=msg.addButton("Licenses",QMessageBox.ButtonRole.ActionRole)
        source=msg.addButton("Source on GitHub",QMessageBox.ButtonRole.ActionRole)
        msg.addButton(QMessageBox.StandardButton.Close)
        msg.exec()
        if msg.clickedButton()==licenses:
            folder=BASE/"licenses"
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder if folder.exists() else BASE/"LICENSE")))
        elif msg.clickedButton()==source:
            QDesktopServices.openUrl(QUrl(RELEASES.removesuffix("/releases")))

    def export_report(self):
        h=self.engine.view.get("health",{})
        data={k:v for k,v in h.items() if isinstance(v,(int,float)) or k=="effects"}
        data.update(build=BUILD,camera_fps=self.engine.view.get("camera_fps",0))
        text=json.dumps(data,indent=2)
        msg=QMessageBox(QMessageBox.Icon.Information,"Timing report","Review the counts and timings under Show Details. Save locally?",
                        QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Cancel,self)
        msg.setDetailedText(text)
        if msg.exec()==QMessageBox.StandardButton.Save:
            path,_=QFileDialog.getSaveFileName(self,"Save counts","PhantomCam-report.json","JSON (*.json)")
            if path:
                try:
                    from pathlib import Path
                    Path(path).write_text(text,encoding="utf-8")
                except OSError:
                    self.note("Cannot write this file. Choose another folder.")

    def import_legacy(self):
        if self.engine.view.get("camera"):
            self.note("Stop the camera before importing settings.")
            return
        old=preferences(PROFILE.parent/"Web_Effects_Lab") or preferences(PROFILE.parent/"Web_Effects")
        if not old:
            self.note("No compatible Web Effects settings found.")
            return
        if QMessageBox.question(self,"Import settings?","Copy shortcuts, effects and numeric Snap settings into PhantomCam? Your original settings will stay intact.",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
            return
        self.data.update({k:old[k] for k in ("keys","profile","personal","enabled","golden","glow","snap_return") if k in old})
        self.keys=self.data.get("keys",DEFAULTS.copy())
        if not self.testing:
            self.bind()
        for name,card in self.cards.items():
            card.toggle.setChecked(name in self.data.get("enabled",EFFECTS))
        self.send_options()
        self.cache()
        self.note("Settings copied. Check your physical camera in Settings.")

    def toggle_camera(self):
        v=self.engine.view
        if v.get("camera"):
            self.engine.post("stop")
            self.choose("Normal")
            return
        devices=v.get("devices",[])
        if not devices:
            self.note("No webcam. Check Windows camera privacy, reconnect, then choose Refresh devices.",True)
            return
        name=self.data.get("device_name")
        matches=[d for d in devices if d[1]==name] if name else []
        if (name and not matches) or (not name and len(devices)>1):
            self.note("Choose your camera in Settings before starting preview.",True)
            self.options()
            return
        device=(matches or devices)[0]
        self.data.update(device=device[0],device_name=device[1])
        if not self.data.get("notice"):
            decision=QMessageBox.question(self,"Start the webcam?",
                "Preview starts privately. Only Start meeting output makes video available to OBS consumers. "
                "Practice overlays stay local. No microphone or video recording.\n\n"
                "Google MediaPipe may send performance and usage metrics to Google, but not the input images. "
                "See MediaPipe privacy in the menu.\n\nStart camera?",
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if decision!=QMessageBox.StandardButton.Yes:
                return
            self.data["notice"]=True
            self.cache()
        self.cache()
        self.send_options()
        self.engine.post("start",*device)

    def calibrate(self):
        v=self.engine.view
        if v.get("phase")=="Hidden":
            self.engine.post("return")
            return
        self.engine.post("cancel" if v.get("countdown") else "calibrate")

    def practice(self):
        v=self.engine.view
        if v.get("publishing") and not v.get("practice"):
            if QMessageBox.question(self,"Keep meeting output on?",
                    "Practice guides are private. Your current live video or hidden room will still go to OBS. "
                    "Choose No and stop output first for fully private practice.",
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:
                return
        self.engine.post("practice")

    def tray_clicked(self,reason):
        if reason==QSystemTrayIcon.ActivationReason.Trigger:
            self.reveal()

    def reveal(self):
        if not self.isVisible():
            v=self.engine.view
            self.choose(v.get("mode","Normal"))
            for name,card in self.cards.items():
                card.toggle.setChecked(name in self.data.get("enabled",EFFECTS))
        self.engine.post("panel",True)
        self.showNormal() if self.isMinimized() else self.show()
        self.raise_()
        self.activateWindow()

    def conceal(self):
        if self.testing or self.tray.isSystemTrayAvailable():
            self.hide()
            self.engine.post("panel",False)
        else:
            self.showMinimized()
            self.engine.post("panel",False)

    def menu(self):
        m=QMenu(self)
        m.addAction("How to use",lambda:QMessageBox.information(self,"Using PhantomCam",HELP))
        m.addAction("Illustrated gesture guide",self.tutorial)
        m.addAction("Meeting setup",self.meeting_setup)
        m.addAction("Windows camera privacy",lambda:QDesktopServices.openUrl(QUrl("ms-settings:privacy-webcam")))
        m.addAction("Refresh devices",lambda:self.engine.post("refresh_devices"))
        m.addAction("Import Web Effects settings",self.import_legacy)
        m.addAction("Check for updates",lambda:self.updater.check(True))
        m.addAction("About and licenses",self.about)
        m.addAction("Export timing report",self.export_report)
        m.addAction("MediaPipe privacy",lambda:QDesktopServices.openUrl(QUrl("https://developers.google.com/edge/mediapipe/solutions/privacy")))
        m.addAction("Camera and shortcuts",self.options)
        v=self.engine.view
        m.addAction("Reconnect OBS",lambda:self.engine.post("reconnect")).setEnabled(v.get("publishing",False))
        receiver=m.addAction("I verified this feed in Meet")
        receiver.setCheckable(True)
        receiver.setChecked(v.get("health",{}).get("remote",False))
        receiver.setEnabled(v.get("sending",False) and v.get("ready",False))
        receiver.triggered.connect(lambda checked:self.engine.post("receiver",checked))
        m.addAction("Reappear",lambda:self.engine.post("return")).setEnabled(v.get("phase")=="Hidden")
        m.addSeparator()
        m.addAction("Graphics   ·   "+v.get("renderer","Starting")).setEnabled(False)
        m.addAction("Quit PhantomCam",self.finish)
        m.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))

    def refresh(self):
        while not self.engine.events.empty():
            kind,msg=self.engine.events.get()
            if kind in ("applied","watching"):
                if self.applying:
                    self.data["enabled"]=self.pending
                    self.cache()
                self.applying=False
                if kind=="applied":
                    self.conceal()
                else:
                    self.until=0
            elif kind=="personal":
                self.data.update(profile="Personalized",personal=msg)
                self.cache()
            elif kind=="calibration":
                self.cal_notice=msg
                self.note(msg)
            elif kind=="Reminder":
                self.tray.showMessage("Five minutes remaining","Click to open PhantomCam and add 60 minutes.")
                self.note("Five minutes left. Press +60 min to extend.")
            elif kind=="Expired":
                self.choose("Normal")
                self.note("Gesture session ended. Use Return if you are still hidden.",True)
            else:
                if kind=="warning":
                    self.applying=False
                self.note(msg,kind=="warning")
        v=self.engine.view
        if not v:
            return
        now=time.monotonic()
        remaining=max(0,int(v['deadline']-now))
        timer=f"{remaining//60:02d}:{remaining%60:02d}"
        hidden=v['phase']=='Hidden'
        camera=v['camera']
        mode=v["mode"]
        self.stopOutputAction.setEnabled(v["publishing"])
        self.reconnectAction.setEnabled(v["publishing"])
        self.pauseAction.setEnabled(mode=="Gesture" and not v["practice"])
        self.pauseAction.setText("Resume signs" if v["paused"] else "Pause signs")
        status=("Sending · " if v["sending"] else "Reconnecting · " if v["publishing"] else "Private · ")+mode+(" · "+timer if mode=="Gesture" else "")+" · "+v['phase']+(" · Paused" if v["paused"] else "")
        if status!=self.last_status:
            self.last_status=status
            self.tray.setToolTip("PhantomCam · "+status)
            self.extendAction.setEnabled(mode=="Gesture")
            self.tray.setIcon(icon("Gesture","#80efcc",28) if mode=="Gesture" else self.windowIcon())
        if not self.isVisible() or self.isMinimized():
            return
        health=v["health"]
        output=("Meet checked" if health["remote"] else "OBS sending" if v["sending"] else
                "OBS connected" if v["output"] else f"OBS retry {v['retry']}s" if v["retry"] else
                "OBS registered" if v["obs"] else "Local preview")
        self.banner.setVisible(bool(self.pending_offer) and self.can_notify())
        self.state.setText((output if v["publishing"] else "Local only") if camera else "Camera off")
        self.publish.setText("Stop output" if v["publishing"] else "Start meeting output" if camera and v["obs"] else "Meeting setup")
        self.publish.setEnabled(v["publishing"] or not camera or bool(v["ready"] and not (v["review"] or v["countdown"] or v["practice"] or v["preparing"])))
        self.publish.setToolTip("Keep video private until you explicitly start sending.")
        self.state.setToolTip(v["output_error"] or "Confirm the receiving preview in Meet. Mark it checked from the menu.")
        self.metrics.setVisible(camera)
        source=health.get("source",{})
        size=source.get("size")
        badge=f"{size[1]}p" if size else "Camera"
        self.metrics.setText(f"{badge} {v['camera_fps']}    Hands {health['hand_fps']:g}    Animation {health['animation_fps']:g}    OBS {health['output_fps']:g} fps     ·     {v['profile']}    ·    {v['phase']}")
        detail=""
        if source.get("size"):
            w,h=source["size"]
            detail=f"Camera {w} × {h} ({source['format']}) → OBS 1280 × 720"
            if w<1280 or h<720:
                detail+=" · upscaled"
            if source['mode']!=source['requested']:
                detail+=f"\nRestart camera after your call for {source['requested']}."
            detail+="\n"
        if source.get("choice"):
            detail+=source["choice"]+"\n"
        self.metrics.setToolTip(detail+f"Frame age {health['age_ms']} ms   ·   Hand result {health['hand_ms']} ms   ·   Draw {health['render_ms']} ms   ·   Trigger p95 {health['p95_ms'] or '—'} ms")
        self.time.setText(timer+"   +60 min" if mode=="Gesture" else ("Room ready" if v["calibrated"] else ""))
        self.time.setEnabled(mode=="Gesture")
        tag="SAMPLE" if not camera else "PRACTICE" if v["practice"] else "ROOM CHECK" if v["review"] else "OBS" if v["output"] else "LOCAL"
        title=("Preview an effect below" if not camera else mode+" mode") if v["phase"]=="Live" else v["active"]+"  /  "+v["phase"]
        if v["countdown"]:
            title="Step out of view"
        if v["practice"]:
            title=v["hint"] or "Show your hands"
            if v["guide_clockwise"] is not None:
                tag="PRACTICE · RETURN" if v["guide_clockwise"] else "PRACTICE · EXIT"
            if v["coach"]:
                tag="SNAP TRAINING"
        elif v["paused"]:
            tag="PAUSED · "+v["phase"].upper()
        elif v["listening"]:
            tag="GESTURE · HIDDEN" if hidden else "GESTURE · LIVE"
            title=v["hint"] or "Lower hands briefly to arm"
        if v["preparing"]:
            title="Preparing "+v["preparing"]+"…"
        if camera and not v["ready"]:
            title=v["camera_status"] or "Waiting for a fresh camera frame…"
        self.stage.set_frame(v["image"],tag,title,f"{v['camera_fps']} fps" if camera and v["ready"] else "",str(v['countdown'] or ""))
        self.camera.setText("Stop camera" if camera else "Start preview")
        idle=v["ready"] and not v["preparing"] and v["phase"] in ("Live","Hidden")
        self.room.setEnabled(camera and idle and not v["practice"] and (hidden or not v["publishing"]))
        self.room.setText("Reappear" if hidden and camera else "Retake" if v["review"] else "Cancel" if v["countdown"] else "Calibrate")
        self.training.setEnabled(camera and (idle or v["practice"]) and not v["review"] and not v["countdown"])
        self.training.setText("Done" if v["practice"] else "Practice")
        self.snap_button.setVisible(v["practice"] and not v["publishing"])
        self.snap_button.setText("Stop training" if v["coach"] else "Calibrate Snap")
        self.keylabel.setVisible(not v["practice"])
        self.guide.setVisible(v["practice"] and not v["coach"])
        self.guide.setText("Stop guide" if v["guide_clockwise"] is not None else "Portal guide")
        self.info.setText("Click a name to preview" if not camera or v["practice"] else "Choose which effects to enable")
        watching_option=(camera and self.mode!="Normal" and not v["review"] and
                         not v["practice"] and not v["countdown"])
        self.watch.setVisible(watching_option)
        same=self.mode==mode=="Gesture" and set(v["enabled"])=={n for n,c in self.cards.items() if c.toggle.isChecked()}
        pause=same and not v["paused"]
        resume=same and v["paused"]
        self.watch.setText("Pause signs" if pause else "Resume signs" if resume else "Apply && watch")
        self.watch.setToolTip("Pause until explicitly resumed, even in the tray." if pause else
                              "Run live effects here. OBS receives them if connected.")
        self.watch.setEnabled(pause or (idle and v["calibrated"]))
        compact=watching_option or v["practice"]
        self.keylabel.setText(self.keys["Panel"]+"   /   Panel" if compact else self.keys["Panel"].replace("+"," + ")+"    /    Panel")
        self.apply.setEnabled((v["ready"] and not v["preparing"]) or v["practice"])
        self.apply.setText("Save empty room" if v["review"] else "Cancel capture" if v["countdown"] else "Finish practice" if v["practice"] else "Apply && hide")
        if v["preparing"]=="Room":
            msg="Checking the empty room. Keep the camera still."
        elif v["review"]:
            msg="Confirm the room is empty. Save it or press Retake to capture again."
        elif v["countdown"]:
            msg="Keep the laptop still. Only the final second is used for the empty room."
        elif v["coach"]:
            msg=v["coach"]+"\n"+(v["coach_msg"] or "Private training · existing output continues")
        elif v["practice"]:
            msg="Practice effects stay here. Camera output continues. Try a sign or click a name."
            if v["contact"]:
                msg="Green ring? Flick the middle finger into your palm. Only the preview changes."
            if v["guide_clockwise"] is not None:
                direction="right (clockwise)" if v["guide_clockwise"] else "left (anticlockwise)"
                msg="Lower hands until Ready. Start at the top and go "+direction+". Camera output continues."
                if v["rehearsal"]:
                    msg="Portal recognized. Lower your hands and wait for the next arrow. Camera output continues."
            if now<self.until and self.last_msg.startswith(tuple(EFFECTS)):
                msg=self.last_msg
            if self.cal_notice and now<self.until:
                msg=self.cal_notice
        elif v["phase"] in ("Exiting","Returning") and camera and mode=="Gesture":
            msg="Hands released. Wait for the animation to finish." if v["released"] else "Lower your hands now to get ready for the next sign."
        elif hidden and camera:
            if v["listening"]:
                sign={"Portal":"Draw clockwise","Particles":"Snap again"}.get(v["active"],"Repeat "+v["active"])
                if v["snap_return"] and v["active"]!="Particles":
                    sign+=" or snap"
                msg=f"Hidden. {sign} to return, or click Reappear. Reset shows live video."
            elif mode=="Gesture":
                msg="Hidden · signs paused. Click Resume signs or Reappear. Reset shows live video."
            else:
                msg="Hidden · signs off. Click Reappear or press "+self.keys["Return"]+". Reset shows live video."
            if now<self.until and self.last_msg.startswith((v["active"],"Tracking paused")):
                msg=self.last_msg
        elif now<self.until:
            msg=self.last_msg
        elif not camera:
            msg="Pick an effect to preview it. Start preview keeps your webcam private."
        elif not v['calibrated']:
            msg="Try Practice now. For live effects, calibrate the empty room and save it first."
        elif v["listening"]:
            msg="Snap when the ring turns green. Keep your wrist steady." if v["contact"] else "Live signs on. Lower hands to arm. Portal exits anticlockwise and returns clockwise."
        elif mode=="Gesture":
            msg="Signs paused. Click Resume signs to continue."
        elif not v['output']:
            msg="Local only. Choose Start meeting output to send, or open Meeting setup."
        else:
            msg="In Meet, select OBS Virtual Camera. Turn off Meet background effects."
        if v["profile"]=="Deliberate" and v["contact"] and not v["coach"] and not v["preparing"]:
            msg=v["hint"]+("  ·  Hidden" if hidden else "")
        if v["practice"] and not v["publishing"]:
            msg=msg.replace("Camera output continues.","Meeting output is off.").replace("existing output continues","output off")
        self.feedback.setText(msg)
        for name,card in self.cards.items():
            tip="Play "+name+" on sample" if not camera else "Preview "+name+" privately" if v["practice"] else self.keys[name]+" in Manual"
            card.title.setToolTip(tip)
            card.play.setToolTip(tip)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:
            self.conceal()
        else:
            super().keyPressEvent(event)

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type()==QEvent.Type.WindowStateChange:
            self.engine.post("minimized",self.isMinimized())
            if self.isVisible() and not self.isMinimized():
                self.engine.post("panel",True)

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and event.position().y()<50:
            self.windowHandle().startSystemMove()
        else:
            super().mousePressEvent(event)

    def closeEvent(self,event):
        if self.stopping:
            event.accept()
        else:
            event.ignore()
            self.conceal()

    def shutdown(self):
        self.stopping=True
        self.poll.stop()
        if self.setup_dialog and self.setup_dialog.fetch:
            self.setup_dialog.fetch.requestInterruption()
            self.setup_dialog.fetch.wait()
        self.tray.hide()
        self.shortcuts.clear()
        self.engine.quit.set()
        self.engine.wake.set()
        self.engine.join()

    def finish(self):
        QApplication.instance().quit()
