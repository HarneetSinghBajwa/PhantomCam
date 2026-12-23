"""Offline inference. Camera frames are passed by reference and never written to disk."""
import time
import threading
import queue
import cv2
import numpy as np
from .paths import MODELS, WIDTH, HEIGHT
from .gestures import Gestures, seal, wings, depth_features, crow_rejection, usable_hands
from .profiles import PROFILES
from .crow import CrowSearch

def image(bgr):
    import mediapipe as mp
    return mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))

class Vision:
    def __init__(self):
        self.tasks={}
        self.next_crop=0
        self.search=CrowSearch()
        self.depths={}
        self.rights={}
        self.face_zone=None
        self.face_seen=self.face_sample=-1.
        self.checks=None

    def get(self, kind):
        if kind in self.tasks:
            return self.tasks[kind]
        import mediapipe as mp
        v=mp.tasks.vision
        def base(filename):
            return mp.tasks.BaseOptions(model_asset_buffer=(MODELS/filename).read_bytes())
        if kind=='hands':
            task=v.HandLandmarker.create_from_options(v.HandLandmarkerOptions(
                base_options=base('hand_landmarker.task'), num_hands=2,
                running_mode=v.RunningMode.VIDEO, min_hand_detection_confidence=.54,
                min_hand_presence_confidence=.50,min_tracking_confidence=.53))
        elif kind=='seal':
            task=v.HandLandmarker.create_from_options(v.HandLandmarkerOptions(
                base_options=base('hand_landmarker.task'),num_hands=2,
                min_hand_detection_confidence=.32,min_hand_presence_confidence=.35))
        elif kind=='face':
            task=v.FaceLandmarker.create_from_options(v.FaceLandmarkerOptions(
                base_options=base('face_landmarker.task'),num_faces=1))
        else:
            task=v.ImageSegmenter.create_from_options(v.ImageSegmenterOptions(
                base_options=base('selfie_segmenter_landscape.tflite'),
                output_category_mask=False,output_confidence_masks=True))
        self.tasks[kind]=task
        return task

    def inspect_pair(self,source,hands):
        valid=usable_hands(hands,WIDTH)
        self.checks.append(f"{source}_{len(valid)}")
        if len(valid)==2:
            reason=crow_rejection(*valid,WIDTH,HEIGHT)
            self.checks.append(source+"_"+(reason or "valid"))

    def hands(self, frame, ts, crow=True):
        small=cv2.resize(frame,(640,360))
        detected=self.get("hands").detect_for_video(image(small),ts)
        # Mirror landmarks, not outgoing video, to match the local preview.
        hands=[np.array([((1-p.x)*WIDTH,p.y*HEIGHT) for p in h],np.float32)
               for h in detected.hand_landmarks]
        # Right was the dominant label in the right-hand trial. Mirror
        # coordinates once and keep the original label for this camera.
        self.rights={id(a):float(labels[0].score)*(1 if labels[0].category_name=="Right" else -1)
                     for a,labels in zip(hands,detected.handedness) if labels}
        self.depths={id(a):depth_features(np.array([(p.x,p.y,p.z) for p in world],np.float32))
                     for a,world in zip(hands,detected.hand_world_landmarks)}
        if self.checks is not None:
            self.inspect_pair("main",hands)
            if not crow:
                self.checks.append("crop_suppressed")
        if not crow:
            self.search.reset()
            return hands
        valid=usable_hands(hands,WIDTH)
        self.search.follow(valid,ts)
        recovered=self.search.track(small,valid,ts,self.checks)
        if len(valid)==2 and (seal(*valid,WIDTH,HEIGHT) or wings(*valid)):
            return hands
        if recovered is not None:
            return recovered
        # Spend at most one more inference on the current frame.
        if ts>=self.next_crop:
            self.next_crop=ts+40
            view=self.search.choose(ts)
            patch,restore=self.search.rotated(small,valid,view)
            result=self.get("seal").detect(image(patch))
            cropped=usable_hands(restore(result.hand_landmarks),WIDTH)
            if self.checks is not None:
                self.inspect_pair("crop",cropped)
            matched=len(cropped)==2 and seal(*cropped,WIDTH,HEIGHT)
            self.search.outcome(view,ts,matched)
            if matched:
                self.search.follow(cropped,ts)
                self.search.seed(small,cropped,ts)
                return cropped
        return hands

    def exclusion_zone(self,frame,stamp):
        """Short-lived ellipse for Snap only. Never send face data to the UI."""
        if stamp-self.face_seen>.50:
            self.face_zone=None
        if stamp-self.face_sample>=.20:
            self.face_sample=stamp
            result=self.get("face").detect(image(cv2.resize(frame,(640,360))))
            if result.face_landmarks:
                pts=np.array([((1-p.x)*WIDTH,p.y*HEIGHT) for p in result.face_landmarks[0]])
                center=(pts.min(axis=0)+pts.max(axis=0))*.5
                radius=np.ptp(pts,axis=0)*.62
                if np.isfinite(pts).all() and min(radius)>10:
                    if self.face_zone:
                        center=.7*center+.3*np.array(self.face_zone[:2])
                    self.face_zone=(*center,*radius)
                    self.face_seen=stamp
        return self.face_zone

    def mask(self, frame):
        small=cv2.resize(frame,(512,288))
        result=self.get("person").segment(image(small))
        raw=result.confidence_masks[0].numpy_view().squeeze()
        m=np.clip((raw-.18)*1.65,0,1)
        mask=cv2.resize(m,(WIDTH,HEIGHT))
        return cv2.GaussianBlur(mask,(9,9),2.0)

    def eyes(self, frame):
        result=self.get("face").detect(image(cv2.resize(frame,(640,360))))
        if not result.face_landmarks:
            return []
        face=result.face_landmarks[0]
        return [(int(face[i].x*WIDTH),int(face[i].y*HEIGHT)) for i in (468,473)]

    def close(self):
        for task in self.tasks.values():
            task.close()
        self.tasks.clear()

