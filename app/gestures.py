"""Temporal gesture recognizer. Input is in mirrored pixel coordinates."""
from collections import deque
from dataclasses import dataclass
import math
import numpy as np
from .profiles import PROFILES

@dataclass
class Result:
    name: str = ""
    origin: tuple | None = None
    hint: str = ""
    trail: tuple = ()
    clockwise: bool = False
    released: bool = False
    # Thumb and middle fingertip, only for the private contact indicator.
    contact: tuple = ()
    features: tuple = ()
    reason: str = ""
    progress: float = 0.
    reference: str = ""
    checks: tuple = ()

def length(v):
    return math.hypot(float(v[0]), float(v[1]))

def extended(h, tip):
    return length(h[tip]-h[0]) > 1.18*length(h[tip-2]-h[0])

def palm(h):
    return max(1., length(h[0]-h[9]), length(h[5]-h[17]))

def pointing(a, following=False):
    # During a circle the finger tilts toward the lens. A small amount of
    # foreshortening or one flickering knuckle should not break a clear point.
    scale = palm(a)
    reach = length(a[8] - a[0])
    index = extended(a, 8) or (following and reach > length(a[6]-a[0]) + .10*scale)
    if not index:
        return False
    other = sum(extended(a, tip) for tip in (12, 16, 20))
    if not extended(a, 12) and not extended(a, 16):
        return True
    return (following and other == 1 and reach > max(length(a[i]-a[0]) for i in (12,16)) + .20*scale)

def seal(a,b,w,h):
    return not crow_rejection(a,b,w,h)

def crow_finger_open(hand,tip):
    # A folded finger can project sideways, far from the wrist, while the
    # fingertip points back down towards the palm. Only discount clear folds.
    if not extended(hand,tip):
        return False
    scale=palm(hand)
    return not (hand[tip,1]>hand[tip-2,1]+.06*scale and
                hand[tip,1]>hand[8,1]+.65*scale and
                length(hand[tip]-hand[tip-3])<.65*scale)

def crow_rejection(a,b,w,h):
    """First failing geometry check. An empty reason is a valid Crow."""
    unit = (palm(a)+palm(b))/2
    center = (a[5]+b[5])/2
    if not (.16*w < center[0] < .84*w and .21*h < center[1] < .98*h):
        return "outside"
    distance=length(a[8]-b[8])
    if distance > 1.28*unit or length(a[5]-b[5]) > 2.05*unit:
        return "apart"
    # A small gap between index tips keeps both hands detectable. For a wider
    # gap demand aligned tips and two clearly curled remaining fingers.
    if distance>.84*unit and (abs(a[8,1]-b[8,1])>.48*unit or
                              any(extended(x,12) or extended(x,16) for x in (a,b))):
        return "alignment"
    if not .16*unit < length(a[0]-b[0]) < 3.6*unit:
        return "wrists"
    if min(palm(a),palm(b)) < .52*unit:
        return "scale"
    for hand in a,b:
        up=hand[5,1]-hand[8,1]
        if up < .39*palm(hand) or (not extended(hand,8) and up<.76*palm(hand)):
            return "index"
        if sum(crow_finger_open(hand,i) for i in (12,16,20)) >= 2:
            return "curl"
    return "ring" if crow_finger_open(a,16) and crow_finger_open(b,16) else ""

def usable_hands(hands,w):
    return [a for a in hands if a.shape == (21, 2) and np.isfinite(a).all() and palm(a) > w*.025]

def wings(a,b):
    unit = (palm(a)+palm(b))/2
    # Crossed wrists, opposite slants and broad open fans.
    return (length(a[0]-b[0]) < 1.36*unit and
            (a[9,0]-a[0,0])*(b[9,0]-b[0,0]) < -.045*unit**2 and
            length(a[9]-b[9]) > .70*unit and
            all(hand[9,1]<hand[0,1] and sum(extended(hand,i) for i in (8,12,16,20))>=3
                and length(hand[8]-hand[20]) > .88*palm(hand) for hand in (a,b)))

