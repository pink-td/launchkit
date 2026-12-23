"""2.5D stage. The subject pass and the camera pass share the scored clock."""
import sys
from stage import *
from motion import rect,stroke,disc,panel,cursor
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from backend.catalog import THEMES,MATERIALS,LAYOUTS

from choreography import artwork,prop,kinetic,evidence

camera=ctx.program(vertex_shader="""#version 330
out vec2 uv;
void main(){uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(uv*2.-1.,0.,1.);}
""",fragment_shader="""#version 330
uniform sampler2D frameA,frameB;
uniform vec4 view;
uniform float bend,aperture,k;
uniform int cut;
in vec2 uv;out vec4 color;
void main(){
 vec2 p=uv-.5;
 vec2 q=mat2(cos(view.a),sin(view.a),-sin(view.a),cos(view.a))*p;
 q=q/(view.z*(1.+q.x*bend))+.5+view.xy;
 float m=k;
 if(cut==1)m=smoothstep(uv.x*.88,uv.x*.88+.12,k);
 if(cut==2)m=smoothstep(length(p)*1.22,length(p)*1.22+.12,k);
 if(cut==3)q.x+=.18*k*k;
 vec3 x=texture(frameA,q).rgb;
 if(aperture>.00001){
  for(int i=0;i<12;i++){
   float a=float(i)*2.39996;
   x+=texture(frameA,q+vec2(cos(a),sin(a))*aperture*sqrt(float(i)+1.)).rgb;
  } x/=13.;
 }
 if(k>0.){
   vec3 y=texture(frameB,uv).rgb;
   x=mix(x,y,m);
   if(cut==4)x+=.63*sin(3.14159*k);
 }
 color=vec4(x,1.);
}""")
camquad=ctx.vertex_array(camera,[])
camera['frameA']=0;camera['frameB']=1
def buffer():
    tx=ctx.texture((W,H),3);tx.repeat_x=tx.repeat_y=False;tx.filter=gl.LINEAR,gl.LINEAR
    return ctx.framebuffer([tx])
planes=buffer(),buffer()

