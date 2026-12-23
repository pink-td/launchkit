"""Lit object textures. All geometry is local; the stage supplies camera and cast shadow."""
import math
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageFilter

S = 1160
PI = math.pi
W, K = "ffffff", "13161c"
STEEL = ["646872","fbfcff","acb1bf","e7e9f0","868b97","414755","e4e6ed","8d949e"]
CREAM = ["fffcf4","eeebe4","d5d2cc"]

def rgb(c):
    return ImageColor.getrgb("#"+c.lstrip("#"))

def mix(a,b,t):
    return "%02x%02x%02x"%tuple(round(x+(y-x)*t) for x,y in zip(rgb(a),rgb(b)))

def dark(c):
    r,g,b=rgb(c)
    return .22*r+.69*g+.09*b<147

def palette(colors):
    # Uniformly spaced stops, interpolated to a material lookup table.
    u=np.linspace(0,len(colors)-1,256)
    r=np.arange(len(colors))
    return [int(v) for tri in zip(*(np.interp(u,r,ch) for ch in zip(*map(rgb,colors)))) for v in tri]

def fill(size,colors,mode='v'):
    w,h=size
    if isinstance(colors,str):
        return Image.new("RGB",size,rgb(colors))
    if mode in ('h','v'):
        data=Image.linear_gradient("L")
        if mode=='h':data=data.transpose(Image.Transpose.ROTATE_90)
        data=data.resize(size)
    else:
        y=np.linspace(-1,1,h,dtype='float32')[:,None]
        x=np.linspace(-1,1,w,dtype='float32')[None,:]
        if mode=='spin':t=(np.arctan2(y,x)/PI+1)*.5
        elif mode=='diag':t=.5+.25*(x+y)
        elif mode=='shine':t=np.sqrt((x+.32)**2+(y+.39)**2)*.58
        else:t=np.sqrt(x*x+y*y)
        data=Image.fromarray((np.clip(t,0,1)*255).astype('uint8'))
    data.putpalette(palette(colors))
    return data.convert('RGB')

@lru_cache(16)
def font(f,n):
    root=Path(os.getenv('ZOD_FONTS','C:/Windows/Fonts'))
    for p in [str(root/f),'DejaVuSans-Bold.ttf','Arial.ttf']:
        try:return ImageFont.truetype(p,n)
        except OSError:pass
    return ImageFont.load_default()

