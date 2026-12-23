"""Original wing drawings. The shoulder, wrist and tips move at different phases."""
import math
from functools import lru_cache
import cv2
import numpy as np

POSES=12
TILE=192

def draw_bird(dove, phase):
    # Coordinates relative to the breast in a 200x200 square.
    side=TILE*3
    out=np.zeros((side,side,4),np.uint8)
    def pts(points):
        return np.rint((np.array(points)+100)*(side/200)).astype(np.int32)
    def poly(points,color):
        cv2.fillPoly(out,[pts(points)],(*color,255),cv2.LINE_AA)
    def oval(x,y,w,h,degrees,color):
        p=(pts([(x,y)])[0])
        cv2.ellipse(out,tuple(p),(int(w*side/200),int(h*side/200)),degrees,0,360,(*color,255),-1,cv2.LINE_AA)
    mid=(225,232,236) if dove else (20,19,29)
    dark=(140,154,180) if dove else (5,5,11)
    shine=(255,254,248) if dove else (51,52,71)
    ink=(102,117,142) if dove else (3,4,9)
    # Spread, overlapping tail vanes.
    for j in range(-4,5):
        yaw=j*.115
        x=math.sin(yaw)*37-4
        y=math.cos(yaw)*(46-abs(j)*1.2)
        poly([(-3,5),(x-4,y-2),(x,y+1),(x+4,y-1),(3,5)],dark)
        poly([(0,10),(x-2,y-2),(x+2,y-2)],mid)
    for sign in [-1,1]:
        sweep=math.cos(phase+sign*.04)
        bend=math.cos(phase-.72)
        shoulder=np.array([sign*6.,-8.])
        elbow=np.array([sign*(31-5*sweep),-14-16*sweep])
        wrist=np.array([sign*(55-12*sweep**2),-18-32*sweep])
        tip=np.array([sign*(92-32*bend**2),-11-70*bend])
        trailing=wrist+[sign*-12,29-4*sweep]
        poly([shoulder,elbow,wrist,tip,trailing,[sign*6,12]],ink)
        # Individual primaries fan around the wrist. Slight offsets keep gaps readable.
        for j in range(11,-1,-1):
            u=j/12
            root=wrist*(1-u*.60)+elbow*u*.60
            end=(1-u)**2*tip+2*(1-u)*u*(tip+[sign*5,40])+u*u*trailing
            end+=np.array([sign*(-abs(j-3)*.63),j*.18])
            v=end-root
            perp=np.array([-v[1],v[0]])/max(1,np.linalg.norm(v))*sign
            wide=perp*(4.0+1.6*u)
            tip_bias=1.8 if dove else .75
            poly([root-wide,root+v*.6-wide*.8,end-perp*tip_bias,end+v*.025,
                  end+perp*tip_bias,root+v*.64+wide,root+wide],dark if j%3 else ink)
            poly([root-wide*.80,root+v*.73-wide*.5,end,root+v*.66+wide*.6,root+wide*.5],mid)
        for j in range(13,0,-1):
            u=j/14
            root=shoulder*(1-u)+wrist*u
            end=(1-u)*np.array([sign*5,11])+u*trailing+[sign*4,7*math.sin(u*3.14)]
            poly([root-[6,4],root+[6,0],end+[5,-4],end,end+[-5,-4]],mid if j%3 else dark)
        poly([shoulder,elbow,wrist,tip*.36+wrist*.64,wrist+[0,7],
              elbow+[0,11],[sign*7,6]],mid)
        poly([shoulder,elbow,wrist,wrist+[0,3],elbow+[0,3]],shine)
    oval(-1,1,10,21,8,dark)
    oval(1,-5,9,17,9,mid)
    oval(3,-18,8,8,2,mid)
    poly([(6,-22),(19 if not dove else 14,-18),(9,-16)],(211,141,82) if dove else ink)
    oval(6,-20,1.3,1.3,0,ink if dove else (210,114,95))
    oval(6,-20,.5,.5,0,shine)
    poly([(-5,-14),(-8,-6),(-4,3),(-5,-6)],shine)
    return cv2.resize(out,(TILE,TILE),interpolation=cv2.INTER_AREA)

@lru_cache(maxsize=2)
def atlas(dove):
    sheet=[draw_bird(dove,i*math.tau/POSES) for i in range(POSES)]
    feather=np.zeros_like(sheet[0])
    tone=(248,245,224,255) if dove else (14,13,22,255)
    for j in range(28):
        x=24+j*5
        y=int(97+14*math.sin(j*.15))
        w=int(19*math.sin((j+1)/29*math.pi)**.75)
        cv2.line(feather,(x,y),(x+18,y-w),tone,7,cv2.LINE_AA)
        cv2.line(feather,(x,y),(x+18,y+w),tone,6,cv2.LINE_AA)
    cv2.line(feather,(5,96),(60,109),tone,3,cv2.LINE_AA)
    return np.ascontiguousarray(np.vstack(sheet+[feather]))
