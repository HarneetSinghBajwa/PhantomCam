"""User-started comparison of capture quality. Does not construct an OBS producer."""
import json
from pathlib import Path
import sys
import threading

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
from .capture import MODES, compare, probe
from .desktop import preferences, singleton
from .engine import cameras
from .widgets import STYLE, button, label


class Cancelled(Exception):
    pass


class CompareWindow(QWidget):
    def __init__(self,index):
        super().__init__()
        self.setWindowTitle("PhantomCam · Private camera comparison")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setObjectName("shell")
        self.setStyleSheet(STYLE)
        self.index=index
        self.frame=None
        self.report=None
        self.stop=threading.Event()
        self.worker=None
        self.step=0
        self.mode=""
        self.title=label("Compare camera detail · local only","name")
        self.hint=label("Keep still under the same light. Look at fine text or hair. No OBS, audio or recording.")
        self.stage=QLabel("Four modes, then a repeat of the best HD and SD options. About 35 seconds.")
        self.stage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        space=self.screen().availableGeometry()
        width=min(1280,space.width()-72,(space.height()-206)*16//9)
        self.stage.setFixedSize(width,width*9//16)
        self.action=button("Start private comparison",self.advance,"primary")
        box=QVBoxLayout(self)
        for w in (self.title,self.hint,self.stage,self.action):
            box.addWidget(w)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.draw)

    def advance(self):
        if self.worker:
            self.close()
            return
        self.worker=threading.Thread(target=self.run,daemon=True)
        self.action.setText("Stop and close")
        self.worker.start()
        self.timer.start(50)

    def preview(self,mode,frame):
        if self.stop.is_set():
            raise Cancelled
        if mode!=self.mode:
            self.step+=1
            self.mode=mode
        self.frame=frame

    def run(self):
        try:
            if "--hd" in sys.argv:
                results={"modes":{m:probe(self.index,m,self.preview) for m in ("480p","720p MJPG")}}
                results["repeat"]={"720p MJPG":probe(self.index,"720p MJPG",self.preview)}
                self.report=results
                return
            results=compare(self.index,self.preview)
            results["repeat"]={}
            for prefix in ("720p","480p"):
                if self.stop.is_set():
                    return
                choices=[m for m in MODES if m.startswith(prefix) and m in results["fps"]]
                if choices:
                    mode=max(choices,key=results["fps"].get)
                    results["repeat"][mode]=probe(self.index,mode,self.preview)
            self.report=results
        except Cancelled:
            pass
        except Exception as exc:
            self.report={"error":type(exc).__name__}

    def draw(self):
        frame=self.frame
        if self.report is not None:
            self.close()
            return
        self.title.setText(f"Camera input   /   {self.mode or 'Opening…'}   ·   {self.step} of up to 6")
        if frame is None:
            return
        h,w=frame.shape[:2]
        image=QImage(frame.data,w,h,frame.strides[0],QImage.Format.Format_BGR888)
        self.stage.setPixmap(QPixmap.fromImage(image).scaled(
            self.stage.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))

    def closeEvent(self,event):
        self.stop.set()
        self.timer.stop()
        super().closeEvent(event)


def main():
    app=QApplication(sys.argv[:1])
    lock=singleton()
    if lock is False:
        raise SystemExit("Quit PhantomCam from the tray first.")
    devices=cameras()
    if not devices:
        raise SystemExit("No physical webcam available")
    index=preferences().get("device")
    window=CompareWindow(index if index in dict(devices) else devices[0][0])
    window.show()
    app.exec()
    if window.worker:
        window.worker.join(8)
    if window.report:
        data=json.dumps(window.report,indent=2)
        print(data)
        if len(sys.argv)>1:
            Path(sys.argv[1]).write_text(data,encoding="utf-8")


if __name__=="__main__":
    main()
