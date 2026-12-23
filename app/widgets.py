"""Compact, keyboard-accessible controls with locally drawn icons."""
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QFrame, QVBoxLayout, QHBoxLayout,
    QDialog, QFormLayout, QTabWidget, QKeySequenceEdit, QCheckBox, QComboBox, QMenu, QToolButton
)
from PySide6.QtCore import Qt, QSize, QRectF, QPointF
from PySide6.QtGui import (
    QPainter, QPainterPath, QPixmap, QIcon, QImage, QFont, QColor, QLinearGradient,
    QKeySequence
)
from PySide6.QtSvg import QSvgRenderer
from .desktop import DEFAULTS, Hotkeys
from .control import EFFECTS
from .profiles import PROFILES, resolve, lab_profile
from .capture import AUTO, MODES, PRESETS, input_mode

STYLE="""
QWidget { color:#f2f2f7; font: 13px 'Segoe UI'; }
QWidget#shell, QDialog, QMenu { background:#14151b; border:1px solid #333640; }
QLabel#name {font: 700 19px 'Segoe UI';}
QLabel#label {font: 600 11px 'Segoe UI'; color:#9ea2b4;letter-spacing:1.4px;}
QLabel#hint {color:#adb2c5;font-size:12px;}
QLabel#studio {color:#ada3ff;font:600 12px 'Segoe UI';}
QPushButton,QToolButton,QComboBox,QKeySequenceEdit {background:#22232e; border:1px solid #343645; border-radius:8px; padding:7px 11px; font-weight:600;}
QPushButton:hover,QToolButton:hover {background:#313241; border-color:#646883;}
QPushButton:pressed,QToolButton:pressed {background:#414357;}
QPushButton:disabled {color:#76778a;background:#1b1c24;border-color:#292a37}
QPushButton#primary {background:#beb2ff;color:#19172d;border:0; font:700 13px 'Segoe UI';}
QPushButton#primary:hover {background:#d2caff;}
QPushButton#primary:pressed {background:#a792ed;}
QPushButton#primary:disabled {background:#343444;color:#8989a5;}
QPushButton#danger { background:#38272d;border-color:#5d3543;color:#ffa8bd; }
QPushButton#plain,QToolButton {background:transparent;border:0; padding:5px;}
QPushButton#plain:hover,QToolButton:hover {background:#282a37;}
QFrame#bar {background:#0c0d12;border:1px solid #2c2d39;border-radius:11px;}
QPushButton#seg {background:transparent;border:none;color:#aeb0c1;padding:4px;}
QPushButton#seg:checked {background:#343044;color:#e1dcff;}
QPushButton#seg:hover {color:white;}
QMenu { padding:6px;}
QMenu::item { padding:8px 19px; border-radius:5px;}
QMenu::item:selected {background:#3b345b;}
QMenu::separator {height:1px;background:#343542;margin:4px;}
QFrame#card {border:1px solid #323440;background:#1e202a;border-radius:11px;}
QFrame#card:hover {border-color:#737491;background:#272937;}
QLabel {background:transparent;border:none;}
QDialog QLabel {color:#d4d5df;}
QKeySequenceEdit {padding:1px 5px;}
QPushButton:focus,QToolButton:focus {border:1px solid #b2a4ff;}
"""
ACCENTS=["#c1a8ff","#8adfff","#9daaff","#ffca84"]
DESCS=["Two-hand seal","Cross open wrists","Trace a circle","Snap your fingers"]
SVGS={
'logo':'<path fill="#c6b7ff" stroke="none" d="M2 4.5 22 1l-7 7-8 1zm6 7 12-2-7 7H9zm2 6.3 5-.8-3.9 5.7z"/>',
'Crow':'<path d="m3 4 5 3 4 6 3-3 5-1 2 1-3 1-3 5-5 2-5 3 1-4-5 1 4-5z"/><path d="m10 9 1-6 4 5"/>',
'Dove':'<path d="M4 4q6 2 9 9 3-7 8-3l-2 1q-2 10-11 7l-6 2 4-5q-3-1-4-4l4 1Q3 9 4 4Z"/><path d="m14 6 3-3m0 3h2"/>',
'Portal':'<ellipse cx="12" cy="12" rx="6" ry="10" transform="rotate(34 12 12)"/><ellipse cx="12" cy="12" rx="3" ry="6" transform="rotate(34 12 12)"/><path d="M3 6V2M1 4h4m15 13v4m-2-2h4"/>',
'Particles':'<path d="m10 4 2.5 6L19 12l-6.5 2.5L10 21l-2.4-6.5L1 12l6.6-2zM18 2v5m-2.5-2.5h5M20 17v4m-2-2h4"/>',
'close':'<path d="m6 6 12 12M6 18 18 6"/>',
'gear':'<path d="M4 6h6m4 0h6M4 12h12m4 0h0M4 18h2m4 0h10"/><circle cx="12" cy="6" r="2"/><circle cx="18" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>',
'more':'<path d="M4 6h16M4 12h16M4 18h16"/>',
'Normal':'<rect x="2" y="6" width="13" height="12" rx="3"/><path d="m15 10 6-3v10l-6-3"/>',
'Gesture':'<path d="M6 13V6a1.5 1.5 0 013 0v5-8a1.5 1.5 0 013 0v8-7a1.5 1.5 0 013 0v7-5a1.5 1.5 0 013 0v9q0 7-6 7-4 0-6-3l-4-6q0-3 4 0Z"/>',
'Manual':'<rect x="2" y="5" width="20" height="14" rx="3"/><path d="M6 9h1m3 0h1m3 0h1m3 0h.1M6 12h1m3 0h1m3 0h1m3 0h.1M8 15h8"/>',
}
def icon(name,color="#d3d4e3",size=20):
    code=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{SVGS[name]}</svg>'
    img=QPixmap(size*2,size*2)
    img.fill(Qt.GlobalColor.transparent)
    p=QPainter(img)
    QSvgRenderer(code.encode()).render(p)
    p.end()
    img.setDevicePixelRatio(2)
    return QIcon(img)

