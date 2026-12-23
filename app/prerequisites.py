"""Opt-in, pinned OBS download. No installer runs until both checks succeed."""
import hashlib
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import urllib.parse
import urllib.request

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QProgressBar, QMessageBox
from .widgets import button, label, row
from .paths import PROFILE

OBS_VERSION = "33.0.3"
NAME = f"OBS-Studio-{OBS_VERSION}-Windows-x64-Installer.exe"
URL = f"https://github.com/obsproject/obs-studio/releases/download/{OBS_VERSION}/{NAME}"
SHA256 = "700be33c01468c2a1e43820bbcc49ba914f570f0f82250022bb680fba43b2a67"
SIZE = 193809816
SIGNER = "178EB178111547B52B3821A278653EEDC3E5B1F7"


def allowed(url):
    parts=urllib.parse.urlsplit(url)
    return parts.scheme=="https" and parts.netloc in {
        "github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"}


class Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):
            raise ValueError("Unexpected OBS download host.")
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def validate(path):
    with path.open("rb") as stream:
        if path.stat().st_size != SIZE or hashlib.file_digest(stream,"sha256").hexdigest()!=SHA256:
            raise ValueError("Incomplete or unrecognized installer.")
    # Fixed command and executable. Never substitute file paths into a script.
    shell=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    # A PowerShell 7 parent may export its own incompatible module tree.
    # Restrict the 5.1 process to the built-in Windows modules.
    env={k:v for k,v in os.environ.items() if k.upper()!="PSMODULEPATH"}
    env["PSModulePath"]=str(shell.parent/"Modules")
    env["PHANTOMCAM_VENDOR_FILE"]=str(path.resolve())
    result=subprocess.run([str(shell),"-NoProfile","-NonInteractive","-Command",
        "$ErrorActionPreference='Stop'; $s=Get-AuthenticodeSignature -LiteralPath $env:PHANTOMCAM_VENDOR_FILE; "
        "if($s.Status -ne 'Valid'){exit 1}; $s.SignerCertificate.Thumbprint"],
        env=env,
        timeout=40,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode or result.stdout.decode("ascii","replace").strip()!=SIGNER:
        raise ValueError("Windows could not verify the OBS publisher.")


class Fetch(QThread):
    progress=Signal(int)
    def run(self):
        self.path=None
        self.error=""
        try:
            folder=PROFILE/"Setup"
            folder.mkdir(parents=True,exist_ok=True)
            net=urllib.request.build_opener(Redirects(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
            with tempfile.TemporaryDirectory(dir=folder) as work:
                path=Path(work)/NAME
                total=0
                with net.open(URL,timeout=15) as source,path.open("xb") as f:
                    if source.status!=200 or not allowed(source.geturl()):
                        raise ValueError
                    while chunk:=source.read(256*1024):
                        if self.isInterruptionRequested():
                            return
                        total+=len(chunk)
                        if total>SIZE:
                            raise ValueError
                        f.write(chunk)
                        self.progress.emit(int(98*total/SIZE))
                self.progress.emit(99)
                validate(path)
                if not self.isInterruptionRequested():
                    self.path=path.replace(folder/NAME)
        except Exception:
            self.error="Download or publisher check failed. Retry later or install OBS from obsproject.com."


class Launch(QThread):
    """Repeat both file checks after the user confirms. Keep the UI responsive."""
    def __init__(self,parent,path):
        super().__init__(parent)
        self.path=path
        self.message="Cancelled. You can continue locally."

    def run(self):
        try:
            validate(self.path)
            if not self.isInterruptionRequested():
                os.startfile(str(self.path),"runas")
                self.message="When OBS setup is complete, choose Check again."
        except Exception:
            self.message="Could not verify or launch OBS setup. Continue locally or retry."


class Setup(QDialog):
    def __init__(self,panel):
        super().__init__(panel)
        self.panel=panel
        self.setWindowTitle("PhantomCam   /   Meeting setup")
        self.setFixedWidth(474)
        self.fetch=None
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,24)
        layout.setSpacing(14)
        layout.addWidget(label("MEETING OUTPUT    /    WINDOWS 11","label"))
        layout.addWidget(label("Set up your camera","name"))
        self.status=label("Checking OBS Virtual Camera…","studio")
        layout.addWidget(self.status)
        self.details=label("")
        self.details.setWordWrap(True)
        layout.addWidget(self.details)
        self.progress=QProgressBar()
        self.progress.hide()
        layout.addWidget(self.progress)
        self.message=label("")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.install=button("Download OBS Studio",self.download,"primary")
        self.retry=button("Check again",self.recheck)
        self.continue_button=button("Continue locally",self.reject)
        self.message.setText("Startup update checks contact GitHub. You can turn them off in Settings.")
        for b in (self.install,self.retry,self.continue_button):
            layout.addWidget(b)
        self.panel.poll.timeout.connect(self.refresh)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.recheck()
        self.refresh()

    def recheck(self):
        self.panel.engine.post("refresh_devices")

    def refresh(self):
        v=self.panel.engine.view
        ready=bool(v.get("obs"))
        self.status.setText("OBS Virtual Camera registered" if ready else "Meeting output unavailable")
        self.install.setVisible(not ready and not self.fetch)
        self.continue_button.setText("Cancel" if self.fetch else "Continue privately" if ready else "Continue locally")
        if self.fetch:
            return
        self.details.setText(
            ("Keep OBS Studio’s own virtual camera stopped. Start your private preview, check the room and select Start meeting output. In Meet choose OBS Virtual Camera."
             if ready else
             f"Try all four effects locally or install the full OBS Studio {OBS_VERSION} app for meetings. The official download is 194 MB. Windows may request administrator permission. If OBS is installed already, repair its virtual camera and choose Check again.")+
            "\n\nThe camera stays off until you start it. No OBS scene configuration is required.")

    def download(self):
        if self.panel.engine.view.get("camera") or self.fetch:
            return
        self.fetch=Fetch(self)
        self.progress.setValue(0)
        self.progress.show()
        self.message.setText("Downloading from the OBS Project and checking its signature…")
        self.retry.setEnabled(False)
        self.fetch.progress.connect(self.progress.setValue)
        self.fetch.finished.connect(self.finished_download)
        self.fetch.start()
        self.refresh()

    def finished_download(self):
        worker,self.fetch=self.fetch,None
        self.progress.hide()
        self.retry.setEnabled(True)
        self.refresh()
        self.message.setText(worker.error or "Download cancelled. Practice is available.")
        if worker.path and not worker.isInterruptionRequested():
            self.message.setText("Installer verified. After OBS setup, select Check again.")
            if QMessageBox.question(self,"Install OBS Studio?",
                    "The file matches the pinned OBS Project release and Windows verified its publisher. Start OBS Studio setup now?",
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
                self.fetch=Launch(self,worker.path)
                self.message.setText("Checking the publisher again before requesting Windows approval…")
                self.retry.setEnabled(False)
                self.fetch.finished.connect(self.finished_launch)
                self.fetch.start()
                self.refresh()
        worker.deleteLater()

    def finished_launch(self):
        worker,self.fetch=self.fetch,None
        self.message.setText(worker.message)
        self.retry.setEnabled(True)
        self.refresh()
        worker.deleteLater()

    def reject(self):
        if self.fetch:
            self.fetch.requestInterruption()
            self.message.setText("Cancelling…")
            return
        super().reject()

    def closeEvent(self,event):
        if self.fetch:
            self.reject()
            event.ignore()
        else:
            super().closeEvent(event)
