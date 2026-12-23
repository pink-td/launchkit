"""Continuity aware lens, cursor and focus planes driven by actual source geometry."""
from stage import *
from motion import disc
from bisect import bisect_right
import zipfile,io
def bounded(v,l,h):return min(h,max(l,v))
def smooth(v,a,b):
    k=bounded((v-a)/max(.001,b-a),0.,1.)
    return k*k*(3.-2.*k)
def ease(v):return 1-(1-bounded(v,0.,1.))**4
def tint(c):
    a=rgb(c);mag=max(a)
    return tuple(.105+.77*q/max(.21,mag) for q in a)
def box(v):
    x,y,w,h=v;w=bounded(w+.043,.105,.85);h=bounded(h+.059,.072,.73)
    return bounded(x,w*.5,1-w*.5),bounded(y,h*.5,1-h*.5),w,h
class Filmed:
    def __init__(self,parent,pipeline):
        self.p=parent;self.pgm,self.vao=pipeline('take.frag')
        self.pgm['page'].value=0
        self.trim={};self.active={};self.keep={};self.tex=None;self.key=None
        self.scene=parent.plan['studio']
        self.target=self.scene['palette']
    def load(self,r,stamp):
        name=r['file'];times=r['times']
        index=max(0,bisect_right(times,stamp)-1)
        if self.key!=(name,index):
            if name not in self.keep:self.keep[name]=zipfile.ZipFile(self.p.folder/name)
            with Image.open(io.BytesIO(self.keep[name].read(str(index)+'.jpg'))) as img:
                if img.width*img.height>2570000:raise ValueError('oversized frame')
                image=img.convert('RGBA')
            if self.tex is None or image.size!=self.tex.size:
                if self.tex:self.tex.release()
                self.tex=make(image)
            else:
                self.tex.write(image.tobytes());self.tex.build_mipmaps()
            self.key=(name,index)
        self.tex.use(0)
        return self.tex.width/self.tex.height
    def extent(self,r):
        name=r['file']
        if name not in self.trim:
            bottom=max(r['control'][1]+.5*r['control'][3],r['effect'][1]+.5*r['effect'][3])
            n=len(r['times'])
            for i in {0,n//2,n-1}:
                with Image.open(io.BytesIO(self.keep[name].read(str(i)+'.jpg'))) as img:
                    gray=np.asarray(img.convert('L').resize((400,250)),dtype='float32')
                    detail=np.abs(np.diff(gray[:,12:-12],axis=0))
                    rows=np.nonzero((detail>12).sum(axis=1)>2)[0]
                    if len(rows):bottom=max(bottom,(rows[-1]+1)/250)
            self.trim[name]=min(1.,max(.34,bottom+.088)) if bottom<.72 else 1.
        return self.trim[name]
    def inspect(self,r):
        name=r['file']
        if name in self.active:return self.active[name]
        def read(k):
            with Image.open(io.BytesIO(self.keep[name].read(str(k)+'.jpg'))) as im:
                return np.array(im.convert('L').resize((400,250)),dtype='float32')
        start,final=read(0),read(len(r['times'])-1)
        detail=abs(np.diff(final,axis=0))>15
        # Estimate the real text baseline inside a rich editor, even when it has a huge bounding box.
        cx,cy,cw,ch=r['control']
        l,t=max(0,int(400*(cx-cw/2))),max(0,int(250*(cy-ch/2)))
        right,bottom=min(400,int(400*(cx+cw/2))+1),min(250,int(250*(cy+ch/2))+1)
        y,x=np.where(abs(final[t:bottom,l:right]-start[t:bottom,l:right])>42)
        found=None
        if len(x)>12 and len(x)<6800:
            a,b=np.percentile(x,[3,97]);u,v=np.percentile(y,[3,97])
            found=((l+(a+b)/2)/400,(t+(u+v)/2)/250,(b-a+1)/400,(v-u+1)/250)
        self.active[name]=(found,float(detail.mean()))
        return self.active[name]
    def pose(self,r,aspect,output=False):
        c=box(r['control']);f=box(r['effect']);aim=f if output else c
        if r['focus']=='target' and output and abs(c[0]-f[0])+abs(c[1]-f[1])<.2:aim=c
        fx,fy,bw,bh=aim
        if not output and r['operation']=='fill':
            if bw>.43:fx=bounded(r['point'][0]+.10,.18,.82);bw=.36
            if bh>.28:fy=max(.08,fy-bh*.5+.105);bh=.20
        if r['operation']=='drag' and r.get('gesture'):
            (ax,ay),(bx,by)=r['gesture']
            fx,fy=(ax+bx)/2,(ay+by)/2
            bw,bh=max(.30,abs(ax-bx)+.15),max(.42,abs(ay-by)+.2)
            if output and f[2]<.53 and abs(f[1]-fy)<.36:
                fx=mix(fx,f[0],.66);fy=mix(fy,f[1],.60)
                bw=max(bw,f[2]);bh=max(bh,min(f[3],.56))
        room=min(1620/bw,855*aspect/bh)
        base=min(1710,893*aspect)
        lens=r['camera']
        factor={'wide':1.04,'follow':1.33,'float':1.01,'focus':1.48,'push':1.38}.get(lens,1.24)
        zoom=r['zoom']*factor
        if output:zoom*=1.13 if lens=='push' else .96
        if lens in ('focus','push','follow') and bw<.47 and bh<.35:
            zoom=max(zoom,2.42 if r['operation']=='fill' or r['impact'] else 2.08)
        if r['operation']=='drag' and lens not in ('wide','float'):zoom=max(zoom,2.12)
        w=max(base,min(room,base*zoom,4280.))
        if lens=='wide' and not output:w=base
        h=w/aspect
        shiftX=bounded((.5-fx)*w,-max(0,w*.5-907.),max(0,w*.5-907.))
        shiftY=bounded((.5-fy)*h,-max(0,h*.5-490.),max(0,h*.5-490.))
        if fy<.215 and h>1120:
            # Preserve top padding. The lower edge may leave frame as we push in.
            shiftY=bounded((.5-fy)*h-78,shiftY,h*.5-220)
        return 960+shiftX,540+shiftY,w,h
    def draw(self,i,t,u,label,title):
        p=self.p;row=p.rows[i];end=row['op']=='signature'
        r=p.rows[i-1] if end else row
        prev=p.rows[i-1] if i else r
        e=r['event']
        teaser=r.get('teaser',False)
        stamp=1. if end or teaser else bounded((u-e)/min(.39,.78-e),0.,1.)
        if not end and r['operation'] in ('footage','program'):stamp=bounded(u*1.14,0.,1.)
        if not end and len(r['times'])==2 and not teaser:stamp=1. if u>e+.06 else 0.
        ratio=self.load(r,stamp)
        glow=exp(-((u-e-.03)/.11)**2)
        impact=(.31+.55*r['impact'])*glow if not end else 0.
        length=p.shots[i]['end']-p.shots[i]['start']
        opening=self.scene.get('opening','') if i==0 and (teaser or length>=1.95) else ''
        enter=ease(u/.31)
        sign=1 if r['roll']>=0 else -1
        settle=smooth(u,e+.045,min(.97,e+.47))
        x,y,w,h=self.pose(r,ratio)
        fx,fy,fw,fh=self.pose(r,ratio,True)
        swing=sin(pi*u)
        if i and not end and r['transition'] in ('flow','glide') and not prev.get('teaser'):
            bx,by,bw,bh=self.pose(prev,ratio,True)
            f=smooth(u,0,min(e,.35))
            x,y,w,h=[mix(a,b,f) for a,b in zip((bx,by,bw,bh),(x,y,w,h))]
        x,y,w,h=[mix(a,b,settle) for a,b in zip((x,y,w,h),(fx,fy,fw,fh))]
        if teaser:
            x,y,w,h=fx,fy,fw,fh
        if not end and r['operation']=='drag' and r.get('gesture'):
            # Keep the pointer and its changing subject in frame, without imposing a rectangular crop.
            (ax,ay),(bx,by)=r['gesture']
            follow=.44*sin(pi*u)
            x-=follow*(bx-ax)*(stamp-.5)*w
            y-=follow*(by-ay)*(stamp-.5)*h
        a=r['roll']*(1-smooth(u,.04,.91));yaw=sign*.12*(1-enter);pitch=-.055*(1-enter)
        if r['camera']=='float':yaw+=sign*.12*swing
        intro=0.
        if not i:
            intro=1-smooth(u,min(e-.08,1.16/length),min(.61,e+.055)) if opening else 1-ease(u/.43)
            if teaser and opening:intro=1-smooth(u,.66,.985)
            ix=1445 if opening else 960
            iw=1330 if opening else min(1740,927*ratio)
            x=mix(x,ix+165*(1-enter),intro);y=mix(y,535+65*(1-enter),intro)
            w=mix(w,iw*(.94+.06*enter),intro);h=w/ratio
            yaw+=.17*intro;a-=.044*intro
            if teaser and opening:
                # Lead on the actual detail: maintain the anchor as the headline and
                # scene slide apart. Keep the left-hand strip free of UI pixels.
                x+=intro*(58.-94.*swing)
                y-=intro*46*swing
                a-=.033*intro*(1.-u)
                yaw+=.095*intro*(1.-u)
        elif r['transition']=='glide' and not end:
            x+=sign*(1-enter)*132;pitch-=.05*(1-enter)
        if not end:
            # Push into a measured target and pull back to re-establish the next operation.
            z=1+.028*swing+.039*glow
            w*=z;h*=z;x=960+(x-960)*z;y=540+(y-540)*z
        bottom=self.extent(r)
        if bottom<1. and not end and not teaser:
            minimumHeight=min(1.,max(655./h,bottom))
            bottom=minimumHeight
            y=mix(y,540.+h*(1.-bottom)*.5,.83)
        found,inkDensity=self.inspect(r)
        point=r['point']
        effect=box(r['effect']);control=box(r['control'])
        if not end and not teaser and found and r['operation'] in ('fill','highlight') and found[3]<.205:
            tx,ty,tw,th=found
            if r['operation']=='fill':point=[max(.02,tx-tw/2),ty]
            control=box(found)
            # Carry a typed line at reading scale before following the application response.
            scale=bounded(1430/(tw+.142),2850,4650)
            if inkDensity<.03 or r['camera']!='wide':
                shift=smooth(u,.01,min(.30,e))*(1-intro)
                if abs(effect[0]-tx)+abs(effect[1]-ty)>.17 and effect[3]<.54:shift*=1-smooth(u,e+.17,.89)
                hx=960+bounded((.5-tx)*scale,-scale/2+685,scale/2-685)
                hy=505+bounded((.5-ty)*scale/ratio,-scale/ratio/2+210,scale/ratio/2-270)
                x,y,w,h=[mix(before,after,shift) for before,after in zip((x,y,w,h),(hx,hy,scale,scale/ratio))]
                bottom=max(bottom,ty+th*.5+.04)
        # Close the lens from top and bottom on sparse content. All visible pixels still
        # use the same homography. Never clip the acting region as it travels.
        top=0.
        if not end and inkDensity<.027 and w>1930 and not teaser:
            amount=smooth(u,.02,.28)*smooth(w,1930,2920)*(1-intro)
            target=control if u<e+.13 else effect
            if r['operation']=='fill' and found and (effect[3]>.48 or abs(found[1]-effect[1])<.16):target=control
            if target[3]*h<640:
                y=mix(y,540+(.5-target[1])*h,amount*.74)
                top=max(0.,.5+(158-y)/h)*amount
                bottom=mix(bottom,min(bottom,.5+(922-y)/h),amount)
                bottom=min(1.,max(bottom,top+672/h))
        region=control if u<e+.135 else effect
        if r['operation']=='footage':region=effect
        layer=0
        if not end and not teaser and r['operation'] not in ('drag','highlight') and r['camera'] in ('focus','push','follow') and region[2]*w<1500 and region[3]*h<830:
            layer=(.94 if r['camera']=='focus' else .68)*max(smooth(u,.14,e)*(1-smooth(u,e+.01,e+.128)),smooth(u,e+.19,e+.34)*(1-smooth(u,.83,.996)))
            if not i:layer*=1-intro
            if r['camera']=='follow':layer*=.50
        fade=1
        if end:
            fade=1-smooth(u,0,.36)
            w=mix(fw,3400,ease(u/.4));h=w/ratio;x=960;y=540+800*(1-fade);a*=fade
        # The foreground texture is the same captured frame as the background plane.
        self.sample=dict(top=top,bottom=bottom,id=r['id'],file=r['file'],index=self.key[1],frame=[x,y,w,h],tilt=[a,yaw,pitch],layer=layer,
             region=region,point=r['point'],stamp=stamp,teaser=teaser)
        pg=self.pgm
        pg['bottomEdge'].value=top,bottom
        pg['subject'].value=region[0],region[1],max(.0,layer+.18*impact),float(r['operation']=='drag')*glow
        pg['tintA'].value=tint(self.target[2]);pg['tintB'].value=tint(self.target[1])
        pg['framing'].value=x,y,w,h;pg['roi'].value=region
        pg['tilt'].value=a,yaw,pitch,u
        pg['params'].value=t,impact,layer,fade
        pg['stageID'].value=['ink','prism','dawn','spectrum'].index(self.scene['world'])
        self.vao.render(vertices=3)
        U['beat'].value=t
        ink='fffefa';ac=''.join('%02x'%int(255*min(1,.42+.58*v)) for v in tint(self.target[2]))
        if end:
            f=bounded((u-.08)/.59,0,1)
            if f>0:title(row['b'],f,ink,ac,960,476+49*(1-ease(f)),1485,203,True)
            k=smooth(u,.19,.44)
            label(row['caption'],960,676+56*(1-k),1480,80,ink,k)
            return
        if opening and intro>.025:
            split=max((v for v in range(1,len(opening)) if opening[v] in '，、。？ ' and v<=len(opening)*.69),default=round(len(opening)/2))
            words=[opening] if len(opening)<9 else [opening[:split],opening[split:].lstrip('， ')]
            for m,word in enumerate(words):
                k=ease((u-.029*m+.013)/.154)
                baseline=538+(m-(len(words)-1)*.5)*136+54*(1-k)
                if len(words)==1 and not word.isascii() and 2<=len(word)<=8:
                    cell=min(131,584/len(word))
                    for n,char in enumerate(word):
                        reveal=ease((u-.021*n+.024)/.173)
                        x0=350+(n-(len(word)-1)*.5)*cell-730*(1-intro)
                        color=ink if n<len(word)-2 else ac
                        label(char,x0,baseline+71*(1-reveal),cell*1.05,cell*1.02,color,reveal*intro)
                else:label(word,359-650*(1-intro),baseline,604,137,ink if m==0 else ac,k*intro)
        if r['operation'] in ('footage','program') or teaser:return
        # Cursor uses the same projection as the UV plane, including roll and perspective.
        def proj(pt):
            l,b=pt[0]-.5,pt[1]-.5
            den=max(.64,1-l*yaw-b*pitch)
            return (x+w*(l*cos(a)-b*sin(a))/den,y+h*(b*cos(a)+l*sin(a))/den)
        xx,yy=proj(point);f=smooth(u,max(0,e-.28),e-.025)
        ox,oy=proj(prev['point']) if i and not prev.get('teaser') else (xx+218,yy+169)
        if r.get('gesture'):
            a1,a2=r['gesture'];xx,yy=proj([mix(l,b,stamp) for l,b in zip(a1,a2)])
        cx=mix(ox,xx,f)+sign*92*sin(pi*f);cy=mix(oy,yy,f)+88*sin(pi*f)
        pressure=exp(-((u-e)/.035)**2)
        visible=smooth(u,.02,.13)*(1-smooth(u,e+.08,e+.27))*(1-intro)
        if r.get('gesture'):visible=smooth(u,.02,.12)*(1-smooth(stamp,.88,1.))*(1-intro)
        size=58-11*pressure
        ring=bounded((u-e)/.21,0.,1.)
        if 0<ring<1 and r['operation']!='fill':draw(blank,cx,cy,38+158*ring,38+158*ring,.92*(1-ring),self.target[2],32)
        if r['operation']!='key':draw(p.hand,cx+size*.41,cy+size*.55,size,size*1.24,visible,'ffffff',34)