def label(text,style="hint"):
    l=QLabel(text)
    l.setObjectName(style)
    l.setTextFormat(Qt.TextFormat.PlainText)
    return l

def button(text,cb,style="",tip=""):
    b=QPushButton(text)
    b.setObjectName(style)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(lambda checked=False:cb())
    b.setToolTip(tip)
    return b

def tool(name,tip,cb):
    b=button("",cb,"plain",tip)
    b.setAccessibleName(tip)
    b.setIcon(icon(name))
    b.setIconSize(QSize(19,19))
    b.setFixedSize(31,31)
    return b

def row(gap=8):
    r=QHBoxLayout()
    r.setSpacing(gap)
    r.setContentsMargins(0,0,0,0)
    return r

class Switch(QPushButton):
    def __init__(self,name):
        super().__init__()
        self.setFixedSize(34,24)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Enable "+name)
        self.setToolTip("Enable "+name+" for the selected mode")

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor('#eeeaff') if self.hasFocus() else Qt.PenStyle.NoPen)
        on=self.isChecked()
        p.setBrush(QColor('#b9a9fc' if on else '#4c5060'))
        p.drawRoundedRect(QRectF(1,3,32,18),9,9)
        p.setBrush(QColor('#201a33' if on else '#d2d5e2'))
        p.drawEllipse(QPointF(24 if on else 10,12),6,6)
        p.end()

