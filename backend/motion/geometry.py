"""Rehearse the authored motion in camera space. Correct the smallest possible
number of tracks and leave the number, timing and order of shots untouched."""
import math
from backend.motion.tracks import camera,project
from backend.motion.inspect import aspect

TEXT={'type','mono','count'}
def dimensions(ops):
    xx=[];yy=[]
    for kind,c,*v in ops:
        if len(v)%2:v.pop()
        xx.extend(v[::2]);yy.extend(v[1::2])
    return max(1,max(yy)-min(yy))/max(1,max(xx)-min(xx))

def settle(ir,assets):
    refs={a['name'].split('.')[0]:a for a in assets}
    changes=[]
    # A stationary full-bleed solid is a background layer. The author can
    # still animate a foreground disc over the entire frame for a transition.
    for obj in ir['nodes']:
        if obj['kind']=='disc' and obj['n']==1:
            poses=[k[1:4] for k in obj['keys']]
            if poses[0][2]>=1080 and all(p==poses[0] for p in poses):
                obj['backdrop']=True
    ir['nodes'].sort(key=lambda obj:not obj.get('backdrop',False))
    originals={obj['id']:[list(k) for k in obj['keys']] for obj in ir['nodes'] if obj['kind'] in ('type','mono')}
    for obj in ir['nodes']:
        if obj['kind']=='ink':
            obj['aspect']=dimensions(ir['ink'][obj['label']])
    ratios={o['id']:aspect(o,refs) for o in ir['nodes']}
    # Label-only changes. Respect group animations and attached labels.
    for obj in ir['nodes']:
        if obj['kind'] not in ('type','mono') or obj['n']!=1:continue
        a,b=obj['keys'][0][0],obj['keys'][-1][0]
        frames=[]
        for k in range(13):
            t=a+(b-a)*(.035+.93*k/12)
            cam=camera(t,ir)
            p=next(project(t,obj,cam),None)
            if not p or p[4]<.58 or not (0<p[0]<1920 and 0<p[1]<1080):continue
            obstacles=[]
            for other in ir['nodes']:
                if other is obj or other.get("backdrop") or other['kind'] in ('ring','pin') or (other['kind']=='bar' and other['keys'][0][3]<120) or other['keys'][-1][0]<=t:continue
                ratio=ratios[other['id']]
                for X,Y,W,rot,alpha,z,yaw in project(t,other,cam,ratio):
                    if alpha<.45 or W<16:continue
                    if other['kind']=='bar':ratio=max(ratio,18/W)
                    H=W*ratio
                    if other['kind'] in ('ink','sheet','folder','key','mark') and H>800 and ratio>1:W*=800/H;H=800
                    if other['kind'] in TEXT:H=min(480,H*1.22)
                    if X+W/2<0 or X-W/2>1920 or Y+H/2<0 or Y-H/2>1080:continue
                    obstacles.append((X,Y,W,H,4 if other['kind'] in TEXT else 1))
            roll=math.radians(cam[3]);z=cam[2]*1800/(1800+p[5])
            frames.append((p,z*math.cos(roll),z*math.sin(roll),obstacles))
        if not frames:continue
        def penalty(dx,dy,scale):
            loss=0.
            for (x,y,w,rot,*_),co,si,obs in frames:
                x+=co*dx-si*dy;y+=si*dx+co*dy
                w*=scale;h=min(480,w*ratios[obj['id']]*1.2)
                rx=w*.5+8;ry=h*.5+abs(math.sin(math.radians(rot)))*w*.45+12
                loss+=max(0,68+rx-min(x,1920-x))/w*3+max(0,44+ry-min(y,1080-y))/h*2
                for X,Y,W,H,weight in obs:
                    dw=min(x+rx,X+W*.48)-max(x-rx,X-W*.48)
                    dh=min(y+ry,Y+H*.48)-max(y-ry,Y-H*.48)
                    if dw>0 and dh>0:loss+=weight*dw*dh/(w*h)
            return loss/len(frames)+.00021*math.hypot(dx,dy)+.24*(1-scale)
        orig=penalty(0,0,1)
        if orig<.045:continue
        best=(orig,0,0,1)
        for dx,dy in [(0,0)]+[(0,s*i) for i in (42,85,135,200,280,380,520,680,805) for s in (-1,1)]+[(s*i,0) for i in (75,200,360,555,735) for s in (-1,1)]:
            for scale in (1,.89,.75):
                best=min(best,(penalty(dx,dy,scale),dx,dy,scale))
        cost,dx,dy,scale=best
        if orig-cost<.025:continue
        for p in obj['keys']:
            p[1]+=dx;p[2]+=dy;p[3]*=scale
        changes.append(dict(id=obj['id'],translation=[dx,dy],scale=scale))
    # If a single offset cannot prevent recurring collisions, follow the
    # ensemble with one camera move instead of shrinking individual objects.
    from backend.motion.inspect import rehearsal
    residual=rehearsal(ir,assets)['issues']
    for i,(start,_) in enumerate(ir['cuts']):
        end=ir['cuts'][i+1][0] if i+1<len(ir['cuts']) else ir['duration']
        group=[n for n in ir['nodes'] if start<=n['keys'][0][0]<end]
        titles=[n for n in group if n['kind'] in ('type','mono') and n['n']==1]
        other=[n for n in group if n not in titles and not n.get('backdrop')]
        if not titles or not other or any(n['kind'] in ('photo','focus') for n in other):continue
        if not any(issue.startswith(n['id']+' ') for issue in residual for n in titles):continue
        titles.sort(key=lambda n:originals[n['id']][0][2])
        for n in titles:n['keys']=originals[n['id']]
        spans=[]
        for j in range(25):
            t=start+(end-start)*(j+.1)/25
            cam=camera(t,ir)
            if not any(n['keys'][0][0]-.38<=t<=n['keys'][-1][0] for n in titles):continue
            for n in other:
                ratio=ratios[n['id']]
                for x,y,w,r,alpha,_,_ in project(t,n,cam,ratio):
                    if alpha<.4 or w<14:continue
                    if ratio>1 and n['kind'] in ('ink','sheet','folder','key','mark'):w=min(w,800/ratio)
                    theta=math.radians(r);c=abs(math.cos(theta));s=abs(math.sin(theta))
                    l=w*(c+s*ratio)/2;h=w*(c*ratio+s)/2
                    if x+l>0 and x-l<1920 and y+h>0 and y-h<1080:
                        spans.append((x-l,y-h,x+l,y+h))
        if not spans:continue
        x0,y0,x1,y1=[op(v) for op,v in zip((min,min,max,max),zip(*spans))]
        x0=max(-240,x0);x1=min(2160,x1);y0=max(-140,y0);y1=min(1220,y1)
        # Text may share a lane only when their lifetimes are disjoint.
        lanes=[]
        for n in titles:
            for lane in lanes:
                if all(m['keys'][-1][0]<=n['keys'][0][0] or n['keys'][-1][0]<=m['keys'][0][0] for m in lane):
                    lane.append(n);break
            else:lanes.append([n])
        if len(lanes)>4:continue
        active=min(n['keys'][0][0] for n in titles)
        last=max(n['keys'][-1][0] for n in titles)
        upper=sum(n['keys'][0][2] for n in titles)/len(titles)<540
        side=(len(lanes)>1 or (x1-x0)<1.2*(y1-y0) and max(max(k[3] for k in n['keys']) for n in titles)<930)
        if len(lanes)>1 and max(max(k[3] for k in n['keys']) for n in titles)>1030 and len(lanes)<=3:
            side=False
        if side:
            left=sum(n['keys'][0][1] for n in titles)/len(titles)<(x1+x0)/2
            cx,cy=(1390 if left else 530),540
            tx,ty=(475 if left else 1445),540
            sw,sh=960,958
            tw,th=770,168
        else:
            band=90+len(lanes)*166
            cx,cy=960,540+(.5 if upper else -.5)*band
            tx,ty=960,(band/2 if upper else 1080-band/2)
            sw,sh=1780,1000-band
            tw,th=1580,142
        scale=min(1,sw/max(1,x1-x0),sh/max(1,y1-y0))
        frame=[active,last,scale,cx-scale*(x0+x1)/2,cy-scale*(y0+y1)/2]
        for n in other:n['frame']=frame
        for idx,lane in enumerate(lanes):
            for n in lane:
                peak=max(k[3] for k in n['keys'])
                factor=min(1,tw/max(1,peak),th/max(1,peak*ratios[n['id']]))
                avg=sum(k[1] for k in n['keys'])/len(n['keys'])
                avgY=sum(k[2] for k in n['keys'])/len(n['keys'])
                n['overlay']=[tx,ty+(idx-(len(lanes)-1)/2)*(202 if side else 166),avg,avgY,factor]
                n['lane']=True
        changes=[p for p in changes if p['id'] not in {n['id'] for n in titles}]
        changes.append(dict(id='camera',range=[start,end],frame=frame,labels=[n['id'] for n in titles]))
    return changes
