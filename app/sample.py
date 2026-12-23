"""A generated mountain landscape and a separate foreground hiker for local rehearsal."""
import numpy as np
import cv2
from .paths import WIDTH as W, HEIGHT as H

def sample():
    rng=np.random.default_rng(121)
    y,x=np.ogrid[:H,:W]
    def grad(colors,heights):
        return np.dstack([np.broadcast_to(np.interp(y,heights,c),(H,W)) for c in np.array(colors).T])
    sky=grad([(70,36,38),(146,80,87),(168,147,234),(162,204,255),(153,103,108)],[0,189,365,493,720])
    glow=np.exp(-((x-872)**2+(y-318)**2)/98520)
    sky+=glow[:,:,None]*[3,32,49]
    sky+=rng.normal(0,1.3,(H,W,1))
    room=sky.clip(0,255).astype(np.uint8)
    def polygon(img,pts,c):
        cv2.fillPoly(img,[np.asarray(pts,np.int32)],c,cv2.LINE_AA)
    for _ in range(200):
        u,v=rng.integers([0,0],[W,280])
        cv2.circle(room,(int(u),int(v)),int(rng.choice([0,0,0,1])),(219,201,230),-1,cv2.LINE_AA)
    cv2.circle(room,(884,290),124,(196,237,255),-1,cv2.LINE_AA)
    for _ in range(80):
        u,v=rng.integers([0,260],[W,425])
        cv2.ellipse(room,(int(u),int(v)),(int(rng.integers(18,116)),1),-1,0,360,(179,178,254),-1)
    for floor,amp,hue in [(430,150,(144,111,159)),(460,130,(122,83,121)),(490,100,(105,66,80)),(523,112,(72,48,56))]:
        z=np.arange(W)
        ridge=floor-amp*np.abs((z-720)/720)
        for gap,power in ((200,79),(71,43),(12,16),(3,7)):
            ridge+=np.interp(z,np.arange(0,W+gap,gap),rng.uniform(-power,power,len(np.arange(0,W+gap,gap))))
        polygon(room,[(0,H),*zip(z,ridge),(W,H)],hue)
    room[510:]=room[300:510][::-1].copy()
    for j in range(510,H):
        room[j]=np.roll(room[j],int(rng.normal(0,11)),axis=0)
        if rng.random()>.52:
            u=int(875+rng.normal(0,44))
            cv2.line(room,(u-12,j),(u+54,j),(194,225,255),1)
    for i in range(2):
        col=(71,45,50) if i==0 else (45,30,31)
        for u in range(-30,W+30,7):
            edge=abs(u-660)/660
            v=int(679+71*i-130*edge+24*np.sin(u/65+i))
            h=int(rng.uniform(24,184)*edge**2+14)
            cv2.line(room,(u,v-h),(u,H),col,5)
            for k in range(9):
                q=v-h+int(h*.084*k)
                r=int((k+3)*h*.014)
                polygon(room,[(u,q),(u-r,q+h//4),(u,q+h//5),(u+r,q+h//4)],col)
    # A hooded trail walker facing the sunset.
    mask=np.zeros((H,W),np.uint8)
    src=room.copy()
    def fill(pts,c):
        polygon(src,pts,c)
        polygon(mask,pts,255)
    def ellipse(p,d,angle,c):
        cv2.ellipse(src,p,d,angle,0,360,c,-1,cv2.LINE_AA)
        cv2.ellipse(mask,p,d,angle,0,360,255,-1,cv2.LINE_AA)
    fill([(370,H),(409,484),(437,445),(544,404),(618,373),(735,396),(851,442),(878,482),(922,H)],(40,27,27))
    ellipse((643,287),(107,147),-9,(46,34,33))
    ellipse((651,245),(99,120),-13,(77,56,72))
    ellipse((641,248),(100,114),-12,(57,40,46))
    fill([(709,170),(736,194),(751,236),(754,288),(743,272)],(131,136,219))
    fill([(542,261),(569,193),(637,153),(581,229),(571,315),(614,359)],(66,45,56))
    fill([(538,292),(601,349),(707,381),(764,333),(784,397),(740,465),(594,470),(493,419)],(44,59,152))
    fill([(518,339),(552,384),(661,427),(738,406),(777,366),(768,420),(740,453),(597,474),(487,407)],(43,37,94))
    fill([(555,361),(632,387),(728,381),(678,412)],(68,98,220))
    fill([(746,454),(777,400),(865,446),(882,494),(842,461)],(78,108,186))
    fill([(796,437),(850,467),(876,548),(845,521),(782,683),(759,490)],(61,44,52))
    fill([(497,428),(450,449),(414,527),(459,509),(482,645),(547,487)],(56,39,49))
    fill([(467,720),(485,509),(521,459),(588,438),(709,439),(786,476),(812,720)],(32,22,22))
    fill([(491,720),(507,523),(552,479),(659,453),(738,476),(775,514),(797,720)],(63,44,45))
    fill([(492,720),(526,544),(558,493),(681,465),(755,485),(780,590),(723,523),(549,556),(540,720)],(74,55,62))
    fill([(517,720),(546,589),(576,567),(731,568),(763,602),(778,720)],(44,31,34))
    fill([(635,590),(666,590),(666,627),(650,637),(635,627)],(82,96,177))
    fill([(810,459),(863,469),(888,561),(873,489)],(92,129,213))
    return src,room,cv2.GaussianBlur(mask,(7,7),1.2).astype('f')/255