class Card(QFrame):
    def __init__(self,i,callback):
        super().__init__()
        self.setObjectName("card")
        self.setFixedHeight(65)
        line=row(6)
        self.setLayout(line)
        line.setContentsMargins(7,4,13,4)
        self.play=button("",callback,"plain")
        self.play.setFixedSize(42,45)
        self.play.setIcon(icon(EFFECTS[i],ACCENTS[i],32))
        self.play.setIconSize(QSize(29,29))
        self.play.setAccessibleName("Play "+EFFECTS[i])
        line.addWidget(self.play)
        col=QVBoxLayout()
        col.setSpacing(0)
        col.setContentsMargins(0,2,0,4)
        self.title=button(EFFECTS[i],callback,"plain")
        self.title.setStyleSheet("text-align:left;font:600 14px 'Segoe UI';padding:0px;")
        self.desc=label(DESCS[i])
        self.desc.setStyleSheet("color:#adb0c3;font:12px 'Segoe UI';")
        col.addWidget(self.title)
        col.addWidget(self.desc)
        line.addLayout(col,1)
        self.toggle=Switch(EFFECTS[i])
        line.addWidget(self.toggle)

class Stage(QWidget):
    def __init__(self):
        super().__init__()
        self.image=None
        self.tag="LOADING"
        self.label=""
        self.badge=""
        self.big=""
        self.setMinimumHeight(112)

    def set_frame(self,arr,tag,label,badge,big):
        self.image=arr
        self.tag,self.label,self.badge,self.big=tag,label,badge,big
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing|QPainter.RenderHint.SmoothPixmapTransform)
        w,h=self.width(),self.height()
        clip=QPainterPath()
        clip.addRoundedRect(QRectF(0,0,w,h),13,13)
        p.setClipPath(clip)
        p.fillRect(self.rect(),QColor('#0e0f14'))
        arr=self.image
        if arr is not None:
            img=QImage(arr.data,arr.shape[1],arr.shape[0],arr.strides[0],QImage.Format.Format_BGR888)
            # Fill the stage for the artwork. Always show the full live camera frame.
            ratio=(max if self.tag=='SAMPLE' else min)(w/img.width(),h/img.height())
            dw,dh=img.width()*ratio,img.height()*ratio
            p.drawImage(QRectF((w-dw)/2,(h-dh)/2,dw,dh),img)
        g=QLinearGradient(0,0,0,h)
        g.setColorAt(0,QColor(8,7,20,80))
        g.setColorAt(.37,QColor(0,0,0,0))
        g.setColorAt(.7,QColor(0,0,0,0))
        g.setColorAt(1,QColor(6,6,14,181))
        p.fillRect(self.rect(),g)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(17,17,27,195))
        font=QFont("Segoe UI")
        font.setPixelSize(10)
        font.setBold(True)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,1.2)
        p.setFont(font)
        wide=p.fontMetrics().horizontalAdvance(self.tag)+34
        p.drawRoundedRect(QRectF(12,12,wide,23),11,11)
        p.setBrush(QColor("#beaaff" if self.tag=="SAMPLE" else "#70e4bf"))
        p.drawEllipse(QPointF(25,23.5),3,3)
        p.setPen(QColor('white'))
        p.drawText(34,27,self.tag)
        font.setPixelSize(13)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,0)
        p.setFont(font)
        p.drawText(15,h-14,p.fontMetrics().elidedText(self.label,Qt.TextElideMode.ElideRight,
                   w-46-p.fontMetrics().horizontalAdvance(self.badge)))
        p.drawText(w-15-p.fontMetrics().horizontalAdvance(self.badge),h-14,self.badge)
        if self.big:
            font.setPixelSize(54)
            p.setFont(font)
            p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,self.big)
        p.end()

