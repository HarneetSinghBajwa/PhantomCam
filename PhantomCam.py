"""PhantomCam launcher. The application never opens a camera on startup."""
import os
import sys

def main():
    # MediaPipe imports plotting helpers even though we only use vision tasks.
    os.environ["MPLBACKEND"]="Agg"
    if "--preflight" in sys.argv:
        from app.preflight import verify
        return verify()
    check="--self-test" in sys.argv
    if check:
        os.environ["QT_QPA_PLATFORM"]="offscreen"
    from PySide6.QtWidgets import QApplication,QMessageBox
    from app.desktop import singleton
    from app.ui import Panel
    app=QApplication(sys.argv[:1])
    app.setApplicationName("PhantomCam")
    app.setQuitOnLastWindowClosed(False)
    if check:
        from app.diagnostics import verify
        return verify(app)
    lock=singleton()
    if lock is False:
        QMessageBox.information(None,"PhantomCam","Already running. Open PhantomCam from the system tray.")
        return 0
    panel=Panel()
    panel.show()
    return app.exec()

if __name__=="__main__":
    sys.exit(main())
