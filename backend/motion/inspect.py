"""Geometry-only rehearsal. Reports visibility and recurring layout collisions, not aesthetic approval."""
from backend.motion.tracks import camera,project
def aspect(node,assets):
    k=node['kind']
    if 'aspect' in node:return node['aspect']
    if k in ('prism','photo','focus'):
        a=assets[node['label'].partition('@')[0]]
        return a['height']/a['width']
    if k in ('type','mono','count'):
        return .91/max(.84,sum(.59 if c.isascii() else 1 for c in node['label']))
    return dict(parcel=1.43,bar=.018,sheet=1.29,folder=.74,key=.80,arrow=.67).get(k,1.)
def rehearsal(ir,assets):
    refs={a['name'].split('.')[0]:a for a in assets}
    notes={};summary=[];d=ir['duration']
    def warn(s,t):notes.setdefault(s,[]).append(t)
    for n in ir['nodes']:
        keys=n['keys'];k=n['kind'];id=n['id'];ratio=aspect(n,refs)
        peak=max(keys,key=lambda v:v[3]*v[5])
        summary.append([id,k,n['label'],n['color'],n['n'],keys[0][0],keys[-1][0],*[int(q) for q in peak[1:4]],int(peak[3]*ratio),peak[8]])
    for t in [i*.25 for i in range(int(4*d))]:
        cam=camera(t,ir);vs=[]
        for n in ir['nodes']:
            if n.get('backdrop'):continue
            if ir.get('cuts') and n['keys'][-1][0]<=t:continue
            ratio=aspect(n,refs);k=n['kind']
            for x,y,w,_,a,_,_ in project(t,n,cam,ratio):
                if a<.36 or w<8:continue
                h=min(810,w*ratio) if k in ('type','count','mono') else w*ratio
                if x+w/2<0 or x-w/2>1920 or y-h/2>1080 or y+h/2<0:continue
                vs.append((n,x,y,w,h,a))
                if k in ('prism','parcel','disc','sheet','ink','mark','orb','gem') and h>1120 and n['n']==1:
                    warn(n['id']+' 高度超画面',t)
        if not vs:warn('无可见主体',t)
        for i,(n,x,y,w,h,opacity) in enumerate(vs):
            if n['kind'] not in ('type','mono','count'):continue
            if min(x-w/2,1920-x-w/2,y-h/2,1080-y-h/2)<15:warn(n['id']+' 出界',t)
            overlap={}
            for m,X,Y,W,H,a in vs:
                if n==m or m['kind'] in ('bar','ring','pin'):continue
                dw=min(x+w/2,X+W/2)-max(x-w/2,X-W/2);dh=min(y+h/2,Y+H/2)-max(y-h/2,Y-H/2)
                if dw<=0 or dh<=0:continue
                if m['kind'] in ('type','mono','count') and m['id']<n['id']:continue
                key=m['id']
                overlap[key]=overlap.get(key,0)+dw*dh/(w*h)*a
                if overlap[key]>.19 and (m['n']>1 or m['kind'] not in ('disc','orb','key','folder')):
                    warn(n['id']+' 叠在 '+key,t)
    issues=[k+' '+str(min(ts))+'…'+str(max(ts))+'s' for k,ts in notes.items() if len(set(ts))>=2]
    return dict(objects=summary,issues=issues[:18])