class Options(QDialog):
    def __init__(self,parent,keys,devices,data):
        super().__init__(parent)
        self.setWindowTitle("PhantomCam   /   Settings")
        self.setMinimumWidth(445)
        wrapper=QVBoxLayout(self)
        tabs=QTabWidget()
        tabs.setStyleSheet("QTabWidget::pane{border:0} QTabBar::tab{background:#22232e;padding:10px 16px} QTabBar::tab:selected{background:#393457}")
        wrapper.addWidget(tabs)
        general=QWidget()
        shortcuts=QWidget()
        tabs.addTab(general,"Camera && signs")
        tabs.addTab(shortcuts,"Shortcuts")
        f=QFormLayout(general)
        f.setSpacing(6)
        self.device=QComboBox()
        for index,name in devices:
            self.device.addItem(name,index)
        self.device.setCurrentIndex(max(0,self.device.findData(data.get("device",0))))
        f.addRow("Camera",self.device)
        self.preset=QComboBox()
        self.preset.addItems(PRESETS)
        self.preset.setCurrentText(data.get("preset","Balanced"))
        f.addRow("Video quality",self.preset)
        self.capture=QComboBox()
        self.capture.addItems([AUTO,*MODES])
        self.capture.setCurrentText(input_mode(data,self.device.currentText()))
        self.device.currentIndexChanged.connect(lambda:self.capture.setCurrentText(input_mode(data,self.device.currentText())))
        self.capture.setToolTip("Auto measures delivered frames. A specific format locks input until changed.")
        self.reason=label("")
        self.reason.setWordWrap(True)
        def explain():
            auto=self.capture.currentText()==AUTO
            self.preset.setEnabled(auto)
            self.reason.setText({"Balanced":"Prefer stable 720p at 15 fps or better. Compare faster modes if needed.",
                "Quality":"Prefer native HD for finer detail. Slow input may delay signs.",
                "Performance":"Favor fresh frames for tracking. Lower resolution is upscaled to 720p."}[self.preset.currentText()]
                if auto else "Manual format locked. Choose Auto to restore adaptive input.")
        self.preset.currentIndexChanged.connect(explain)
        self.capture.currentIndexChanged.connect(explain)
        explain()
        f.addRow("Input · 720p output",self.capture)
        f.addRow(self.reason)
        self.profile=QComboBox()
        self.profile.addItems(list(PROFILES)+["Personalized"])
        self.profile.model().item(self.profile.findText("Personalized")).setEnabled(
            resolve("Personalized",data.get("personal")).name=="Personalized")
        self.profile.setCurrentText(lab_profile(data).name)
        self.profile.setToolTip("Deliberate requires a 500 ms right-hand hold, then a flick. Other profiles use their own timing.")
        self.calibrate=False
        self.cal_button=button("Calibrate Snap",self.start_calibration)
        f.addRow(self.profile,self.cal_button)
        self.gold=QCheckBox("Golden portal instead of violet")
        self.gold.setChecked(bool(data.get("golden",False)))
        self.glow=QCheckBox("Red eyes before crow exit")
        self.glow.setChecked(bool(data.get("glow",True)))
        f.addRow(self.gold)
        f.addRow(self.glow)
        self.snap_return=QCheckBox("Snap to return from any effect in Gesture mode")
        self.snap_return.setChecked(bool(data.get("snap_return",True)))
        self.snap_return.setToolTip("Works even when Particles exits are off. The matching return sign always works.")
        f.addRow(self.snap_return)
        self.updates=QCheckBox("Check GitHub for updates at startup")
        self.updates.setChecked(bool(data.get("updates",True)))
        f.addRow(self.updates)
        f=QFormLayout(shortcuts)
        f.addRow(label("SHORTCUTS    /    CTRL + ALT + OPTIONAL SHIFT","label"))
        self.fields={}
        for k,v in keys.items():
            field=QKeySequenceEdit(QKeySequence(v))
            field.setFixedHeight(27)
            field.setMaximumSequenceLength(1)
            self.fields[k]=field
            f.addRow(k,field)
        self.msg=label("Camera changes apply on the next start.")
        self.msg.setWordWrap(True)
        f.addRow(button("Restore keys",self.restore))
        wrapper.addWidget(self.msg)
        wrapper.addWidget(button("Save settings",self.validate,"primary"))

    def start_calibration(self):
        self.calibrate=True
        self.validate()

    def restore(self):
        for k,field in self.fields.items():
            field.setKeySequence(QKeySequence(DEFAULTS[k]))

    def validate(self):
        self.keys={k:w.keySequence().toString() for k,w in self.fields.items()}
        try:
            combos={Hotkeys.parse(text) for text in self.keys.values()}
            if len(combos)!=len(self.keys):
                raise ValueError("Use different keys for each action.")
            self.accept()
        except ValueError as exc:
            self.msg.setText(str(exc))