def room_moved(room, frame, person):
    """Estimate camera motion from matched features outside the foreground."""
    a=cv2.cvtColor(cv2.resize(room,(480,270)),cv2.COLOR_BGR2GRAY)
    b=cv2.cvtColor(cv2.resize(frame,(480,270)),cv2.COLOR_BGR2GRAY)
    bg=(cv2.resize(person,(480,270))<.15).astype('uint8')*255
    cv2.rectangle(bg,(140,30),(340,269),0,-1)
    pts=cv2.goodFeaturesToTrack(a,120,.025,8,mask=bg)
    if pts is None or len(pts)<12:
        return False
    q,ok,err=cv2.calcOpticalFlowPyrLK(a,b,pts,None)
    valid=(ok.ravel()==1)&(err.ravel()<25)
    if valid.sum()<12:
        return False
    shifts=(q.reshape(-1,2)-pts.reshape(-1,2))[valid]
    median=np.median(shifts,axis=0)
    return bool(np.linalg.norm(median)>7 and (np.linalg.norm(shifts-median,axis=1)<4).mean()>.6)

class HandWorker(threading.Thread):
    """Keep only the latest input. Epochs invalidate results across mode changes."""
    def __init__(self):
        super().__init__(daemon=True)
        self.latest=None
        self.wake=threading.Event()
        self.answer=queue.SimpleQueue()
        self.done=False
        self.profile=PROFILES["Meeting"]
        self.compare=False
        self.inspect_crow=False

    def submit(self, frame, epoch, enabled, hidden, stamp, prearmed=False):
        self.latest=(frame,epoch,enabled,hidden,stamp,prearmed,self.profile)
        self.wake.set()

    def run(self):
        tracker=Vision()
        key=None
        last_ms=0
        previous=None
        try:
            while not self.done:
                if not self.wake.wait(.2):
                    # Do not keep a grayscale tracking reference while paused.
                    tracker.search.reset()
                    continue
                self.wake.clear()
                job=self.latest
                if not job or self.done:
                    continue
                frame,epoch,enabled,hidden,stamp,prearmed,profile=job
                # A submission between wake.clear() and reading latest can leave
                # the event set a second time for the same camera observation.
                if previous == (epoch, stamp):
                    continue
                previous = (epoch, stamp)
                try:
                    if key!=epoch:
                        tracker.search.reset()
                        tracker.next_crop=0
                        gestures=Gestures(prearmed,profile)
                        reference=Gestures(prearmed) if self.compare else None
                        key=epoch
                    last_ms=max(last_ms+1,int(stamp*1000))
                    # A rotated chest crop helps overlapping index fingers. Avoid
                    # the second inference while following a moving fingertip.
                    path = gestures.stroke.points
                    drawing = len(path) >= 6 and stamp - path[-1][0] < .22
                    if self.inspect_crow:
                        tracker.checks=[]
                        prior_hits=gestures.hits if gestures.hold=="Crow" else 0
                        bridged=gestures.crow_bridged
                        if drawing or gestures.down is not None:
                            tracker.checks.append("drawing" if drawing else "snap_contact")
                    hands=tracker.hands(frame,last_ms,"Crow" in enabled and not drawing and gestures.down is None)
                    face=(tracker.exclusion_zone(frame,stamp)
                          if profile.name=="Deliberate" and "Particles" in enabled else None)
                    result=gestures.update(hands,stamp,enabled,hidden,depths=tracker.depths,
                                           rights=tracker.rights,face=face)
                    if result.name or result.released:
                        tracker.search.reset()
                    if self.inspect_crow:
                        if prior_hits and result.name!="Crow" and (gestures.hold!="Crow" or gestures.hits<prior_hits):
                            tracker.checks.append("hold_expired")
                        if gestures.crow_bridged and not bridged:
                            tracker.checks.append("hold_resumed")
                        result.checks=tuple(tracker.checks)
                    if reference:
                        baseline=reference.update(hands,stamp,enabled,hidden,depths=tracker.depths)
                        if baseline.name=="Particles":
                            result.reference=baseline.reason
                    self.answer.put((epoch,stamp,result,hands,None))
                except Exception as err:
                    self.answer.put((epoch,stamp,None,None,str(err)))
                    time.sleep(.5)
                del job,frame
        finally:
            tracker.close()

    def halt(self):
        self.latest=None
        self.done=True
        self.wake.set()
