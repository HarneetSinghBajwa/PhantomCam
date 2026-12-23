"""Snap detection settings and private calibration. Distances use palm lengths."""
from dataclasses import dataclass
from statistics import median
import math


@dataclass(frozen=True)
class Profile:
    name: str
    gap: float
    pull: float
    travel: float
    speed: float
    contact_time: float
    timeout: float


PROFILES = {
    "Deliberate": Profile("Deliberate", .46,.19,.285,1.95,.500,.40),
    "Classic": Profile("Classic", .42,.21,.32,2.35,0,.28),
    "Meeting": Profile("Meeting", .46,.19,.285,1.95,.045,.33),
    "Responsive": Profile("Responsive", .38,.26,.38,2.65,.025,.27),
    "Low FPS": Profile("Low FPS", .45,.23,.34,2.05,.06,.415),
}
LIMITS = {"gap":(.26,.46), "pull":(.19,.37), "travel":(.31,.55), "speed":(1.95,3.5)}


def resolve(name, personal=None):
    if name == "Personalized" and isinstance(personal,dict):
        if all(type(personal.get(k)) in (int,float) and lo<=personal[k]<=hi
               for k,(lo,hi) in LIMITS.items()):
            return Profile(name, **{k:personal[k] for k in LIMITS}, contact_time=.05, timeout=.39)
    return PROFILES.get(name, PROFILES["Meeting"]) if isinstance(name,str) else PROFILES["Meeting"]


def lab_profile(data):
    """Avoid silently switching to a quick profile after a bad settings load."""
    name=data.get("profile")
    profile=resolve(name,data.get("personal"))
    return profile if profile.name==name else PROFILES["Deliberate"]


def train(positives, negatives):
    """Robust center and deviation, bounded even if a training prompt was missed."""
    if len(positives)<12:
        return None
    params={}
    for index,(key,(lo,hi)) in enumerate(LIMITS.items()):
        values=[f[index] for f in positives]
        mid=median(values)
        mad=median(abs(v-mid) for v in values)
        value=mid+max(.09,2.5*mad) if index==0 else mid-max(.33*mid,2.5*mad)
        if index and negatives:
            value=max(value,min(.80*mid,median(f[index] for f in negatives)*1.08))
        if not math.isfinite(value):
            return None
        params[key]=round(min(hi,max(lo,value)),4)
    return params


class Calibration:
    """Each attempt uses a fresh recognizer and a fixed observation window."""
    prompts=("Normal snap", "Fast snap", "Slow snap", "No snap", "Validate snap", "Validate no snap")
    negatives=("Open and close your hand", "Wave slowly", "Point with your index finger",
               "Pinch and open without flicking", "Move your whole hand sideways")

    def __init__(self, now):
        self.index=0
        self.positive=[]
        self.negative=[]
        self.candidate=None
        self.hits=self.false=0
        self.message=""
        self.done=False
        self.start(now)

    def start(self,now):
        self.start_at=now+1.25
        self.end_at=self.start_at+2.75
        self.seen=0
        self.fired=False
        self.example=None

    @property
    def profile(self):
        return resolve("Personalized",self.candidate) if self.candidate else PROFILES["Low FPS"]

    def prompt(self,now):
        group,n=divmod(self.index,5)
        action=self.negatives[n] if group in (3,5) else "Touch, wait for green, then flick down"
        if now < self.start_at:
            action="Lower hands · prepare"
        return f"{self.index+1}/30   {self.prompts[group]}   ·   {action}"

    def observe(self,stamp,result,hands):
        if not self.start_at<=stamp<=self.end_at:
            return
        self.seen+=int(bool(hands))
        if result.features and (not self.example or result.features[1]>self.example[1]):
            self.example=result.features
        if result.name=="Particles":
            self.fired=True

    def advance(self,now):
        if now<self.end_at:
            return False
        if self.seen<2:
            self.message="Hand not visible. Repeat this step."
        else:
            self.message=""
            if self.index<15:
                if self.fired and self.example:
                    self.positive.append(self.example)
            elif self.index<20:
                if self.example:
                    self.negative.append(self.example)
            elif self.index<25:
                self.hits+=int(self.fired)
            else:
                self.false+=int(self.fired)
            self.index+=1
            if self.index==20:
                self.candidate=train(self.positive,self.negative)
                if not self.candidate:
                    self.done=True
                    self.message="Too few clear snaps. Previous profile kept. Try again."
            if self.index==30:
                self.done=True
                passed=self.hits>=4 and not self.false
                self.message=f"{self.hits}/5 snaps · {self.false}/5 false triggers. " + (
                    "Personalized profile ready." if passed else "Previous profile kept. Try again.")
                if not passed:
                    self.candidate=None
        if not self.done:
            self.start(now)
        return True
