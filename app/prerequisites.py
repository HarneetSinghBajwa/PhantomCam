"""Opt-in, pinned OBS download. No installer runs until both checks succeed."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes as wt
import hashlib
import os
from pathlib import Path
import ssl
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request

from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QProgressBar, QMessageBox
from .engine import obs_installed
from .widgets import button, label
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


def studio_present():
    """Protect existing OBS installations even if camera registration is broken."""
    import winreg
    base = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\OBS Studio"
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, base, 0, winreg.KEY_READ | view):
                    return True
            except FileNotFoundError:
                continue
            except OSError:
                return True
    return any((Path(os.environ[k]) / "obs-studio/bin/64bit/obs64.exe").is_file()
               for k in ("ProgramFiles", "ProgramFiles(x86)") if k in os.environ)


@contextmanager
def locked_file(path):
    """Allow other readers, block writes and replacement during verification and launch."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
    create.restype = wt.HANDLE
    handle = create(str(path), 0x80000000, 1, None, 3, 0, None)
    if handle == wt.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield
    finally:
        kernel.CloseHandle(wt.HANDLE(handle))


def request_install(path):
    # The pinned x64 OBS package uses NSIS. /S selects its default install
    # options. Windows still presents its normal administrator prompt.
    os.startfile(str(path), "runas", "/S", cwd=str(Path(os.environ["SystemRoot"]) / "System32"))


class Launch(QThread):
    """Only the separately confirmed OBS installation can run elevated."""
    started_setup = Signal()

    def __init__(self, parent, path):
        super().__init__(parent)
        self.path = path
        self.message = "Cancelled. You can continue locally."

    def run(self):
        try:
            path = self.path.resolve(strict=True)
            if path.name != NAME or path.parent != (PROFILE / "Setup").resolve():
                raise ValueError
            with locked_file(path):
                validate(path)
                if self.isInterruptionRequested():
                    return
                if obs_installed():
                    self.message = "OBS Virtual Camera is already registered."
                    return
                if studio_present():
                    self.message = "OBS Studio is already installed. Repair its virtual camera and check again."
                    return
                request_install(path)
        except OSError as error:
            self.message = ("Windows approval declined. You can continue locally."
                            if getattr(error, "winerror", None) == 1223 else
                            "Windows could not start OBS setup. You can retry or continue locally.")
            return
        except Exception:
            self.message = "Could not verify OBS setup. You can retry or continue locally."
            return

        self.started_setup.emit()
        # Registration is the useful result. An installer starting or exiting
        # alone is not sufficient. Do not start capture or publishing here.
        deadline = time.monotonic() + 300
        while not self.isInterruptionRequested() and time.monotonic() < deadline:
            if obs_installed():
                self.message = "OBS Virtual Camera registered. Your camera is still off."
                return
            self.msleep(500)
        self.message = "OBS setup may still be running. Choose Check again when it finishes."


