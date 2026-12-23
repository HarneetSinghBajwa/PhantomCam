"""Scalable hand diagrams. This widget never enters the video compositor."""
from PySide6.QtCore import Qt, QByteArray
from PySide6.QtSvgWidgets import QSvgWidget
from PySide6.QtWidgets import QDialog, QVBoxLayout
from .widgets import row, label, button, icon, ACCENTS
from .control import EFFECTS

GUIDES = {
    "Crow": (
        "Two index fingers", "Bring them together",
        "Raise both hands at chest height. Point both index fingers straight up and curl the other fingers.",
        "Move your hands together. Hold the two index fingers side by side for half a second. Keep both wrists visible.",
        "If a hand disappears, leave a small gap between your fingers."),
    "Dove": (
        "Spread both hands", "Cross at the wrists",
        "Face both palms toward the camera. Open your fingers wide so each hand forms a fan.",
        "Cross your wrists lightly with one hand angled left and the other right. Keep the fingers open and hold still.",
        "Keep your fingertips above your wrists. Keep both palms in view."),
    "Portal": (
        "Exit · anticlockwise", "Return · clockwise",
        "Point with one index finger. Start at the top of a large circle. Move left, down, right and back to the top.",
        "Lower your hand. To return, start at the top again and move right, down, left and back up. Follow the mirrored preview.",
        "Trace one smooth, closed loop in about two seconds. Try Portal guide in Practice."),
    "Particles": (
        "Touch · hold 0.5 s", "Flick inward",
        "Use your right hand on your right side, away from your face. Press thumb and middle fingertip together until the ring turns green.",
        "Flick the middle finger into your palm once. Leave the thumb open and middle finger curled for a moment.",
        "The Deliberate preset needs a half-second hold. Holding alone never fires.")
}

# SVG coordinates are in the same mirrored orientation as the private preview.
FIST = """<path d="M-23 42 L-25 25 Q-37 12 -33 -6 L-29 -19 Q-28 -25 -20 -24
L-20 -69 Q-19 -81 -12 -81 Q-4 -81 -4 -69 L-3 -29 Q6 -36 13 -26
Q22 -31 28 -20 Q39 -20 38 -4 L33 15 Q32 22 24 28 L24 42 Z"/>
<path d="M-3 -29 L-3 -6 Q0 2 9 -3 L13 -26 M9 -3 Q16 5 24 -4 L28 -20 M24 -4 Q29 2 36 -3
M-28 -16 Q-17 -19 -4 -5 L6 4 Q9 13 -1 14 L-15 5 Q-10 16 -16 23" fill="none"/>
<path d="M-21 -28 L-20 -69 Q-19 -81 -12 -81 Q-4 -81 -4 -69 L-3 -31" fill="none" stroke="#82f0c8" stroke-width="4"/>"""
FAN = """<path d="M-12 62 L-15 30 Q-18 15 -31 2 L-47 -15 Q-51 -22 -44 -24 Q-39 -26 -25 -13
L-40 -52 Q-41 -61 -33 -60 L-16 -32 L-22 -75 Q-21 -84 -14 -80 L-3 -35
L2 -82 Q6 -91 13 -83 L11 -33 L26 -66 Q35 -71 35 -60 L24 -19
Q25 6 16 20 L13 62 Z"/><path d="M-24 -13 Q-6 -4 -3 12 M-14 26 L15 24" fill="none"/>"""
SNAP = """<path d="M-12 62 L-16 39 Q-35 27 -42 5 L-55 -25 Q-56 -36 -48 -35
Q-40 -33 -27 -10 L-23 -8 L-29 -59 Q-28 -72 -18 -68 L-5 -24
L4 -31 Q13 -37 20 -26 Q29 -30 33 -19 Q46 -20 43 -5 L37 19 Q34 30 27 36 L28 62 Z"/>
<path d="M-6 -22 L-18 -37 L-45 -27 Q-56 -26 -52 -36 L-25 -53 Q-17 -57 -8 -49 L13 -25 L16 -9" fill="#3c3860" stroke="#85efd0"/>
<path d="M19 -23 L7 -9 Q3 2 13 3 L30 -9 M30 -8 L22 2 Q17 14 31 10 L38 5 M-26 -10 Q-10 -2 -12 16" fill="none"/>"""
FLICK = """<path d="M-13 62 L-18 37 Q-34 26 -43 5 L-66 -15 Q-72 -23 -63 -26
Q-56 -27 -29 -11 L-25 -13 L-33 -56 Q-36 -71 -24 -71 L-7 -27
Q4 -37 14 -25 Q24 -30 29 -17 Q43 -18 41 -3 L34 20 Q31 29 23 36 L24 62 Z"/>
<path d="M-9 -26 Q0 -35 13 -24 L18 -8 L-3 12 Q-16 13 -12 1 L2 -11 L-7 -16" stroke="#85efd0" fill="#304f50"/>
<path d="M15 -23 L25 -10 L11 9 Q11 17 20 14 L33 2 M-29 -10 Q-17 -4 -19 14" fill="none"/>"""


def hand(shape, x, y, flip=1, angle=0, size=1, second=False):
    colors=("#90c9fa","#223c55") if second else ("#d0c5ff","#3c3860")
    return (f'<g transform="translate({x} {y}) rotate({angle}) scale({flip*size} {size})" '
            f'stroke="{colors[0]}" fill="{colors[1]}" stroke-width="3" '
            f'stroke-linejoin="round" stroke-linecap="round">{shape}</g>')


