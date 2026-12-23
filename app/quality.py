"""Synthetic test signal. Never captures or stores a webcam frame."""
import cv2
import numpy as np

LINES=(1,2,3,4,6,8)


def chart():
    frame=np.full((720,1280,3),(32,25,22),np.uint8)
    def text(value,x,y,scale,color=(246,243,242)):
        cv2.putText(frame,value,(x,y),cv2.FONT_HERSHEY_SIMPLEX,scale,color,1,cv2.LINE_AA)
    text("PHANTOMCAM    /    1280 x 720    /    VIRTUAL CAMERA",58,68,1.0)
    text("Compare at the same display size. Find the thinnest separate lines.",58,114,.72)
    for i,width in enumerate(LINES):
        x=64+192*i
        text(f"{width} px",x+40,173,.65,(185,235,120))
        bar=(36+184*((np.arange(144)//width)%2)).astype(np.uint8)
        frame[190:334,x:x+144]=bar[None,:,None]
        frame[350:494,x:x+144]=bar[:,None,None]
    for i,scale in enumerate((.85,.60,.45,.33)):
        text(f"{i+1}     H M N W    2 4 6 8    Fine detail    PhantomCam",64,550+i*41,scale)
    return frame


def tick(frame,number):
    # A separate alternating marker distinguishes a moving feed from a cached still.
    frame[580:660,1080:1160]=220 if number%2 else 36


def contrast(frame):
    """Minimum of horizontal and vertical luma contrast at each bar width."""
    if frame.shape[:2]!=(720,1280):
        raise ValueError("Expected native 1280 x 720 frames")
    scores={}
    for i,width in enumerate(LINES):
        x=64+192*i
        levels=[]
        for y,axis in ((190,0),(350,1)):
            patch=frame[y+8:y+136,x+8:x+136]
            profile=cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY).mean(axis=axis)
            levels.append(float(profile.std()/92))
        scores[str(width)]=round(min(levels),3)
    return scores


def chart_stats(frame):
    return dict(contrast=contrast(frame),marker=int(frame[598:642,1098:1142].mean()>128))
