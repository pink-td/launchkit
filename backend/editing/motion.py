"""A layered 2.5D stage. Camera poses, cut edges and music cues use one clock."""
from stage import *
import re
F='ffffff';INK='090c1d'
def rect(x,y,w,h,c,a=1,r=34,rot=0):draw(blank,x,y,w,h,a,c,8,rot,phase=r)
def stroke(x,y,X,Y,w,c,a=1):rect((x+X)/2,(y+Y)/2,hypot(X-x,Y-y)+w,w,c,a,w*.5,atan2(Y-y,X-x))
def disc(x,y,d,c,a=1):rect(x,y,d,d,c,a,d/2)
def panel(tx,x,y,w,h,pose,r,a=1):
    rot,yaw,pitch=pose
    dot(x+16,y+64,w*1.62,h*1.51,'000118',.56*a)
    for i in [14,10,6,3]:
        draw(blank,x-i*sin(yaw),y+i*.72,w+12,h+12,a,'65709b',14,*pose,phase=r+7)
    draw(blank,x,y,w+10,h+10,a,'a9beeb',14,*pose,phase=r+5)
    draw(tx,x,y,w,h,a,F,13,*pose,phase=r)
@functools.lru_cache(1)
def cursor():
    im=Image.new('RGBA',(242,300))
    p=[(18,17),(212,174),(128,176),(175,264),(126,286),(81,193),(20,253)]
    dr=ImageDraw.Draw(im);dr.line(p+[p[0]],fill='white',width=24,joint='curve');dr.polygon(p,fill='#181729')
    return make(im)
def pointer(x,y,u,t):
    s=1.22-.33*flash(u,t,.026);d=u-t
    if 0<d<.17:disc(x,y,1800*d,'3158fb',.29*(1-d/.17))
    draw(cursor(),x+31*s,y+37*s,73*s,91*s,1,F,4,-.1)