class Studio:
    def __init__(self,a,b):
        self.im=Image.new('RGBA',(S,S))
        self.d=ImageDraw.Draw(self.im)
        self.a=a
        self.b=b
        self.light=mix(a,W,.48)
        self.deep=mix(a,'10152b',.53)
        self.ink=W if dark(a) else K

    def plate(self,xy,r,c,mode='v',shadow=0,holes=()):
        x,y,X,Y=map(round,xy)
        size=X-x+1,Y-y+1
        m=Image.new('L',size)
        d=ImageDraw.Draw(m)
        if r<0:d.ellipse((0,0,X-x,Y-y),255)
        else:d.rounded_rectangle((0,0,X-x,Y-y),round(r),255)
        for i,j,radius in holes:
            d.ellipse((i-x-radius,j-y-radius,i-x+radius,j-y+radius),fill=0)
        if shadow:
            pad=shadow*3
            alpha=Image.new('L',(size[0]+2*pad,size[1]+2*pad))
            alpha.paste(m,(pad,pad))
            alpha=alpha.filter(ImageFilter.GaussianBlur(shadow)).point(lambda v:v*.39)
            shade=Image.new('RGBA',alpha.size,(6,10,20))
            shade.putalpha(alpha)
            self.im.alpha_composite(shade,(x-pad,y-pad+shadow))
        self.im.paste(fill(size,c,mode),(x,y),m)
    def poly(self,points,c,mode='v'):
        x,y=min(i for i,j in points),min(j for i,j in points)
        X,Y=max(i for i,j in points),max(j for i,j in points)
        m=Image.new('L',(X-x+1,Y-y+1))
        ImageDraw.Draw(m).polygon([(i-x,j-y) for i,j in points],fill=255)
        self.im.paste(fill(m.size,c,mode),(x,y),m)
    def line(self,pts,c,w=2):
        self.d.line(pts,'#'+c,width=w,joint='curve')
    def disc(self,x,y,r,c,mode='rad',shadow=0):
        self.plate((x-r,y-r,x+r,y+r),-1,c,mode,shadow)
    def arc(self,x,y,r,start,end,c,w):
        self.d.arc((x-r,y-r,x+r,y+r),start,end,'#'+c,w)
    def ticks(self,x,y,r,n,size,color,width=3,begin=0,extent=360):
        for i in range(n):
            a=math.radians(begin+i*extent/n)
            l=size*(1.65 if i%5==0 else 1)
            self.line([(x+k*math.cos(a),y+k*math.sin(a)) for k in (r-l,r)],color,width)

    def keycap(self,label):
        p=self.plate
        p((64,137,1096,1080),169,['272632','6d6b70','35363a','23232b'],'h')
        p((64,122,1096,1057),168,[self.deep,self.a,self.light,self.a,self.deep],'h')
        p((71,113,1089,1020),160,[self.light,self.a,self.deep])
        p((90,96,1070,963),157,[self.light,self.a,self.deep],'diag')
        p((128,80,1032,899),137,[mix(self.a,W,.79),self.light,self.a,mix(self.a,K,.19)])
        p((135,87,1025,891),131,[self.light,self.a,mix(self.a,W,.16)],'shine')
        p((153,104,1007,866),118,[mix(self.a,'141729',.08),self.a,mix(self.a,W,.26)],'shine')
        p((453,773,707,792),9,[self.deep,self.light])
        p((455,775,705,786),5,[self.a,self.light])
        txt=label.strip()
        if not txt or txt=='-':txt='↵'
        f='seguibl.ttf' if txt.isascii() else ('seguisym.ttf' if txt=='↵' else 'Noto Sans SC Bold (TrueType).otf')
        base=font(f,240)
        size=min(428,int(240*725/max(1,base.getlength(txt))))
        t=font(f,max(5,size))
        l,u,r,b=t.getbbox(txt)
        xy=(580-(l+r)/2,460-(u+b)/2)
        self.d.text((xy[0],xy[1]+5),txt,font=t,fill='#'+self.light)
        self.d.text(xy,txt,font=t,fill='#'+self.ink)

    def folder(self):
        p=self.plate
        p((44,149,524,406),64,[self.light,self.a,self.deep])
        p((44,225,1116,1010),65,[self.a,self.deep])
        self.poly([(450,149),(486,149),(562,226),(450,226)],self.light)
        p((95,254,1065,868),35,['9599a4','c6cbd6'])
        p((110,251,1050,891),32,[W,'c6cbd6'])
        p((120,281,1040,892),26,['dedfe1',W,'8e8b92'],shadow=12)
        p((100,312,1060,983),35,[W,'737a87'],shadow=9)
        for y in (348,362,376):p((153,y,551,y+5),2,'c0c7cd')
        p((44,403,1116,1010),64,[self.light,self.deep],shadow=21)
        p((48,412,1112,1006),60,[self.light,self.a,self.deep],'diag')
        p((53,425,1107,989),55,[self.light,self.a,mix(self.a,K,.11)])
        p((82,925,1078,934),4,[self.deep,self.light])
        p((840,475,1049,542),24,[self.deep,self.light])
        p((844,479,1045,536),21,[W,'ece9df'])
        for x in range(865,1020,15):
            self.line((x,494,x,518),K,3+(x%7))
        for i in range(3):p((122+i*32,200,142+i*32,211),5,self.deep)

    def document(self):
        p=self.plate
        p((207,50,966,1110),40,[self.a,self.deep])
        p((189,69,947,1104),38,[W,'b8bcca'])
        p((176,90,926,1090),38,[W,'caccd1'],shadow=9)
        p((157,113,902,1080),36,CREAM,'diag',shadow=11)
        p((171,115,861,128),6,W)
        p((217,181,498,214),13,self.a)
        p((217,243,587,267),10,'434953')
        p((217,287,422,309),10,'434953')
        p((665,188,837,340),33,self.deep)
        self.disc(736,246,34,self.light)
        self.poly([(665,307),(705,263),(745,299),(782,246),(837,302),(828,325),(811,336),(682,336)],self.a)
        for i in range(12):
            y=413+i*43
            if i in (4,9):continue
            l=610 if i%5!=3 else 291
            if i in (1,7):
                p((203,y-9,679,y+25),8,self.light)
            p((217,y,217+l,y+14),7,'545969' if i%5==0 else '8c9199')
        p((209,973,853,978),2,'a2a3a6')
        p((711,1008,847,1025),8,self.a)
        for i in range(3):self.disc(222+34*i,1016,9,'747789')

    def pencil(self):
        p=self.plate
        p((19,497,208,663),33,['9f462e','f7a598','e47e65','ab4237'])
        p((135,491,291,669),4,STEEL)
        for x in (147,155,163,265,273,281):
            p((x,490,x+5,670),3,['565869','dee4ee','53576a'])
        self.poly([(786,493),(874,493),(1125,575),(1125,585),(874,667),(786,667)],['a56842','fad4a2','ebc18d','b67140'])
        for i in range(23):
            y=497+i*7
            self.line((836,y,1076-abs(y-580)*2,580+(y-580)*.22),'ca9465',1)
        self.poly([(287,493),(849,493),(877,531),(287,531)],self.light)
        self.poly([(287,531),(877,531),(900,580),(877,630),(287,630)],[mix(self.a,W,.25),self.a])
        self.poly([(287,630),(877,630),(849,667),(287,667)],[self.a,self.deep])
        self.poly([(1051,551),(1133,577),(1133,583),(1051,608)],['555463',K,'333445'])
        p((306,493,318,667),0,STEEL)
        for i in range(5):self.line((351+i*18,593,366+i*18,563),self.ink,6)

    def lens(self):
        x=y=580
        d=lambda r,c,mode='rad':self.disc(x,y,r,c,mode)
        d(541,STEEL,'spin')
        d(536,'1d2128')
        self.ticks(x,y,534,240,37,'656976',6)
        d(502,['181c26','40414a','16181f','454855','14171e'],'spin')
        d(492,['2e3035','464856','080911','14161f','323541'],'spin')
        d(467,'171a21')
        self.ticks(x,y,460,160,18,'7c7d83',3)
        d(421,STEEL,'spin')
        d(415,['12151c','373d4a','151621','2e333d','101116'],'spin')
        d(401,'080a15')
        self.arc(x,y,437,220,285,self.a,10)
        self.disc(x,140,13,self.light)
        d(382,[K,self.deep,'20243b','0d1018','070914'],'shine')
        d(352,[self.deep,'222738','0c0e15','363d4a','16151d'])
        for i in range(8):
            a=PI*i/4
            points=[(round(x+r*math.cos(a+b)),round(y+r*math.sin(a+b))) for r,b in [(322,0),(320,.8),(182,1.21),(128,.68)]]
            self.poly(points,['313545','060915'],'diag')
        d(222,[K,'1a1c36',mix(self.b,K,.58),'05070b'])
        d(172,['181924','04060a','0c0e1b'])
        for r,start,end,col,w in [(374,192,288,self.b,5),(359,204,252,self.light,10),(336,236,262,W,6),(320,47,117,self.a,8),(283,24,97,self.deep,18),(222,123,192,self.b,4),(154,175,230,self.deep,7)]:
            self.arc(x,y,r,start,end,col,w)
        self.disc(428,406,41,[W,self.light,self.b],'shine')
        self.disc(370,493,17,W)
        self.disc(715,709,17,self.a)

    def chip(self):
        p=self.plate
        for i in range(19):
            u=200+41*i
            p((u,62,u+22,1098),9,STEEL,'h')
            p((62,u,1098,u+22),9,STEEL)
        p((115,115,1045,1045),95,['485261','191d25','090d18'])
        p((124,124,1036,1036),86,['8e91a1','404556','292b34'],'diag')
        p((143,143,1017,1017),74,['101623','424755','10131b'],'diag')
        for i in range(16):
            u=245+i*44
            for sign in (-1,1):
                v=580+sign*416
                self.line([(u,v),(u,v-38*sign),(u+18,v-56*sign),(u+18,v-120*sign)],'b8a074',4)
                self.line([(v,u),(v-38*sign,u),(v-56*sign,u+18),(v-120*sign,u+18)],'b8a074',4)
        p((234,234,926,926),66,STEEL,'spin')
        p((252,252,908,908),55,['0c121b','242834','10121c'],'diag')
        p((279,279,881,881),42,[self.deep,self.a,self.b],'diag')
        for i in range(7):
            for j in range(7):
                x,y=296+82*i,296+82*j
                p((x,y,x+74,y+74),5,mix(self.a,self.deep,((i+j*4)**2%17)/18))
                for h in range(4):
                    self.line((x+9,y+11+h*15,x+59,y+11+h*15),self.light,2)
        p((433,433,727,727),25,STEEL,'diag',shadow=9)
        p((446,446,714,714),20,['0a0d11','3d4555','1b1d24'],'diag')
        for i in range(3):
            self.poly([(493+46*i,633),(545+46*i,528),(578+46*i,528),(526+46*i,633)],self.a)
        self.disc(188,188,22,K);self.disc(188,188,13,self.a)

    def terminal(self):
        p=self.plate
        p((267,865,893,1034),47,['2b292b','a5a6a1'])
        p((136,68,1024,962),110,['aba7a1','656665','323437'])
        p((129,53,1031,935),101,CREAM,'diag')
        p((145,63,1015,915),96,CREAM)
        p((195,115,965,723),92,['868980','56585a','f4f4ea'])
        p((218,137,942,689),89,['111219','4e5052'])
        p((229,148,931,679),92,['202529','101319','080a11'],'shine')
        p((243,155,915,665),94,['33404a','14181b','091016'],'shine')
        for i in range(83):
            y=211+i*5;self.line((277,y,883,y),'151c1d',1)
        self.line([(326,300),(436,406),(326,512)],self.a,37)
        p((475,480,648,516),6,self.a)
        self.arc(366,283,113,181,271,'687177',7)
        p((525,812,935,833),10,['100f18','585958'])
        self.disc(238,819,29,['282828','979689'])
        self.disc(238,819,20,[W,self.a,self.deep],'shine')
        for i in range(9):p((305+i*16,791,314+i*16,844),4,'70716f')
        p((74,972,1086,1108),44,['b2ada4','787871'])
        p((74,962,1086,1076),44,CREAM)
        for i in range(13):
            x=103+74*i
            p((x,982,x+66,1053),10,['7c7b77','534f4d'])
            p((x+3,979,x+63,1036),9,CREAM if i<12 else [self.light,self.a])

    def dial(self):
        x=y=580
        d=lambda r,c,mode='rad':self.disc(x,y,r,c,mode)
        d(542,STEEL,'spin')
        d(526,'32363c')
        d(512,['303138','11161b'],'diag')
        self.ticks(x,y,482,60,41,'bfc3c9',6,135,270)
        self.arc(x,y,398,135,315,self.a,16)
        d(360,'050609')
        d(347,STEEL,'spin')
        self.ticks(x,y,346,210,24,'232429',4)
        d(318,STEEL,'spin')
        d(308,['aeb4bb',W,'8a9097','edeff1','aeb4bb'],'spin')
        for i in range(32):self.arc(x,y,92+i*6,30,142,'acaeb5',1)
        self.line((710,450,788,372),'404349',27)
        self.line((710,450,788,372),self.a,15)
        self.disc(580,992,26,[W,self.a,self.deep],'shine')

    def toggle(self):
        p=self.plate
        p((34,308,1126,852),272,STEEL,'diag')
        p((51,325,1109,835),255,['16181a','7e828a',W])
        p((65,340,1095,820),240,[self.deep,self.a,self.light])
        p((85,365,1075,795),214,[self.a,self.light],'diag')
        self.disc(846,580,223,CREAM,'v',18)
        self.disc(846,570,215,[W,'fcfcfd','d0d1d4'],'shine')
        for i in range(3):p((808+i*35,510,819+i*35,630),5,['ceccd0','edece9'])
        self.line([(263,585),(335,656),(472,515)],self.ink,31)

    def cube(self):
        self.poly([(580,28),(1072,284),(580,553),(88,284)],[self.light,self.a,self.b],'diag')
        self.poly([(88,284),(580,553),(580,1130),(88,858)],[self.a,self.deep],'diag')
        self.poly([(1072,284),(580,553),(580,1130),(1072,858)],[self.deep,self.b],'diag')
        for i in (1,2):
            for s in (-1,1):
                x=580+s*i*164;y=553-i*90
                self.line([(x,y+574),(x,y),(x-s*492,y-256)],'171b2c',12)
                self.line([(x,y+574),(x,y),(x-s*492,y-256)],self.light,3)
                self.line([(580,553+i*192),(580+s*492,284+i*192)],K,12)
                self.line([(580,558+i*192),(580+s*492,289+i*192)],self.light,3)
        self.line([(88,284),(580,553),(1072,284)],W,6)
        self.line([(580,553),(580,1128)],self.light,5)

    def ticket(self):
        p=self.plate
        holes=[(810,278,50),(810,882,50),(42,580,51),(1118,580,51)]
        p((42,278,1118,882),66,[self.light,self.a,self.deep],'diag',holes=holes)
        for i in range(14):p((805,352+i*34,815,375+i*34),4,self.ink)
        for i in range(43):
            y=352+i*11
            p((876,y,1044,y+2+(i*i%7)),0,self.ink)
        for i in range(6):
            p((145,374+68*i,704-((i*147)%270),402+68*i),11,self.ink)
        p((145,803,704,816),6,self.ink)

    def envelope(self):
        p=self.plate
        p((56,240,1104,947),67,[self.deep,self.a,self.light])
        self.poly([(89,921),(578,485),(1071,921)],[self.a,self.light])
        self.poly([(78,288),(1082,288),(624,707),(549,707)],self.deep)
        self.poly([(78,277),(1082,277),(612,675),(548,675)],[self.light,self.a])
        p((78,240,1082,297),26,self.light)
        self.disc(580,605,124,['454141','211d1b'],'diag',12)
        self.disc(580,597,118,[self.b,mix(self.b,K,.33)],'shine')
        self.disc(580,597,103,[mix(self.b,K,.4),self.b],'diag')
        self.line([(521,595),(568,642),(646,555)],W if dark(self.b) else K,15)

def model(kind:str,accent:str,secondary:str,label:str='')->Image.Image:
    s=Studio(accent.lstrip('#'),secondary.lstrip('#'))
    if kind=='keycap':s.keycap(label)
    else:
        names=('folder','document','lens','chip','pencil','terminal','dial','toggle','cube','ticket','envelope')
        getattr(s,kind if kind in names else 'cube')()
    x,y,X,Y=s.im.getbbox()
    result=s.im.crop((max(x-6,0),max(y-6,0),min(X+6,S),min(Y+6,S)))
    # A fine, stable micrograin keeps the material attached to the object.
    data=np.asarray(result).copy()
    noise=np.random.default_rng(117).normal(0,1.75,(*data.shape[:2],1)).astype(np.int16)
    data[:,:,:3]=np.clip(data[:,:,:3]+noise,0,255)
    return Image.fromarray(data)