def circle(points, width):
    """Signed rotation about a fitted center in the mirrored view (+ clockwise)."""
    if len(points) < 9:
        return 0, None, False
    points = np.asarray(points, dtype=float)
    span = np.ptp(points, axis=0)
    aspect = span.min() / max(span.max(), 1.)
    if span.min() < .078 * width or aspect < .52:
        return 0, None, False
    # Center the coordinates before the algebraic fit. A bounding box center drifts
    # while the user is still drawing and makes a partial arc look nearly complete.
    mean = points.mean(axis=0)
    q = points - mean
    offset, _, rank, _ = np.linalg.lstsq(2 * q, (q*q).sum(axis=1), rcond=None)
    if rank < 2:
        return 0, None, False
    center = mean + offset
    # Perspective and wrist motion turn real circles into ovals. Bound the
    # aspect ratio above, then measure radius and angles in normalized axes.
    d = (points - center) / span
    r = np.hypot(*d.T)
    radius = r.mean()
    if radius > 1. or np.min(r) < .33 * radius:
        return 0, None, False
    # An elongated lobe of a figure eight can close on itself. Require more
    # regular radii on narrow paths so a pointed end does not count as a loop.
    if np.max(r) > (1.25 if aspect < .68 else 1.45) * radius:
        return 0, None, False
    angle = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    steps = np.diff(angle)
    turn = float(angle[-1] - angle[0])
    valid = (5.58 <= abs(turn) <= 7. and abs(turn) > .76 * np.abs(steps).sum()
             and np.max(np.abs(steps)) < 1.6 and r.std() < .28 * radius
             and length(d[0] - d[-1]) < .74 * radius)
    return turn, tuple(center), valid


class Stroke:
    """Keep observations through brief loss. Never invent samples to close a loop."""
    GRACE = .42
    WINDOW = 4.8

    def __init__(self):
        self.points = deque(maxlen=160)
        self.last_seen = None

    def expire(self, t):
        if self.points and t - self.last_seen > self.GRACE:
            self.points.clear()
            return True
        return False

    def path(self):
        return tuple(tuple(p) for _, p in self.points)

    def fit(self, width):
        points = np.asarray([p for _, p in self.points])
        full = circle(points, width)
        if full[2] or len(points) < 12:
            return full
        # A hand often enters the frame on the way to the intended start. Test
        # a bounded set of near-closure starts, each with its own duration check.
        distances = np.linalg.norm(points[:-8] - points[-1], axis=1)
        nearby = np.flatnonzero(distances < .40 * np.ptp(points, axis=0).max())
        for i in nearby[np.argsort(distances[nearby])[:6]]:
            if not i or self.points[-1][0] - self.points[i][0] < .32:
                continue
            candidate = circle(points[i:], width)
            if candidate[2]:
                return candidate
        return full

    def add(self, tip, t, width, hidden):
        self.last_seen = t
        while self.points and t - self.points[0][0] > self.WINDOW:
            self.points.popleft()
        if self.points and length(self.points[-1][1] - tip) > .25 * width:
            self.points.clear()
        if not self.points or length(self.points[-1][1] - tip) > .005 * width:
            self.points.append((t, tip.copy()))
        turn, center, complete = self.fit(width)
        path = self.path()
        expected = "clockwise" if hidden else "anticlockwise"
        if center is None:
            hint = "Trace a large circle" if hidden is None else "Trace " + expected
            return Result(hint=hint, trail=path)
        clockwise = turn > 0
        label = "Clockwise" if clockwise else "Anticlockwise"
        if complete and self.points[-1][0] - self.points[0][0] >= .32:
            self.points.clear()
            if hidden is not None and clockwise != hidden:
                return Result(hint="Wrong way · try " + expected, trail=path)
            return Result("Portal", center, "Portal recognized", path, clockwise)
        if hidden is not None and clockwise != hidden and abs(turn) > 2:
            hint = "Reverse direction · draw " + expected
        elif abs(turn) > 5.4:
            hint = "Close the circle at the start dot"
        else:
            hint = f"{label}  {int(abs(turn) / math.tau * 100)}%"
        return Result(hint=hint, trail=path)