class Setup(QDialog):
    def __init__(self,panel):
        super().__init__(panel)
        self.panel=panel
        self.setWindowTitle("PhantomCam   /   Meeting setup")
        self.setFixedWidth(474)
        self.fetch=None
        self.cancelled=False
        self.installing=False
        self.existing=False
        layout=QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,24)
        layout.setSpacing(14)
        layout.addWidget(label("MEETING OUTPUT    /    WINDOWS 11","label"))
        layout.addWidget(label("Set up for meetings","name"))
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
        self.install=button("Download and set up OBS Studio",self.download,"primary")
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
        self.existing=studio_present()
        self.panel.engine.post("refresh_devices")

    def refresh(self):
        v=self.panel.engine.view
        ready=bool(v.get("obs"))
        self.install.setVisible(not ready and not self.existing and not self.fetch)
        self.retry.setVisible(not ready and not self.fetch)
        if self.fetch:
            self.continue_button.setText("Stop checking" if self.installing else "Cancel")
            return
        self.continue_button.setText("Continue privately" if ready else "Continue locally")
        if ready:
            status="OBS Virtual Camera registered"
            details=("Start a preview and save the empty room. Choose Start meeting output, then select "
                     "OBS Virtual Camera in Meet. Leave OBS Studio’s own virtual camera stopped.")
        elif self.existing:
            status="OBS Studio found · camera unavailable"
            details=("We’ll leave your current OBS installation in place. Repair its virtual camera using "
                     "the OBS Studio installer, then choose Check again. You can still practice here.")
        else:
            status="Add OBS Virtual Camera"
            details=(f"PhantomCam can download OBS Studio {OBS_VERSION} (194 MB) and check its publisher. "
                     "Approve installation to set it up automatically for all users. Windows requires "
                     "administrator permission. You can also practice offline and add OBS later.")
        self.status.setText(status)
        self.details.setText(details+"\n\nYour camera stays off. No OBS scene configuration is needed.")

    def download(self):
        if (self.fetch or self.panel.engine.view.get("camera") or self.panel.engine.view.get("obs")
                or self.existing):
            return
        self.cancelled=False
        self.fetch=Fetch(self)
        self.progress.setRange(0,100)
        self.progress.setValue(0)
        self.progress.show()
        self.status.setText("Downloading OBS Studio…")
        self.message.setText("Checking the file and publisher before installation.")
        self.retry.setEnabled(False)
        self.fetch.progress.connect(self.progress.setValue)
        self.fetch.finished.connect(self.finished_download)
        self.fetch.start()
        self.refresh()

    def can_offer_install(self):
        # A thread's interruption flag may clear before its queued finished signal.
        view=self.panel.engine.view
        return not (self.cancelled or self.panel.stopping or view.get("obs") or view.get("camera"))

    def finished_download(self):
        worker,self.fetch=self.fetch,None
        self.progress.hide()
        self.retry.setEnabled(True)
        self.refresh()
        self.message.setText(worker.error or "Download cancelled. Practice is available.")
        if worker.path and not worker.isInterruptionRequested() and self.can_offer_install():
            self.message.setText("OBS installer verified. You can continue locally.")
            answer=QMessageBox.question(self,"Install OBS Studio?",
                    f"Windows verified the publisher. Install OBS Studio {OBS_VERSION} with default settings "
                    "for all users? Approve Windows’ prompt to install and check for the virtual camera "
                    "automatically. Your webcam will stay off.",
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)
            # The confirmation dialog runs another event loop. The app may be closing.
            if answer==QMessageBox.StandardButton.Yes and self.can_offer_install():
                self.fetch=Launch(self,worker.path)
                self.message.setText("Checking the publisher again before requesting Windows approval…")
                self.retry.setEnabled(False)
                self.status.setText("Waiting for Windows approval…")
                self.fetch.started_setup.connect(self.watch_installation)
                self.fetch.finished.connect(self.finished_launch)
                self.fetch.start()
                self.refresh()
        worker.deleteLater()

    def watch_installation(self):
        self.installing=True
        self.status.setText("Installing OBS Studio…")
        self.details.setText("Checking for OBS Virtual Camera automatically. This may take a few minutes.")
        self.progress.setRange(0,0)
        self.progress.show()
        self.message.setText("Stop checking leaves OBS setup running. Your camera stays off.")
        self.refresh()

    def finished_launch(self):
        worker,self.fetch=self.fetch,None
        self.installing=False
        self.progress.hide()
        self.recheck()
        self.message.setText(worker.message)
        self.retry.setEnabled(True)
        self.refresh()
        worker.deleteLater()

    def reject(self):
        if self.fetch:
            self.cancelled=True
            self.fetch.requestInterruption()
            self.message.setText("Stopping checks…" if self.installing else "Cancelling…")
            return
        super().reject()

    def closeEvent(self,event):
        if self.fetch:
            self.reject()
            event.ignore()
        else:
            super().closeEvent(event)