class Studio:
    def __init__(self,job,assets,line,lines):
        self.p=job['plan'];self.ss=self.p['shots'];self.D=job['request']['seconds']
        self.assets=assets;self.repo=job['repo'];self.name=self.repo['name'];self.l=line
        self.art=artwork(self.p['symbol']) if self.p.get('symbol') else None
        self.meta={a['name']:a for a in self.repo.get('media',[])}
        self.cn=job['request']['language']=='中文'
        theme=self.p['palette'];self.base=list(THEMES).index(theme)*5
        self.paper,self.ink,self.hot,self.fill,_=THEMES[theme].split()
        self.dark=sum(rgb(self.paper))<1.6
        self.card='232327' if self.dark else 'ffffff'
        self.muted='c2c1bf' if self.dark else '5b5959'
        for k,c in [('paper',self.paper),('accent',self.hot),('spill',self.fill)]:U[k].value=rgb(c)
        self.ends=[s['start'] for s in self.ss]+[self.ss[-1]['end'],self.D]
        self.parts=[{**self.ss[0],'start':0,'end':self.ends[0],'transition':'cut','motion':'pull'}]+self.ss+[{**self.ss[-1],'start':self.ends[-2],'end':self.D,'transition':'cut','motion':'still'}]
    def tile(self,x,y,w,h,c=None,a=1,r=38,slant=0):
        dot(x,y+25,w*1.4,h*1.72,'000000',a*(.42 if self.dark else .17))
        draw(blank,x,y,w,h,a,c or self.card,21,slant,phase=r)
    def brand(self,out,u):
        p=self.p;k=E(u,-.08,.37);j=E(u,.025,.39)
        intro=self.p.get('opening','type')
        if intro=='object' and not out and self.art:
            kinetic(self,self.ss[0],u,True)
            return
        if out and self.art:
            prop(self,960,247,313*k,k,-.31*(1-k),.47*(1-k))
            self.l(self.name,960,508+98*(1-k),206,1480,self.ink,k,22)
            self.l(p['closing'],960,730,74,1500,self.hot,j)
            self.l('github.com/'+self.repo['repo'],960,919,38,1440,self.muted,E(u,.18,.46),f='m')
            return
        if out:
            if intro in ('action','contrast'):
                self.l(self.name,960,438+120*(1-k),259,1660,self.hot,k,22,pitch=1.1*(1-k))
                self.l(p['closing'],960,701,83,1490,self.ink,j)
                rect(960,827,j*109,7,self.ink)
                self.l(self.repo['repo'],960,917,44,1340,self.ink,j,f='m')
                return
            self.l(self.name,960,417+88*(1-k),235+115*(1-k),1590,self.ink,k,22,tilt=.51*(1-k))
            self.l(p['closing'],960,651+66*(1-j),85,1510,self.hot,j)
            self.l('github.com/'+self.repo['repo'],960,902,37,1480,self.muted,E(u,.22,.51),f='m')
            return
        title=p['hook'].rstrip('。')
        if intro!='type':
            first=self.ss[0];last=next((s for s in self.ss if s['role']=='peak'),self.ss[-1])
            source=first['items'][0];dest=last['items'][0] if last['visual']=='result' else last['items'][-1]
            if intro=='action':
                if first['visual']!='object':self.l(title,960,230,126,1560,self.ink,k)
                if first['visual']=='object' and self.art:
                    kinetic(self,dict(first,caption='none'),u)
                    self.l(title,960,138,104,1560,self.ink,k)
                elif first['visual']=='wave':self.waveform(first,u)
                elif first['visual']=='gesture':self.interaction(first,u)
                elif first['visual']=='board':self.board(first,u)
                elif first['visual']=='capture':
                    tx=self.assets[first['asset']];w=min(1450,610*tx.width/tx.height)
                    panel(tx,960,651,w,w*tx.height/tx.width,(0,.28*(1-k),0),32,k)
                else:
                    self.tile(960,615,1450,360,self.ink,k,65)
                    self.l(source,960,610,127,1290,self.paper,k,23,phase=E(u,.09,.72))
                    rect(960,739,1100*j,5,self.paper,.46)
                return
            if intro=='contrast':
                self.l(title,960,253,123,1650,self.ink,k)
                self.change(dict(visual='compare',beats=[.1,.57],items=[source,dest],layout='split'),u)
                return
            self.l(self.name,960,183,53,1440,self.ink,k)
            self.l(dest,960,494+125*(1-k),215,1600,self.hot,k,22,pitch=.72*(1-k))
            self.l(title,960,761,95,1520,self.ink,E(u,.12,.48))
            return
        import re
        parts=re.split('[，。！？,!?]| — ',title,1)
        if len(parts)==1 and len(title)>=9:
            splits=[i for i,c in enumerate(title) if c==' ' or i and not (c.isascii() and title[i-1].isascii())]
            if splits:
                i=min(splits,key=lambda h:abs(h-.5*len(title)));parts=[title[:i],title[i:]]
        if len(parts)==2 and not all(x.strip() for x in parts):parts=[title]
        self.l(self.name,960,201,54,1400,self.muted,k,f='m')
        self.l(parts[0],960,511+(1-k)*89-(65 if len(parts)>1 else 0),182,1590,self.ink,k,pitch=(1-k)*.87)
        if len(parts)>1:self.l(parts[1].strip(),960,681+94*(1-j),204,1660,self.hot,j,22,tilt=.53*(1-j))
        else:rect(960,720,j*340,12,self.hot)
    def console(self,s,u):
        a=E(u,-.04,.25);x=960+80*(1-a);y=626
        self.tile(x,y,1470,596,'151618',a,48)
        for k,c in enumerate(['f26965','f7c357','57c487']):disc(x-660+38*k,390,20,c,a)
        self.l(self.name,x,389,37,890,'dadada',a,f='m')
        rows=[row for item in s['items'] for row in item.splitlines() if row.strip()];h=min(104,422/len(rows))
        for i,val in enumerate(rows):
            t=s['beats'][min(i,len(s['beats'])-1)];t=t if len(rows)==len(s['items']) else .13+.54*i/max(len(rows)-1,1)
            p=E(u,t-.11,t+.12)
            yy=644+(i-(len(rows)-1)/2)*h
            self.l('›' if s['visual']=='terminal' and not i else str(i+1).zfill(2),x-630,yy,44,92,'909393',p,f='m')
            self.l(val,x+32,yy,min(65,h*.69),1175,'ffffff' if i+1<len(rows) else '8cf7b9',p,23,'m',phase=p)
            if i==len(rows)-1:rect(x+31,yy+h*.46,p*870,4,'8cf7b9',p*.54)
    def board(self,s,u):
        vals=s['items'];n=min(4,len(vals)-1);h=147;moment=s['beats'][-1]
        for i,val in enumerate([vals[0]]+vals[2:]):
            y=611+(i-(n-1)*.5)*h;k=E(u,i*.05-.05,.18+i*.05);x=960+(1-k)*151
            win=E(u,moment-.06,moment+.09) if not i else 0
            self.tile(x,y,1390+win*62,124,self.hot if win>.42 else self.card,k,24)
            col=self.paper if win>.42 else self.ink
            self.l(str(i+1).zfill(2),x-575,y,40,92,col,k*.74,f='m')
            self.l(val,x,y-win*34,58,905,col,k*(1-win))
            if not i:self.l(vals[1],x,y+40*(1-win),62,923,col,win)
            disc(x+564,y,49,col,k)
            disc(x+564,y,37,self.hot if win>.42 else self.card,k)
            if win>.4:
                stroke(x+552,y,x+561,y+8,5,col);stroke(x+561,y+8,x+577,y-9,5,col)
    def interaction(self,s,u):
        mode=s['gesture'];a,b,*label=s['items'];tick=s['beats'][-1]
        y=568;touch=flash(u,tick,.031);enter=E(u,-.07,.18)
        move=S(u,.12,tick);won=E(u,tick,tick+.17)
        def hand(x,y,alpha):
            z=1-.17*touch
            disc(x,y,184*touch,self.hot,.24*alpha)
            draw(cursor(),x+32*z,y+41*z,79*z,99*z,alpha,'ffffff',4,-.11)
        if mode=='drag':
            self.tile(1310,y,822,421,self.card,enter,67)
            for n in range(21):
                for sign in (-1,1):rect(990+n*32,y+sign*161,15,3,self.muted,enter*.55)
            self.l(label[0] if label else self.name,1310,y,58,635,self.muted,1-won)
            x=456+854*move;yy=y-sin(move*pi)*122
            self.tile(x,yy,606+155*won,204+72*won,self.ink,enter,42)
            self.l(a,x,yy,74,535,self.paper,1-won)
            self.l(b,x,yy,81,695,self.paper,won)
            hand(x+55,yy+43+157*won,enter*(1-won))
            return
        if mode=='keys':
            keys=a.split('+')[:4]
            for i,v in enumerate(keys):
                x=960+(i-(len(keys)-1)/2)*min(431,1460/len(keys));y1=y+27*flash(u,tick-.085*(len(keys)-i-1),.053)-105
                rect(x,y1+22,335,240,self.muted,1,42)
                self.tile(x,y1,335,240,self.card,enter,42)
                self.l(v,x,y1,83,270,self.ink,enter)
            self.l(b,960,770+66*(1-won),101,1600,self.hot,won)
            return
        self.tile(960,y,1410,447,self.card,enter,64)
        if mode=='select':
            rect(960,y-57,1110*move,128,self.hot,.19,24)
            self.l(a,960,y-57,99,1090,self.ink)
            self.l(b,960,y+101,76,1260,self.hot if not self.dark else self.ink,won)
            hand(452+1020*move,y-25,enter*(1-won))
        else:
            self.l(a,960,y-87-18*won,77,1190,self.ink,1-won)
            self.l(b,960,y-87+56*(1-won),83,1230,self.ink,won)
            if mode=='toggle':
                rect(960,y+87,265,129,self.muted,enter,66)
                rect(960,y+87,265,129,self.hot,won,66)
                disc(893+134*won,y+87,102,self.paper)
            else:
                rect(960,y+87,510-44*touch,130-10*touch,self.ink,1,68)
                text0=label[0] if label else ('确认' if self.cn else 'Confirm')
                self.l(text0,960,y+87,59,414,self.paper,1-won)
                stroke(927,y+89,948,y+109,10,self.paper,won)
                stroke(948,y+109,993,y+62,10,self.paper,won)
            hand(1460-460*move,y+109+252*(1-move),enter*(1-won))
    def waveform(self,s,u):
        t=s['beats'][-1];j=S(u,t-.14,t+.08);y=492+40*j
        for i in range(87):
            x=i/86;f=sin(x*pi)**1.3;w=(.59+.39*sin(19*x+self.t*4))*abs(sin(x*54-9*self.t)+.45*cos(102*x+self.t*8))
            h=13+f*(275*w*(1-j)+28*j)
            rect(960+(x-.5)*1380,y,10,h,self.hot if x<u*1.74 else self.ink,.96,5)
        self.l(s['items'][0],960,766-114*j,87,1610,self.ink,1-j,23,phase=E(u,0,t))
        if len(s['items'])>1:self.l(s['items'][-1],960,726+66*(1-j),106,1620,self.ink,j,22)
    def change(self,s,u):
        items=s['items'];j=S(u,s['beats'][-1]-.17,s['beats'][-1]+.04)
        if s['visual']=='transform':
            a=E(u,-.04,.17)
            self.l(items[0],960-180*j,558-98*j,151-39*j,1550,self.ink,a*(1-S(j,0,.48)),tilt=j*.66)
            rect(960,696-65*j,105+1110*sin(j*pi),12,self.hot,a,6)
            self.l(items[1],960+182*(1-j),505+98*(1-j),169,1550,self.hot,S(j,.45,1),22,tilt=-(1-j)*.63)
            if len(items)>2:self.l(items[2],960,806,63,1480,self.ink,j)
            return
        vertical=s['layout'] in ('stack','column','ledger','steps') or s['visual']=='reply' or any(len(x)>18 for x in items[:2])
        for i,val in enumerate(items[:2]):
            a=E(u,-.03,.22) if not i else E(u,s['beats'][-1]-.14,s['beats'][-1]+.025)
            if vertical:x,y,w,h=960+(i-.5)*203,483+i*259,1320,207
            else:x,y,w,h=549+822*i,591,742,435
            x+=(1-a)*(1 if i else -1)*190
            if self.art:
                if i:
                    if vertical:rect(960,607,1104*a,5,self.hot,a,2)
                    else:rect(960,546,5,360*a,self.hot,a,2)
                self.l(val,x,y-48+48*(1-a),119,w-135,self.hot if i else self.ink,a,22 if i else 1,pitch=.63*(1-a))
                continue
            self.tile(x,y,w,h,self.ink if i else self.card,a,48)
            self.l(val,x,y,88 if vertical else 103,w-110,self.paper if i else self.ink,a)
        if len(items)>2:self.l(items[-1],960,930,54,1540,self.hot,j)
    def cluster(self,s,u):
        items=s['items'];n=len(items);layout=s['layout']
        for i,val in enumerate(items):
            f=i-(n-1)/2;t=s['beats'][min(i,len(s['beats'])-1)]
            k=E(u,t-.15,t+.056);theta=f*min(.64,2.7/n)
            x=960+f*1580/n;y=597;w=1480/n;h=264
            if layout in ('stack','ledger','column','steps','cascade','shelf','fold'):
                w=1080 if layout!='column' else 750;h=min(155,583/n);y+=f*(h+18)
                x=960+f*{'steps':150,'cascade':100,'fold':-105,'shelf':54,'ledger':-40}.get(layout,0)
            elif layout in ('mosaic','gallery','duet','split') and n>=3:
                x=960+((i%2)-.5)*796 if i<n-1 or n%2==0 else 960
                y=601+(i//2-(ceil(n/2)-1)/2)*614/ceil(n/2);w=740;h=545/ceil(n/2)
            elif layout in ('orbit','radial','perspective','ribbon'):
                y+=(-1 if layout=='orbit' else 1)*(cos(theta)-.8)*418;h=224
                if layout=='perspective':h+=95*cos(theta)
            elif layout in ('dock','strip','focus','panorama'):h={'dock':160,'strip':95,'focus':368,'panorama':442}[layout]
            y+=105*(1-k)
            invert=i==n-1
            if self.art:
                self.l(val,x,y-36,min(131,h*.69),w*.89,self.hot if invert else self.ink,k,22 if invert else 1,tilt=.49*(1-k))
                if s['visual']=='trace':
                    rect(x,y-36+min(91,h*.45),min(351,w*.71)*k,7,self.hot,k,4)
                continue
            self.tile(x,y,w,h,self.ink if invert else self.card,k,min(49,h*.31))
            self.l(val,x,y,min(82,h*.46),w*.86,self.paper if invert else self.ink,k)
            if s['visual']=='trace' and h>=220:self.l(f'{i+1:02}',x,y-h*.35,31,w*.65,self.paper if invert else self.hot,k,f='m')
    def subject(self,s,u,i):
        v=s['visual'];k=E(u,-.04,.22);a=s['items'];single=v in ('type','result')
        if v=='capture':return evidence(self,s,u,i)
        if v=='object':return kinetic(self,s,u)
        caption=s.get('caption','title')
        if s.get('formation','off')!='off' and self.art:
            kinetic(self,s,u,backdrop=True)
        if single:
            t=s['beats'][0];j=E(u,t-.18,t+.073)
            if caption!='none':self.l(s['headline'],960,234+52*(1-k) if caption=='title' else 928,69,1610,self.ink,k)
            if v=='type' and not a[0].isascii() and len(a[0])<=10:
                glyphs(a[0],960,534,min(204,1490/len(a[0])),self.hot,u,max(0,t-.18),.34/len(a[0]),.22,mode=22)
            else:self.l(a[0],960,545+106*(1-j),177+105*(1-j),1620,self.hot,j,22,pitch=.74*(1-j))
            if len(a)>1:self.l(a[1],960,795+56*(1-j),76,1540,self.ink,E(u,t,t+.20))
            return
        if caption!='none':
            low=caption in ('lower','edge') and len(a)<3 and v not in ('board','code','terminal','gesture')
            self.l(s['headline'],960, (935 if low else 165)+44*(1-k),68 if caption!='title' else 100,1580,self.ink,k,pitch=(1-k)*.56)
        if v in ('terminal','code'):self.console(s,u)
        elif v=='gesture':self.interaction(s,u)
        elif v=='board':self.board(s,u)
        elif v=='wave':self.waveform(s,u)
        elif v in ('compare','transform','reply'):self.change(s,u)
        else:self.cluster(s,u)
        if v in ('code','terminal','board','wave','reply','capture','gesture'):
            label=('项目素材' if self.cn else 'Project image') if v=='capture' else ('示例' if self.cn else 'Illustration')
            self.l(label,960,992,26,510,self.ink,.67)
    def render(self,i,t,layer):
        s=self.parts[i];self.t=t
        u=clamp((t-s['start'])/(s['end']-s['start']))
        planes[layer].use()
        U['scene'].value=self.base+s['set'];U['finish'].value=MATERIALS.index(s['material'])
        U['beat'].value=t;U['lightRig'].value=0 if s['role']=='setup' else 1 if s['role']=='peak' else 2
        U['energy'].value=s['energy']+.13*flash(t*self.p['bpm']/60%1,0)
        draw(blank,960,540,W,H,mode=20)
        if i==0 or i>len(self.ss):self.brand(i>0,u)
        else:self.subject(s,u,i)
    def frame(self,t):
        i=next((i for i,d in enumerate(self.ends) if t<d),len(self.ends)-1)
        s=self.parts[i];u=clamp((t-s['start'])/(s['end']-s['start']))
        self.render(i,t,0)
        tr=s['transition'];k=0
        if tr!='cut' and i+1<len(self.parts):
            k=S(t,s['end']-min(.34,.24*(s['end']-s['start'])),s['end'])
            if k:self.render(i+1,s['end'],1)
        x=y=z=r=bend=blur=0
        move=s['motion'];a=s['energy'];arrive=1-E(u,0,.42)
        if move=='push':z=.082*u
        if move=='pull':z=.134*arrive+.021*(1-u)
        if move=='track':x=.029*(1-2*u);z=.078
        if move=='crane':y=.029*(1-2*u);z=.067
        if move=='arc':bend=.133*arrive;r=.039*arrive;z=.12*arrive+.02*u
        if move=='rack':blur=.005*arrive;z=.06*arrive
        fb.use()
        for h in (0,1):planes[h].color_attachments[0].use(h)
        camera['view'].value=(x*a,y*a,1+z*a,r*a)
        camera['cut'].value={'wipe':1,'iris':2,'whip':3,'flare':4}.get(tr,0)
        camera['bend'].value=bend*a;camera['aperture'].value=blur;camera['k'].value=k
        camquad.render(vertices=3)
        anchor=s.get('anchor')
        if anchor and self.art and 0<i<=len(self.ss):
            # A match links motion across the cut. Don't print internal continuity notes.
            if s['transition']=='match' and i<len(self.ss) and self.parts[i+1].get('anchor')==anchor:
                amount=S(u,.71,1)
                prop(self,960,540+(1-amount)*808,328*amount,amount,.36*(1-amount))
            elif self.parts[i-1]['transition']=='match' and self.parts[i-1].get('anchor')==anchor:
                amount=S(u,0,.22)
                prop(self,960,540-808*amount,328*(1-amount),1-amount,-.36*amount)
            return
        if anchor and 0<i<=len(self.ss) and any(self.parts[h].get('anchor')==anchor for h in (i-1,i+1) if 0<h<=len(self.ss)):
            fade=1 if self.parts[i-1].get('anchor')==anchor else E(u,.02,.22)
            if self.parts[i+1].get('anchor')!=anchor:fade*=1-S(u,.77,.98)
            if fade:
                rect(960,71,530,66,self.ink,fade,33)
                self.l(anchor,960,71,36,480,self.paper,fade)