@dataclass
class SnapContact:
    start: float
    last: float
    wrist: np.ndarray
    scale: float
    middle: np.ndarray
    thumb: tuple
    gap: float
    hits: int = 1
    axis: tuple = ()
    angle: float = 0.
    side: int = 0
    confirmed: bool = False
    reach: float = 0.
    last_tip: tuple = ()
    depth: tuple = ()
    finish_since: float | None = None
    finish_hits: int = 0
    finish_last: float = 0.

    def same_hand(self, a):
        ratio = palm(a) / self.scale
        return .68 <= ratio <= 1.42 and length(a[0]-self.wrist) <= .80*self.scale

    @property
    def ready(self):
        # One very clear contact, or overlapping pads over multiple observations.
        return self.gap <= .27 or (self.hits >= 2 and self.last-self.start >= .055)


def touching(a, threshold=.42):
    scale = palm(a)
    gap = length(a[4]-a[12])/scale
    reach = length(a[12]-a[0])/scale
    # The thumb often rests against a *curled* middle finger while pointing.
    # An extended index by itself does not rule out a real snap preparation.
    return gap <= threshold and reach >= 1.02 and reach > .84*length(a[10]-a[0])/scale


def snap_pose(a, gap_limit):
    """Allow an oblique view and fingertip pads touching below the drawn tips."""
    s=palm(a)
    reach=length(a[12]-a[0])/s
    thumb=length(a[4]-a[0])/s
    gap=length(a[4]-a[12])/s
    if reach<.83 or thumb<.70 or gap>gap_limit:
        return False
    # Thumb against a closed fist is common when tracing a Portal.
    if pointing(a) and reach<1.04 and length(a[8]-a[0])>1.35*s:
        return False
    return reach>.72*length(a[10]-a[0])/s


def geometry(a):
    """Express the fingertip in a moving palm basis. Reject reversed hand assignments."""
    axis=a[9]-a[0]
    axis=axis/max(length(axis),1.)
    side=a[5]-a[17]
    cross=axis[0]*side[1]-axis[1]*side[0]
    v=(a[12]-a[0])/palm(a)
    tip=np.array([v@axis,v[0]*axis[1]-v[1]*axis[0]])
    u=a[10]-a[9]
    end=a[12]-a[10]
    angle=math.acos(float(np.clip(u@end/max(length(u)*length(end),1.),-1.,1.)))
    return tip,tuple(axis),angle,int(np.sign(cross)) if abs(cross)>.24*palm(a) else 0


def depth_features(world):
    """Scale-free geometry for edge-on fingers. No absolute hand positions."""
    def dist(i,j):
        return float(np.linalg.norm(world[i]-world[j]))
    s=max(dist(0,9),dist(5,17))
    if s<1e-5 or not np.isfinite(world).all():
        return ()
    return (dist(4,12)/s,dist(0,12)/s,dist(9,12)/s,dist(4,9)/s,
            dist(12,16)/s,dist(8,12)/s,dist(4,8)/s)


def depth_contact(d):
    if not d:
        return False
    gap,reach,extension,thumb,ring,index,pinch=d
    return (gap<.48 and reach>.95 and extension>.50 and thumb>.32
            and gap<pinch+.06 and index>.18)


def overlaps_face(hand, face):
    """Finger segments against a padded ellipse, all in mirrored preview pixels."""
    if face is None:
        return False
    x,y,rx,ry=face
    if abs(hand[9,0]-x)>rx+palm(hand)*2:
        return False
    fingers=((hand[1:]-[x,y])/[rx,ry]).reshape(5,4,2)
    start=fingers[:,:-1]
    delta=fingers[:,1:]-start
    u=np.clip(-(start*delta).sum(axis=2)/np.maximum((delta*delta).sum(axis=2),1e-8),0,1)
    closest=start+u[:,:,None]*delta
    return bool(((closest*closest).sum(axis=2)<=1).any())


def loaded_pose(a,depth,limit):
    # Reject an apparent pinch caused solely by projection.
    if depth and depth[0]>.62:
        return False
    return snap_pose(a,limit) or (depth_contact(depth) and length(a[4]-a[12])<.60*palm(a))