class Director:
    def __init__(self,job,assets,line,lines):
        self.p=job['plan'];self.ss=self.p['shots'];self.job=job
        self.D=job['request']['seconds'];self.cn=job['request']['language']=='中文'
        self.name=job['repo']['name']; self.assets=assets;self.l=line;self.lines=lines
        self.a,self.hot,self.sky={'ultra':('153dde','ff8754',0),'glacier':('1846e0','79ffed',1),'orchid':('8328da','ff914d',0),'citrus':('12546c','e6ff61',1)}[self.p['palette']]
        self.ref={r['name']:r for r in job['repo']['media']}
        self.tag='原理示意' if self.cn else 'Illustration'
    def bg(self,t,b=0):
        U['beat'].value=t;U['white'].value=self.sky
        draw(blank,960,540,1920,1080,1,self.a,12,phase=b)
    def title(self,s,u,y=165,w=1640,n=107,a=1):
        k=E(u,-.022,.165)
        self.l(s,960,y+90*(1-k),n,w,I,a*k,1,pitch=.92*(1-k))
    def word(self,st,x,y,n,w,a=1,rot=0,tilt=0,pitch=0):
        self.l(st,x,y,n,w,self.hot,a,15,'',rot,tilt,pitch)
    def opening(self,u,out):
        k=E(u,-.036,.33);j=E(u,.125,.38);end=P(u,.84,1) if not out else 0
        shift=1180*end
        st=self.p['closing' if out else 'hook']
        self.bg(self.t,.36*(1-k))
        if out:
            self.word(self.name,960,469-78*j,243+252*(1-k),1640,k,tilt=.62*(1-k))
            self.l(st,960,655+118*(1-j),92,1570,I,j)
            self.l("github.com/"+self.job['repo']['repo'],960,883,46,1610,'bbe3ff',E(u,.29,.53),f='m')
        else:
            self.l(self.name,960,211-shift,68,1300,'c3d9ff',k,f='m')
            parts=re.split('[，,。？！]',st,maxsplit=1)
            if len(parts)<2 or not parts[-1].strip():
                parts=[st]
                if self.cn and len(st)>=7 and not st.isascii():
                    cut=min(range(2,len(st)-1),key=lambda i:abs(i-len(st)/2)+8*(st[i-1].isascii() and st[i].isascii()))
                    parts=[st[:cut],st[cut:]]
            self.l(parts[0],960+200*(1-k),541-97*j-shift,171+165*(1-k),1560,I,k,tilt=.48*(1-k))
            if len(parts)==2:self.word(parts[1],960,688+116*(1-j)-shift,199+55*(1-j),1640,j,pitch=.93*(1-j))
            else:
                rect(960,714-shift,337*j,9,self.hot,j,5)
    def capture(self,s,u,i):
        tx=self.assets[s['asset']];m=self.ref[s['asset']]
        target=next((r for r in m['regions'] if r['label']==s['target']),None)
        k=E(u,-.038,.26);push=S(u,.19,.65);tap=s['beats'][0]
        exit=S(u,.81,1.12)
        side=-1 if s['motion']=='slide' else 1
        if target:
            fx=target['x'];fy=target['y']
            w=mix(1550,5230,push)+u*135+exit*480
            h=w*tx.height/tx.width
            x=960-(fx-.5)*w*push+side*740*(1-k)+push*max(-465,min(465,(fx-.5)*1000))
            y=635-(fy-.5)*h*push-115*push+195*(1-k)
            pose=(.059*side*(1-push),-.193*side*(1-push),.063*(1-push))
        else:
            w=1430+251*k+278*push;h=w*tx.height/tx.width
            x=960+712*(1-k);y=706+86*u
            pose=(-.09+.125*u,.36-.5*u,.07)
        if i and self.ss[i-1]['visual']=='capture':
            k=1;x-=side*740*(1-E(u,-.038,.26));x+=400*(1-E(u,0,.22));pose=(-.048*(1-push),.17*(1-push),.03*(1-push))
        panel(tx,x,y,w,h,pose,36*w/1550,k)
        if target and u>.25:
            ax=(fx-.5)*w;ay=(fy-.5)*h
            z=1-ax*sin(pose[1])/1850+ay*sin(pose[2])/1850
            dx=ax*cos(pose[1]);dy=ay*cos(pose[2])
            X=x+(dx*cos(pose[0])-dy*sin(pose[0]))/z
            Y=y+(dx*sin(pose[0])+dy*cos(pose[0]))/z
            glide=S(u,.23,tap)
            pointer(X+420*(1-glide)*(-1 if fx>.5 else 1)+70,Y+369*(1-glide)+24+exit*90,u,tap)
        if u>.31:
            a=E(u,.31,.43)
            rect(960,907,1110,125,INK,.90*a,68)
            self.l(s['headline'],960,907,64,1000,F,a)
    def code(self,s,u,i):
        rows=s['items'];k=E(u,-.04,.19);zoom=S(u,.40,.83)
        h=174+len(rows)*91
        z=.92+.09*k+.085*zoom
        cx=960+680*(1-k);cy=618+125*(1-k)
        self.title(s['headline'],u,159,a=1-S(u,.55,.76))
        cy-=103*zoom
        if s['motion']=='orbit':cx+=58*sin(u*4.)
        elif s['motion']=='rise':cy+=357*(1-k)
        z+=.09*zoom
        dot(cx,cy+60,2600,h*2.12,'000318',.65)
        rect(cx,cy,1600*z+4,h*z+4,'97a9de',.86*k,52)
        rect(cx,cy,1600*z,h*z,'0a1125',k,52)
        for n,c in enumerate(['ff6961','ffbc47','64e09b']):disc(cx+(-727+n*37)*z,cy+(-h/2+63)*z,20*z,c,k)
        self.l(self.name,cx,cy+(-h/2+63)*z,36,1100,'b7cef7',k,f='m')
        target=max(0,len(rows)-2 if len(rows)>2 else len(rows)-1)
        for j,row in enumerate(rows):
            y=cy+(-h/2+171+j*91)*z
            t=clamp((u-.065-j*.26/len(rows))/.21)
            if j==target:
                a=E(u,.49,.69)
                rect(cx,y,1534*z,88*z,'254885',.74*a,16);rect(cx-767*z,y,7,75,self.hot,a,5)
            self.l(str(j+1),cx-715*z,y,41,80,'5c759b',k,f='l')
            if not t:continue
            n=min(60,2250/max(1,len(row)));width=n*.551*z
            for m,ch in enumerate(row[:int(t*len(row))]):
                if ch.isspace():continue
                color='8bd5ff' if ch in '{}.()[]:=,;' else 'ffc37f' if ch in '0123456789"' else 'f1f5ff'
                self.l(ch,cx+(-615*z)+m*width,y,n*z,width*1.23,color,k,f='m')
            if 0<t<1:rect(cx-615*z+int(t*len(row))*width,y,4,58,self.hot)
        if zoom>0:
            self.word(rows[target].strip(),960,904,85,1570,zoom)
        if .41<u<.84:
            q=S(u,.41,.84);rect(cx-741*z+1482*z*q,cy+(-h/2+171+target*91)*z,6,95,self.hot,sin(q*pi))
    def reply(self,s,u,i):
        items=s['items'];a=E(u,0,.21);b=E(u,.24,.42);c=E(u,.5,.68);push=S(u,.59,.96)
        self.title(s['headline'],u,143,a=1-push)
        if s.get('carry') and u<.31:
            self.word(s['carry'].strip(),960,904-513*S(u,0,.27),85,1570,1-S(u,.11,.26))
        x=960;y=610+890*(1-E(u,.10,.32))-80*push
        z=.94+.08*a+.2*push
        dot(x,y+88,2510,1250,'03071a',.6)
        rect(x,y,1410*z,516*z,'f8fbff',a,45)
        rect(x,y-183*z,1398*z,137*z,'e7effb',a,38)
        disc(x-605*z,y-184*z,81*z,self.a,a)
        self.l('AI' if 'AI' in self.name.upper() else self.name[:1].upper(),x-605*z,y-184*z,38*z,69*z,F,a)
        self.l(items[0],x,y-184*z,49*z,1030*z,INK,a)
        self.l(items[1],x,y-8*z+54*(1-b),72*z,1270*z,INK,b)
        if len(items)>2:
            rect(x,y+145*z,1285*z*c,126*z,'def8f1',c,27)
            self.l(items[2],x,y+145*z,56*z,1200*z,'075f57',c)
    def cluster(self,s,u,i):
        items=s['items'];channels=s['visual']=='channels'
        n=len(items);beat=s['beats'];self.title(s['headline'],u,158)
        if channels:
            if s.get('carry') and len(s['carry'])<16:
                self.l(s['carry'],960,945,47,1460,'d4edff',E(u,.38,.63),f='r')
            start=564-71*(n-1)
            for j,st in enumerate(items):
                off=.115+j*.145
                a=E(u,off,off+.19)
                if a==0:continue
                x=960+840*(1-a)+70*sin(2*pi*u+j*.4)
                y=start+142*j
                w=1080
                col=['236dff','1461ea','00aab3','6830c6','ec7145'][j]
                rect(x,y,w,119,F,a,33)
                rect(x-456,y,81,81,col,a,22)
                # Independent geometric message glyphs.
                if j%3==0:
                    for n1 in range(3):stroke(x-471,y-14+14*n1,x-440+(-13 if n1==2 else 0),y-14+14*n1,6,F,a)
                elif j%3==1:
                    rect(x-456,y-2,47,36,F,a,13)
                    for k in range(3):disc(x-468+12*k,y-2,5,col,a)
                else:
                    stroke(x-477,y-12,x-454,y+7,6,F,a);stroke(x-454,y+7,x-435,y-12,6,F,a)
                    stroke(x-476,y+15,x-436,y+15,6,F,a)
                self.l(st,x-27,y,55,747,INK,a)
                stroke(x+411,y,x+424,y+14,7,'0aaa75',a)
                stroke(x+424,y+14,x+452,y-15,7,'0aaa75',a)
        elif s['visual']=='sequence':
            # Type flies on a common axis. Short names become a unified wordmark.
            if max(map(len,items))<=10:
                k=E(u,.67,.89)
                for j,st in enumerate(items):
                    d=.52/max(1,n-1);f=j*d+.04
                    enter=E(u,f-.06,f+.115);leave=S(u,f+d*.52,f+d*1.07) if j<n-1 else 0.
                    a=mix(enter*(1-leave),1,k)
                    x=960+(j-(n-1)/2)*min(518,1610/n)*k
                    y=591-380*leave*(1-k)+358*(1-enter)
                    self.word(st,x,y,243-131*k,1530*(1-k)+k*1490/n,a,pitch=(1-enter)*1.08)
                rect(960,787,1300*k,4,'aacaed',k*.8,2)
            else:
                for j,st in enumerate(items):
                    a=E(u,.055+j*.54/n,.28+j*.54/n)
                    yy=597+(j-(n-1)/2)*149+91*(1-a)
                    self.word(st,960,yy,103,1490,a,tilt=.42*(1-a))
        else:
            w=1550/n
            for j,st in enumerate(items):
                off=.09+.56*j/n
                a=E(u,off,off+.226)
                if not a:continue
                x=960+(j-(n-1)/2)*w
                y=583+337*(1-a)+32*sin(u*4+j*1.9)
                if s['visual']=='trace' and j:
                    stroke(x-w*.71,588,x-w*.28,588,6,self.hot,a)
                rect(x,y,w*.90,255,'c3d6ff',a*.51,49)
                rect(x,y,w*.90-4,251,INK if j<n-1 else F,a,48)
                self.l(st,x,y,89,w*.79,F if j<n-1 else INK,a,pitch=.9*(1-a))
                self.l('0'+str(j+1),x,y-186,32,139,'bfdeff',a,f='m')
    def reveal(self,s,u,i):
        items=s['items'];a=E(u,-.045,.22);b=E(u,.37,.61)
        compare=s['visual']=='compare'
        self.title(s['headline'],u,179)
        if compare:
            self.l(items[0],960,551-123*b,168-80*b,1550,I,a*(1-.39*b),tilt=.41*(1-a))
            rect(960,555,1071*b,3,I,b*.42,1)
            self.word(items[1],960,711+101*(1-b),154,1650,b,pitch=.93*(1-b))
        else:
            self.word(items[0],960,570+175*(1-a)-43*b,260+71*(1-a),1610,a,tilt=.55*(1-a))
            if len(items)>1:self.l(items[1],960,790,73,1470,I,b)
    def frame(self,t):
        self.t=t
        if t<self.ss[0]['start']:return self.opening(t/self.ss[0]['start'],False)
        if t>=self.ss[-1]['end']:return self.opening((t-self.ss[-1]['end'])/(self.D-self.ss[-1]['end']),True)
        i,s=next((i,s) for i,s in enumerate(self.ss) if t<s['end'])
        u=clamp((t-s['start'])/(s['end']-s['start']));v=s['visual']
        self.bg(t,.24*flash(u,0,.07))
        if v in ('sequence','compare','result'):
            box(960,540,1920,1080,'04051a',.62)
            for k in range(4):
                dot(306+530*k+467*sin(t*1.65+k),495+358*cos(t*.86+k),1240,820,self.hot if k==2 else self.a,.15,-.52)
        f={'capture':self.capture,'code':self.code,'reply':self.reply,'sequence':self.cluster,'trace':self.cluster,'channels':self.cluster}.get(v,self.reveal)
        f(s,u,i)
        if v in ['code','reply','channels','compare','capture','result']:
            tag=self.tag
            if v=='capture':tag='页面实拍 · 操作示意' if self.cn else 'Page capture / simulated action'
            rect(198,1022,328,55,INK,.65,28)
            self.l(tag,198,1022,26,294,F,.90)
        tr=s['transition']
        if v=='sequence' and i and self.ss[i-1]['visual']=='sequence' and u<.22:
            rect(960,771,1120*(1-E(u,0,.22)),5,self.hot,.8,2)
        k=S(t,s['end']-.255,s['end'])
        if tr=='match' and k and v not in ('code','capture'):
            dot(960,637,2600*k,1660*k,self.a,.46*k)
        if tr=='flare' and k:dot(1510-910*k,553,3600*k,2230*k,self.hot,.72*k)
        if tr=='whip' and k:
            for a,c in enumerate((self.hot,self.a,INK)):box(-1300+4800*k-460*a,540,1060 if a<2 else 1950,3060,c,1,-.43)