def diagram(effect, right):
    mint="#88edce"
    if effect=="Crow":
        delta=22 if right else 62
        art=hand(FIST,130-delta,106,-1,0)+hand(FIST,130+delta,106,1,0,1,True)
        if not right:
            art+='<path d="M104 65h14m-6 -6 6 6-6 6 M156 65h-14m6 -6-6 6 6 6" fill="none" stroke="#efcd87" stroke-width="3"/>'
    elif effect=="Dove":
        delta=18 if right else 61
        angle=39 if right else 8
        art=hand(FAN,130-delta,89,1,-angle,.94)+hand(FAN,130+delta,89,-1,angle,.94,True)
    elif effect=="Portal":
        art=(f'<g transform="translate({0 if right else 260} 0) scale({1 if right else -1} 1)">'
             '<circle cx="130" cy="80" r="58" stroke="#7660ba" fill="#272238" stroke-width="3" stroke-dasharray="3 6"/>'
             '<path d="M130 22A58 58 0 1 1 84 45" fill="none" stroke="#c7b3ff" stroke-linecap="round" stroke-width="4"/>'
             '<path d="M177 42L192 54L197 34 M73 99L79 82L92 94" fill="none" stroke="#fff" stroke-width="4"/>'
             f'<circle cx="130" cy="22" r="7" fill="{mint}"/></g>'+hand(FIST,137,116,1,0,.66))
    else:
        art=hand(FLICK if right else SNAP,145,94,1,0,1.04)
        if right:
            art+='<path d="M88 50 Q88 78 117 89 M100 89 L117 89 L111 74" stroke="#88edce" fill="none" stroke-width="4" stroke-linecap="round"/>'
        else:
            art+=f'<circle cx="94" cy="60" r="15" fill="none" stroke="{mint}" stroke-width="3"/><circle cx="94" cy="60" r="4" fill="{mint}"/>'
    return art


def diagram_svg(effect):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="536" height="174" viewBox="0 0 536 174">'
            +''.join(f'<g transform="translate({276*i} 0)"><rect width="260" height="174" rx="15" fill="#21212f"/>'
                      +diagram(effect,i)+'</g>' for i in (0,1))+'</svg>').encode()


class Tutorial(QDialog):
    def __init__(self, panel, initial="Particles"):
        super().__init__(panel)
        self.setWindowTitle("PhantomCam   /   Gesture guide")
        self.setMinimumWidth(574)
        self.panel=panel
        layout=QVBoxLayout(self)
        layout.setContentsMargins(20,16,20,18)
        layout.setSpacing(12)
        layout.addWidget(label("Learn the signs","name"))
        layout.addWidget(label("Follow the mirrored preview. Lower your hands between signs."))
        nav=row(5)
        self.tabs={}
        for i,name in enumerate(EFFECTS):
            btn=button("Snap" if name=="Particles" else name,lambda n=name:self.select(n),"seg")
            btn.setCheckable(True)
            btn.setIcon(icon(name,ACCENTS[i]))
            btn.setMinimumHeight(34)
            nav.addWidget(btn,1)
            self.tabs[name]=btn
        layout.addLayout(nav)
        self.picture=QSvgWidget()
        self.picture.setFixedSize(536,174)
        layout.addWidget(self.picture,alignment=Qt.AlignmentFlag.AlignCenter)
        headings,steps=row(15),row(15)
        self.headers=[]
        self.steps=[]
        for _ in range(2):
            h=label("","studio")
            desc=label("")
            desc.setWordWrap(True)
            desc.setAlignment(Qt.AlignmentFlag.AlignTop)
            desc.setMinimumHeight(75)
            self.headers.append(h)
            self.steps.append(desc)
            headings.addWidget(h,1)
            steps.addWidget(desc,1)
        layout.addLayout(headings)
        layout.addLayout(steps)
        self.retry=label("")
        self.retry.setWordWrap(True)
        layout.addWidget(self.retry)
        self.back=label("","studio")
        self.back.setWordWrap(True)
        layout.addWidget(self.back)
        foot=row()
        foot.addWidget(button("Close",self.reject))
        foot.addStretch()
        self.action=button("",self.accept,"primary")
        foot.addWidget(self.action)
        layout.addLayout(foot)
        self.select(initial)
        self.resize(584,self.sizeHint().height())

    def select(self,name):
        self.effect=name
        for n,btn in self.tabs.items():
            btn.setChecked(n==name)
        a,b,x,y,tip=GUIDES[name]
        self.picture.load(QByteArray(diagram_svg(name)))
        self.picture.setAccessibleName(x+" "+y)
        for i,(title,step) in enumerate(((a,x),(b,y))):
            self.headers[i].setText(f"0{i+1}    {title}")
            self.steps[i].setText(step)
        self.retry.setText(tip)
        view=self.panel.engine.view
        reverse={"Portal":"Trace clockwise","Particles":"Snap again"}.get(name,"Repeat "+name)
        if name!="Particles" and view.get("snap_return",True):
            reverse+=" or snap"
        self.back.setText("Return   /   "+reverse+".   ·   Reappear is always available when hidden.")
        self.action.setText("Try in Practice" if view.get("camera") else "Preview "+name+" on sample")
        self.action.setEnabled(not view.get("publishing") and not view.get("preparing") and
                               not view.get("review") and not view.get("countdown") and
                               view.get("phase","Live") in ("Live","Hidden"))
        if view.get("publishing"):
            self.action.setText("Stop output to try privately")