@dataclass
class DeliberateContact(SnapContact):
    elapsed: float = 0.
    armed_at: float | None = None
    interrupted: bool = False
    pending: str = ""

    def sample(self,a,t,tip,axis,angle,gap,depth,profile):
        # Only credit intervals bounded by two valid contact observations.
        if not self.interrupted:
            self.elapsed+=t-self.last
        self.interrupted=False
        self.hits+=1
        # Use one coherent reference frame for BOTH displacement and velocity.
        self.last,self.wrist,self.scale=t,a[0].copy(),palm(a)
        self.middle,self.axis,self.angle=tip,axis,angle
        self.thumb,self.gap,self.depth=tuple(a[4]),gap,depth
        self.last_tip=tuple(a[12])
        self.finish_since=None
        self.finish_hits=0
        # Five observations span a full half-second even at 8 fps.
        if self.armed_at is None and self.hits>=5 and self.elapsed+1e-9>=profile.contact_time:
            self.armed_at=t
        armed=self.armed_at is not None
        fraction=1. if armed else min(.99,self.elapsed/profile.contact_time)
        return Result(hint="Snap ready · flick now" if armed else f"Hold steady · {int(100*fraction)}%",
                      contact=(self.thumb,tuple(a[12])),reason="ready" if armed else "contact",
                      progress=fraction)

