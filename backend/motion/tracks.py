"""Continuous sampling shared by the renderer and the geometric preview."""
from math import sin,cos,pi,sqrt,ceil,radians
from bisect import bisect_right
def span(t,keys):
    i=bisect_right(keys,t,key=lambda k:k[0])
    if i==0:return keys[0],keys[0],0.
    if i==len(keys):return keys[-1],keys[-1],0.
    a,b=keys[i-1:i+1]
    return a,b,(t-a[0])/(b[0]-a[0])
def smooth(u):return u*u*(3-2*u)
def camera(t,ir):
    keys=ir['camera']
    if ir.get('lenses'):
        i=max(0,bisect_right(ir['cuts'],t,key=lambda cut:cut[0])-1)
        keys=ir['lenses'][i]
    if not keys:return 960,540,1,0
    a,b,u=span(t,keys);k=smooth(u)
    return tuple(x+(y-x)*k for x,y in zip(a[1:],b[1:]))
def offset(k,i,n,ratio):
    _,x,y,w,r,a,z,yaw,layout=k
    key,_,cols=layout.partition(':')
    f=i/max(n-1,1);theta=2*pi*i/n
    if key in ('grid','split','row'):
        c=n if key=='row' else int(cols or ceil(sqrt(n*1.72*ratio)))
        j=i%c-(c-1)*.5;h=i//c-(ceil(n/c)-1)*.5
        x+=j*w*1.12+(0 if key!='split' else 404 if j>=0 else -404)
        y+=h*w*(ratio+.11)
    elif key=='stack':x+=(f-.5)*w*.21;y+=(f-.5)*w*.22;r+=(f-.5)*17
    elif key=='scatter':
        x+=sin(i*133.7+1)*803;y+=cos(4.29*i+1.7)*423;r+=sin(i*37)*36;z+=210*cos(i*1.9)
    elif key=='fan':
        x+=sin(f*1.9-.95)*695;y+=(1-cos(f*1.9-.95))*425;r+=72*(f-.5)
    elif key=='stream' or key=='wave':
        x+=1750*(f-.5);y+=sin(f*pi*2+(2*i if key=='stream' else 0))*185
    elif key=='orbit':
        x+=628*cos(theta);y+=305*sin(theta);z+=289*sin(theta)
    elif key=='tunnel':
        x+=745*cos(theta*4.3);y+=518*sin(theta*4.3);z+=2700*f-685
    elif key=='spiral':
        x+=839*f*cos(15*f);y+=504*f*sin(15*f);r+=f*260
    return x,y,w,r,a,z,yaw
def sample_pose(t,node,cam,aspect=1):
    keys=node['keys']
    if t<keys[0][0] or t>keys[-1][0]:return
    a,b,progress=span(t,keys);n=node['n']
    cx,cy,zoom,roll=cam;co=cos(radians(roll));si=sin(radians(roll))
    for i in range(n):
        delay=.26*i/max(1,n-1)
        u=max(0.,(progress-delay)/(1-delay))
        # Arrival velocity and lag are tied to traversal, not to the frame count.
        k=smooth(u) if n==1 else 1-(1-u)**3*(1+3*u)
        x,y,w,r,alpha,z,yaw=[p+k*(q-p) for p,q in zip(offset(a,i,n,aspect),offset(b,i,n,aspect))]
        if w<.4 or alpha<.004:continue
        scale=zoom*1800/(1800+z)
        dx=(x-cx)*scale;dy=(y-cy)*scale
        X,Y=960+dx*co-dy*si,540+dx*si+dy*co
        if 'overlay' in node:
            u,v,ox,oy,fit=node['overlay']
            offsetX=(x-ox)*fit;offsetY=(y-oy)*fit
            if node.get('lane'):
                offsetX=max(-36,min(36,offsetX));offsetY=max(-12,min(12,offsetY))
            yield u+offsetX,v+offsetY,w*fit,r,alpha,z,yaw
            continue
        if 'frame' in node:
            start,end,f,ax,ay=node['frame']
            blend=smooth(max(0,min(1,1+(t-start)/.55,1+(end-t)/.55)))
            if node['kind'] in ('ink','sheet','folder','key','mark') and n==1 and aspect>1:
                w=min(w,800/(scale*aspect))
            m=1+blend*(f-1)
            X=X*m+ax*blend;Y=Y*m+ay*blend;scale*=m
        yield X,Y,w*scale,r+roll,alpha,z,yaw


def join_tracks(ir):
    """Register repeated identities in screen space after camera & copy fitting."""
    for i,(at,style) in enumerate(ir.get('cuts',[])):
        if not i:continue
        before=[n for n in ir['nodes'] if n['keys'][-1][0]==at]
        after=[n for n in ir['nodes'] if n['keys'][0][0]==at]
        def identity(n):
            return (n['kind'],n['label'],n['n'],n.get('attached'),n['color'])
        for dst in after:
            if dst['kind'] in ('type','mono','count','photo','focus'):continue
            candidates=[o for o in before if identity(o)==identity(dst)]
            same=[o for o in candidates if o['id'].split('#')[0]==dst['id'].split('#')[0]]
            if not same and style!='match':continue
            if len(same or candidates)!=1:continue
            src=(same or candidates)[0];before.remove(src)
            span=min(.34,(at-src['keys'][0][0])*.26,(dst['keys'][-1][0]-at)*.26)
            if span<.06:continue
            def poses(obj,time):
                return list(sample_pose(time,obj,camera(time,ir),obj.get('aspect',1)))
            left,right=poses(src,at-1e-6),poses(dst,at)
            if len(left)!=dst['n'] or len(right)!=dst['n']:continue
            # Both sides converge to the same screen position, scale & orientation.
            middle=[]
            for a,b in zip(left,right):
                values=[(x+y)/2 for x,y in zip(a,b)]
                values[3]=a[3]+((b[3]-a[3]+180)%360-180)*.5
                middle.append(values)
            src['exit']=[at,span,middle]
            dst['entry']=[at,span,middle]
    return ir

def project(t,node,cam,aspect=1):
    join=node.get('entry')
    if not join or t>join[0]+join[1]:join=node.get('exit')
    if not join or abs(t-join[0])>=join[1]:
        yield from sample_pose(t,node,cam,aspect);return
    k=smooth(1-abs(t-join[0])/join[1])
    for q,m in zip(sample_pose(t,node,cam,aspect),join[2]):
        vals=[x+(y-x)*k for x,y in zip(q,m)]
        vals[3]=q[3]+((m[3]-q[3]+180)%360-180)*k
        yield tuple(vals)
