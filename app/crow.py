"""Additional view for adjacent upright index fingers. No synthetic landmarks."""
import cv2
import numpy as np
from .gestures import length, palm, seal
from .paths import WIDTH, HEIGHT


class CrowSearch:
    """Recent geometry guides where to look. Only this frame can supply a match."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.center=None
        self.seen=-1000
        self.anchor=None
        self.angle=0
        self.preferred=None
        self.success=-1000
        self.retry=False

    def follow(self,hands,ms):
        if ms-self.seen>420:
            self.center=None
        if ms-self.success>240:
            self.preferred=None
        if len(hands)!=2:
            return
        a,b=hands
        scale=(palm(a)+palm(b))*.5
        wrists=length(a[0]-b[0])/scale
        if not .35<wrists<6. or min(palm(a),palm(b))<scale*.55:
            return
        # Index knuckles move less than tips during the approach.
        self.center=(a[5]+b[5]+a[0]+b[0])*.25
        self.center[1]=(a[5,1]+b[5,1])*.5
        self.seen=ms

    def choose(self,ms):
        if self.preferred is not None and ms-self.success<=240:
            return self.preferred
        angle=self.angle
        self.angle=(angle+1)%4
        return angle

    def outcome(self,view,ms,matched):
        if matched:
            self.preferred=view
            self.success=ms
            self.retry=True
        elif self.preferred is not None and self.retry:
            self.retry=False
        else:
            self.preferred=None

    def track(self,small,hands,ms,checks=None):
        """Re-measure two previously visible hands during short detector merges.
        Both palms and both index fingers must track in the *current* image.
        Never seed a pair from one hand or renew its lifetime from flow.
        """
        if len(hands)==2:
            a,b=hands
            scale=(palm(a)+palm(b))*.5
            self.anchor=None
            # The Portal pointer rule rejects many valid curled Crow hands.
            # Store an approach only. Both tracked hands must still pass seal().
            if (length(a[8]-b[8])<4.5*scale and
                    .4*scale<length(a[0]-b[0])<5.5*scale and
                    all(h[5,1]-h[8,1]>.39*palm(h) for h in hands)):
                self.seed(small,hands,ms)
                if checks is not None:
                    checks.append("pair_seed")
            return None
        if self.anchor is None:
            return None
        origin,last,gray,previous=self.anchor
        if ms-origin>720 or ms-last>210 or ms<=last:
            self.anchor=None
            return None
        if len(hands)!=1:
            return None
        hand=hands[0]
        if hand[5,1]-hand[8,1]<.39*palm(hand):
            return None
        if checks is not None:
            checks.append("flow_try")
        current=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
        pts=previous.reshape(-1,2)
        opts=dict(winSize=(17,17),maxLevel=2)
        xy,ok,err=cv2.calcOpticalFlowPyrLK(gray,current,pts,None,**opts)
        back,rev,_=cv2.calcOpticalFlowPyrLK(current,gray,xy,None,**opts)
        good=((ok.ravel()>0)&(rev.ravel()>0)&(err.ravel()<27)&
              (np.linalg.norm(back-pts,axis=1)<2.5)).reshape(2,21)
        if not np.isfinite(xy).all():
            return None
        moved=xy.reshape(2,21,2)
        tracked=moved*2
        tracked[:,:,0]=WIDTH-tracked[:,:,0]
        for i,h in enumerate(tracked):
            if (good[i,[0,5,9,13,17]].sum()<3 or good[i,6:9].sum()<2 or
                    not good[i,8] or not good[i,0] or
                    not .72<palm(h)/(2*palm(previous[i]))<1.32):
                if checks is not None:
                    checks.append("flow_unstable")
                return None
        a,b=tracked
        scale=(palm(a)+palm(b))*.5
        if (length(a[0]-b[0])<.38*scale or length(a[9]-b[9])<.24*scale or
                min(length(h[8]-hand[8]) for h in tracked)>.46*scale or
                min(length(h[0]-hand[0]) for h in tracked)>.85*scale):
            if checks is not None:
                checks.append("flow_distinct")
            return None
        self.anchor=(origin,ms,current,moved)
        if checks is not None:
            checks.append("flow_tracked")
        if seal(a,b,WIDTH,HEIGHT):
            if checks is not None:
                checks.append("flow_valid")
            return [a,b]
        return None

    def seed(self,small,hands,ms):
        previous=np.array(hands,np.float32)
        previous[:,:,0]=WIDTH-previous[:,:,0]
        self.anchor=(ms,ms,cv2.cvtColor(small,cv2.COLOR_BGR2GRAY),previous*.5)

    def rotated(self,small,hands,angle):
        center=self.center
        if center is None and hands:
            center=np.mean([a[5] for a in hands],axis=0)
        sx,sy=176,107
        if center is not None:
            sx=int(np.clip((WIDTH-center[0])/2-137,0,366))
            sy=int(np.clip(center[1]/2-126,0,107))
        crop=small[sy:sy+253,sx:sx+274]
        mat=cv2.getRotationMatrix2D((137,126),(0,120,30,-90)[angle],.95)
        inverse=cv2.invertAffineTransform(mat)

        def restore(landmarks):
            cropped=[]
            for h in landmarks:
                xy=np.array([(p.x*274,p.y*253,1) for p in h],np.float32)@inverse.T
                xy=(xy+[sx,sy])*2
                xy[:,0]=WIDTH-xy[:,0]
                cropped.append(xy.astype(np.float32))
            return cropped
        return cv2.warpAffine(crop,mat,(274,253)),restore