class Gestures:
    def __init__(self, prearmed=False, profile=PROFILES["Meeting"]):
        self.profile=profile
        self.cadence=.1
        self.absent=None
        self.neutral_hits=0
        self.stroke = Stroke()
        self.down = self.since = self.previous = self.neutral = None
        self.locked = not prearmed
        self.block_until = 0.
        self.hold = ""
        self.last_hold = -1.
        self.hits = 0
        self.crow_center=None
        self.crow_bridged=False
        self.feedback = ""
        self.feedback_until = 0.

    def deliberate(self,hands,t,depths,rights,face,width):
        p=self.profile
        prev=self.down

        def reject(reason,hint):
            self.down=None
            return Result(reason=reason,hint=hint)

        if prev and prev.armed_at is not None and t-prev.armed_at>2.:
            self.locked=True
            self.neutral=None
            return reject("expired","Lower your hand and try again")
        if prev and t-prev.last>(.18 if prev.armed_at is None else p.timeout) and not (
                prev.finish_since is not None and t-prev.finish_since<=.17):
            self.down=prev=None
        if not hands:
            if prev:
                if prev.pending:
                    return reject("lost","Show your hand and retry")
                prev.interrupted=True
            return None
        contacts=[a for a in hands if loaded_pose(a,depths.get(id(a),()),p.gap)]
        if len(contacts)>1:
            return reject("ambiguous","Use one hand to snap")
        matches=[a for a in hands if prev.same_hand(a)] if prev else contacts
        if len(matches)!=1:
            return reject("identity","Keep the same hand in view") if prev else None
        a=matches[0]
        if overlaps_face(a,face):
            return reject("face","Move your hand away from your face")
        if a[9,0]<(face[0] if face else width/2)-.2*palm(a):
            return reject("side","Move your hand to your right")
        confidence=rights.get(id(a),0.)
        if confidence<.65:
            if prev and confidence>-.75 and t-prev.last<=.18 and not prev.pending:
                prev.interrupted=True
                return Result(reason="uncertain",hint="Keep your right hand in view")
            return reject("wrong_hand","Use your right hand")
        depth=depths.get(id(a),())
        tip,axis,angle,_=geometry(a)
        gap=length(a[4]-a[12])/palm(a)
        contact=bool(contacts and contacts[0] is a)
        if not prev:
            prev=self.down=DeliberateContact(t,t,a[0].copy(),palm(a),tip,tuple(a[4]),gap,hits=0)
        else:
            if np.dot(axis,prev.axis)<.6 or length(a[0]-prev.wrist)>.72*prev.scale:
                return reject("wrist","Keep your wrist steady")
            # Allow small changes in perspective, never credit the release frame
            # toward the hold requirement, even if tips still overlap in 2D.
            leaving=(gap>prev.gap+.14 or length(prev.middle)-length(tip)>.16 or
                     (depth and prev.depth and depth[0]-prev.depth[0]>.13))
            if not contact or leaving or prev.pending:
                if prev.armed_at is None:
                    return reject("early","Wait for the green ring, then flick")
                # Never discard an armed contact on the first blurred release
                # observation. Let the motion test evaluate the whole short motion window.
                return self.flick(a,t,tip,angle,gap,depth,True,len(hands)==1,p.timeout)
        return prev.sample(a,t,tip,axis,angle,gap,depth,p)

    def classic_snap(self, hands, t):
        # Keep a short contact history across a missing / motion-blurred frame.
        if self.down and t-self.down.last > .28:
            self.down = None
        if self.down:
            matches = [a for a in hands if self.down.same_hand(a)]
            if len(matches) != 1:
                if hands:
                    self.down = None
                return None
            a = matches[0]
        else:
            contacts = [a for a in hands if touching(a)]
            if len(contacts) != 1:
                return None
            a = contacts[0]
        scale = palm(a)
        middle = (a[12]-a[0])/scale
        gap = length(a[4]-a[12])/scale
        prev = self.down
        if touching(a):
            if not prev:
                self.down = SnapContact(t, t, a[0].copy(), scale, middle, tuple(a[4]), gap)
            else:
                prev.hits += 1
                prev.last, prev.gap = t, min(gap, prev.gap)
                prev.scale, prev.wrist = scale, a[0].copy()
                prev.middle, prev.thumb = middle, tuple(a[4])
            hint = "Snap ready · flick down" if self.down.ready else "Touch thumb to middle finger"
            return Result(hint=hint, contact=(tuple(a[4]), tuple(a[12])))
        if not prev or not prev.ready:
            self.down = None
            return None
        dt = t-prev.last
        travel = length(middle-prev.middle)
        pull = length(prev.middle)-length(middle)
        # Opening just the thumb, rotating a wrist or moving a whole hand
        # cannot substitute for the middle finger folding toward the palm.
        if (dt > 0 and gap >= max(.44, prev.gap+.19) and pull >= .21
                and travel >= max(.32, 2.35*dt)):
            self.down = None
            return Result("Particles", prev.thumb, "Snap recognized")
        if gap > .60 and pull < .08:
            self.down = None
        return None

    def snap(self,hands,t,depths):
        p=self.profile
        if p.name=="Classic":
            return self.classic_snap(hands,t)
        tolerance=min(p.timeout,max(.26,5.1*self.cadence))
        prev=self.down
        held=bool(prev and prev.confirmed and prev.hits>=3 and prev.last-prev.start>=.10
                  and p.name!="Responsive")
        if prev and t-prev.last>(.80 if held else tolerance):
            self.down=prev=None
        if not hands:
            if prev:
                prev.finish_hits=0
                prev.finish_since=None
            return None
        if len(hands)==2:
            a,b=hands
            both_raised=all(x[5,1]-x[8,1]>.29*palm(x) for x in hands)
            if (both_raised and length(a[8]-b[8])<1.65*max(palm(a),palm(b))) or (
                    sum(snap_pose(h,p.gap) for h in hands)>1):
                self.down=None
                return Result(hint="Separate the signs · use one hand to snap",reason="ambiguous")
        def is_contact(hand):
            depth=depths.get(id(hand),())
            return (snap_pose(hand,p.gap) or (depth_contact(depth) and
                    length(hand[4]-hand[12])<.60*palm(hand)))
        candidates=[a for a in hands if (prev.same_hand(a) if prev else is_contact(a))]
        if len(candidates)!=1:
            self.down=None
            return Result(hint="Keep the same hand in view",reason="identity") if prev else None
        a=candidates[0]
        depth=depths.get(id(a),())
        scale=palm(a)
        middle,axis,angle,side=geometry(a)
        gap=length(a[4]-a[12])/scale
        if prev and ((side and prev.side and side!=prev.side and len(hands)>1) or np.dot(axis,prev.axis)<.5
                     or length(a[0]-prev.wrist)>.72*prev.scale):
            # A single occluded frame should not destroy a confirmed contact.
            return Result(hint="Keep your wrist steady",reason="wrist")
        reach=length(middle)
        # Preserve the loaded pose through the first blurred frames of a flick.
        # Following a collapsing finger all the way down erased its displacement.
        prior=prev.depth if prev else ()
        d_open=d_pull=d_curl=d_thumb=d_ring=0.
        if prior and depth:
            d_open=depth[0]-prior[0]
            d_pull=prior[1]-depth[1]
            d_curl=prior[2]-depth[2]
            d_thumb=depth[3]-prior[3]
            d_ring=prior[4]-depth[4]
        leaving=prev and prev.confirmed and (gap>prev.gap+.14 or prev.reach-reach>.16
                                              or d_open>.13 or d_pull>.14)
        if is_contact(a) and not leaving:
            if not prev:
                prev=self.down=SnapContact(t,t,a[0].copy(),scale,middle,tuple(a[4]),gap)
            else:
                prev.last=t
                prev.hits+=1
                prev.gap=min(gap,prev.gap)
                prev.wrist,prev.scale=a[0].copy(),scale
                prev.thumb=tuple(a[4])
            if not prev.reach or reach>prev.reach or not prev.confirmed or t-prev.start>1.25:
                prev.middle,prev.reach,prev.angle=middle,reach,angle
            if depth and (not prior or depth[0]<prior[0] or not prev.confirmed):
                prev.depth=depth
            prev.last_tip=tuple(a[12])
            prev.finish_hits=0
            prev.finish_since=None
            prev.axis,prev.side=axis,side or prev.side
            prev.confirmed=(prev.hits>=2 and t-prev.start>=p.contact_time) or (
                p.name=="Responsive" and gap<=.22)
            return Result(hint="Snap ready · flick down" if prev.confirmed else "Hold thumb and middle finger together",
                          contact=(tuple(a[4]),tuple(a[12])),reason="ready" if prev.confirmed else "contact")
        if not prev.confirmed:
            self.down=None
            return Result(hint="Wait for the green ring",reason="short_contact")
        return self.flick(a,t,middle,angle,gap,depth,held,len(hands)==1,tolerance)

    def flick(self,a,t,middle,angle,gap,depth,held,one_hand,tolerance):
        """Shared snap motion cues. Deliberate adds a rigid-motion veto and bounded confirmation."""
        p,prev=self.profile,self.down
        deliberate=isinstance(prev,DeliberateContact)
        prior=prev.depth
        scale,reach=palm(a),length(middle)
        d_open=d_pull=d_curl=d_ring=0.
        if prior and depth:
            d_open=depth[0]-prior[0]
            d_pull=prior[1]-depth[1]
            d_curl=prior[2]-depth[2]
            d_ring=prior[4]-depth[4]
        dt=t-prev.last
        travel=length(middle-prev.middle)
        pull=length(prev.middle)-length(middle)
        # A missing observation bounds the release time. Limit compensation and
        # still require the measured fold and separation on a real release frame.
        compensation=0 if deliberate else min(.12,max(0.,dt-1.5*self.cadence))
        speed=travel/max(.035,dt-compensation)
        features=(prev.gap,pull,travel,speed)
        folded=angle-prev.angle>.26
        # Two independent release cues. The palm-relative curl and the opening
        # between finger pads cover different viewing angles of the same snap.
        opened=gap>=max(.35,prev.gap+.16)
        crisp=pull>=p.pull and travel>=p.travel and speed>=p.speed
        curled=folded and pull>=.15 and travel>=p.travel and speed>=p.speed
        strong=pull>=max(.36,p.pull) and speed>=p.speed and gap>=prev.gap+.08
        # At a side angle, projected tips can still overlap after a flick.
        # Require separation in depth plus curl or motion toward the ring finger.
        depth_move=max(d_pull,d_curl,d_ring)
        depth_speed=(max(0,d_open)+max(0,depth_move))/max(dt,.04)
        side_snap=(prior and depth and d_open>=.18 and depth[0]>=.42
                   and depth_move>=.13 and (d_pull>.09 or d_curl>.09)
                   and depth_speed>=p.speed and (d_ring>.09 or d_pull>=.19 or d_curl>=.18))
        # If the fastest part fell between camera frames, require a deliberate
        # open thumb and a sustained curled middle finger on the same hand.
        thumb_out=length(a[4]-a[0])>.82*scale
        curled_end=reach<1.20 and (pull>.12 or angle>1.1 and pull>.075)
        depth_end=bool(depth and prior and depth[0]>.54 and d_open>.18
                       and (d_pull>.12 or d_curl>.16) and depth[1]<1.30)
        finish=held and one_hand and thumb_out and (
                (gap>.54 and gap-prev.gap>.23 and curled_end) or depth_end)
        planar=(opened and (crisp or curled)) or strong
        if deliberate:
            # If world landmarks stayed rigid, a projected curl is a wrist tilt.
            rigid=(prior and depth and max(abs(d_open),abs(d_pull),abs(d_curl),abs(d_ring))<.065)
            if rigid or (prior and not depth):
                prev.finish_since=None
                prev.finish_hits=0
                prev.pending=""
                return Result(reason="rigid",hint="Flick your middle finger into your palm")
            if prev.pending:
                elapsed=t-prev.finish_since
                if elapsed>.17 or not (planar or (d_open>=.14 and max(d_pull,d_curl)>.08)):
                    self.down=None
                    return Result(reason="unconfirmed",hint="Release your hand and try again")
                if elapsed<.045:
                    return Result(reason="confirm",hint="Keep your thumb open")
                self.down=None
                return Result("Particles",prev.thumb,"Snap recognized",reason="side_flick")
            if dt<=tolerance and side_snap and not planar and travel<.12:
                prev.pending="side_flick"
                prev.finish_since=t
                return Result(reason="confirm",hint="Keep your thumb open")
            # A continuously visible slow uncurl is not a missed flick.
            finish=finish and (prev.interrupted or dt>max(.15,1.65*self.cadence)) and (
                max(speed,depth_speed)>=1.15 or prev.interrupted)
        if finish:
            if prev.finish_since is None or t-prev.finish_last>.17:
                prev.finish_since=t
                prev.finish_hits=0
            prev.finish_hits+=1
            prev.finish_last=t
        else:
            prev.finish_since=None
            prev.finish_hits=0
        if dt<=tolerance and (planar or side_snap):
            self.down=None
            reason=("flick" if planar else "side_flick") if deliberate else "snap"
            return Result("Particles",prev.thumb,"Snap recognized",features=features,reason=reason)
        if finish:
            if prev.finish_hits>=2 and t-prev.finish_since>=.08:
                self.down=None
                return Result("Particles",prev.thumb,"Snap recognized",features=features,reason="held_finish")
            return Result(hint="Hold thumb open · middle finger curled",reason="finishing",
                          contact=(tuple(a[4]),tuple(a[12])))
        reason="separation" if not opened else "fold" if pull<p.pull else "travel" if travel<p.travel else "speed"
        if depth and prior:
            reason+="+"+("depth_closed" if d_open<.18 else "depth_fold" if depth_move<.13 else "depth_speed")
        return Result(hint="Flick the middle finger into your palm",features=features,reason=reason,
                      contact=(prev.thumb,prev.last_tip))

    def update(self, hands, t, enabled, hidden=False, size=(1280, 720),depths=None,
               rights=None,face=None):
        """hidden=None allows both directions only in the private rehearsal."""
        w, h = size
        depths = depths or {}
        hands = usable_hands(hands,w)
        if self.previous is not None:
            if t <= self.previous:
                return Result(hint="Waiting for a new frame", trail=self.stroke.path())
            if t - self.previous > .45:
                self.__init__(profile=self.profile)
            else:
                self.cadence=.75*self.cadence+.25*min(.15,t-self.previous)
        self.previous = t
        lost = self.stroke.expire(t)
        held = ""
        if len(hands) == 2:
            if seal(*hands, w, h):
                held = "Crow"
            elif wings(*hands):
                held = "Dove"
        a = hands[0] if len(hands) == 1 else None
        following = len(self.stroke.points) >= 3
        # Follow a single clear pointer past a resting second hand. With two
        # possible pointers, keep only an unambiguous continuation of the path.
        if len(hands) == 2 and not held and following:
            last = self.stroke.points[-1][1]
            near = sorted((length(hand[8]-last), i) for i, hand in enumerate(hands)
                          if pointing(hand, True))
            if near and near[0][0] < .15*w and (len(near)==1 or near[1][0]-near[0][0] > .06*w):
                a = hands[near[0][1]]
        # A thumb resting on a curled middle finger is common while pointing.
        # Keep an already observed snap contact eligible for its release frame.
        point = a is not None and pointing(a, following)
        if self.locked or not enabled:
            # Empty enabled set is the release-only path during an animation.
            # It can observe a neutral pose, never a command for the next phase.
            self.down=None
            if held or any((self.profile.name=="Deliberate" and
                            loaded_pose(hand,depths.get(id(hand),()),self.profile.gap)) or
                           touching(hand,self.profile.gap) or pointing(hand) or
                           depth_contact(depths.get(id(hand))) for hand in hands):
                self.neutral = None
                self.neutral_hits=0
                self.absent=None
            else:
                if self.neutral is None or self.absent!=(not hands):
                    self.neutral = t
                    self.neutral_hits=0
                    self.absent=not hands
                self.neutral_hits+=1
            wait=.52 if not hands and self.profile.name!="Classic" else .24
            if self.neutral is not None and t-self.neutral >= wait and t >= self.block_until and self.neutral_hits>=3:
                self.locked = False
            return Result(hint="Lower hands briefly to arm" if self.locked else "Ready",
                          released=not self.locked)

        if held not in enabled:
            held = ""
        gap=t-self.last_hold
        if self.hold=="Crow" and not hands:
            self.crow_center=None
        if self.hold and gap>.24:
            # One short occlusion after an established Crow pose. Only resume
            # at the same location. Never count the missing interval or use
            # this allowance for a blank frame, a snap or a different sign.
            bridge=(self.hold=="Crow" and "Crow" in enabled and self.hits>=4
                    and not self.crow_bridged and gap<=.38 and bool(hands)
                    and self.crow_center is not None and held in ("","Crow")
                    and all(h[5,1]-h[8,1]>.39*palm(h) and
                            length(h[8]-self.crow_center)<.70*palm(h) for h in hands))
            if not bridge:
                self.hold = ""
            elif held=="Crow":
                self.since+=gap
                self.crow_bridged=True
        if held:
            if self.hold != held:
                self.hold, self.since, self.hits = held, t, 0
                self.crow_bridged=False
            if held=="Crow":
                self.crow_center=(hands[0][8]+hands[1][8])*.5
            self.last_hold = t
            self.hits += 1
            self.down = None
            target = .46 if held == "Crow" else .48
            elapsed = t - self.since
            if elapsed >= target and self.hits >= 4:
                return self.finish(Result(held, hint=held+" recognized"), enabled, t)
            return Result(hint=f"{held} hold  {min(99, int(elapsed/target*100))}%",
                          trail=self.stroke.path())
        if self.hold:
            return Result(hint=f"{self.hold} · keep both hands in view", trail=self.stroke.path())

        if "Particles" in enabled and (not following or self.profile.name!="Classic"):
            snap = (self.deliberate(hands,t,depths,rights or {},face,w)
                    if self.profile.name=="Deliberate" else self.snap(hands, t, depths))
            if snap and snap.name:
                return self.finish(snap, enabled, t)
            if snap and snap.contact:
                if snap.reason=="ready":
                    self.stroke.points.clear()
                return snap
            if snap and snap.reason and (not point or self.down or snap.reason=="ambiguous"):
                return snap
        else:
            self.down = None
            snap = None
        if point and "Portal" in enabled:
            result = self.stroke.add(a[8], t, w, hidden)
            if result.name:
                return self.finish(result, enabled, t)
            if not self.stroke.points:
                self.feedback, self.feedback_until = result.hint, t+1.1
            elif t < self.feedback_until:
                result.hint = self.feedback
            return result
        if self.stroke.points:
            return Result(hint="Keep pointing · continue the circle", trail=self.stroke.path())
        if lost:
            self.feedback, self.feedback_until = "Lost the point · start a new circle", t+1.1
        if t < self.feedback_until:
            return Result(hint=self.feedback)
        if len(hands) == 2:
            if "Crow" in enabled and all(a[8,1]<a[5,1] for a in hands):
                return Result(hint="Crow · bring upright index fingers side by side",reason="alignment")
            return Result(hint="Raise index tips or cross open wrists",reason="two_hands")
        if len(hands)==1 and enabled=={"Crow"}:
            return Result(hint="Show both wrists · start with hands apart",reason="one_hand")
        if enabled=={"Particles"} and hands:
            return Result(hint="Touch thumb and middle finger above your palm",reason="no_contact")
        if point and "Portal" not in enabled:
            return Result(hint="Portal is off for this state")
        return Result(hint="Ready · point with one index finger" if hands else "Ready · show your hands")

    def finish(self, result, enabled, t):
        self.locked = True
        self.block_until = t + .8
        self.neutral = self.down = None
        self.hold = ""
        self.stroke.points.clear()
        if result.name not in enabled:
            return Result(hint=result.name+" is disabled")
        return result
