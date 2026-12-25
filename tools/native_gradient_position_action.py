"""Observe and operate a selected interior gradient stop through the native UI."""
from decimal import Decimal
from hashlib import sha256
import time
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
import re

from tools.native_gradient_position_proof import gradient, movement, observation


_SCAN = r"""() => {
 const visible=e=>{
   const r=e.getBoundingClientRect(), s=getComputedStyle(e);
   return r.width>4&&r.height>4&&r.right>0&&r.bottom>0&&r.left<innerWidth&&r.top<innerHeight
      &&s.visibility==='visible'&&s.display!=='none'&&+s.opacity>0&&!e.closest('[hidden],[inert],[aria-hidden=true]');
 };
 const box=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]};
 const clean=s=>(s||'').trim().replace(/\s+/g,' ');
 const sections=[...document.querySelectorAll('section[aria-label],[role=group][aria-label],[role=region][aria-label]')]
   .filter(e=>/^(selected )?(gradient |colou?r )?stop$/i.test(clean(e.getAttribute('aria-label')))&&visible(e));
 if(sections.length!==1)return null;
 const names=[...sections[0].querySelectorAll('input')].filter(e=>e.type==='text'&&e.inputMode==='decimal'&&!e.form&&!e.disabled&&!e.readOnly&&visible(e)
   &&/^(gradient |colou?r )?stop position (?:in percent|\(%\))$/i.test(clean(e.getAttribute('aria-label'))));
 if(names.length!==1)return null;
 const field=names[0], label=clean(field.getAttribute('aria-label'));
 const select=[...sections[0].querySelectorAll('button[type=button]')].filter(e=>visible(e)&&!e.disabled&&!e.form
  &&/^select next (?:gradient |colou?r )?stop$/i.test(clean(e.getAttribute('aria-label'))));
 const all=[...document.querySelectorAll('main *')];
 if(all.length>3500)return null;
 const outs=all.filter(e=>['PRE','CODE','OUTPUT','DIV','P'].includes(e.tagName)&&visible(e)
   &&e.innerText?.trim().startsWith('linear-gradient(')
   &&!Array.from(e.children).some(c=>c.innerText?.trim().startsWith('linear-gradient(')));
 if(outs.length!==1)return null;
 const paint=all.flatMap(e=>{if(!visible(e))return [];const b=box(e),c=getComputedStyle(e).backgroundImage;
   return b[2]>=120&&b[3]>=14&&c.startsWith('linear-gradient(')?[{c,b}]:[]});
 return {clock:performance.timeOrigin,vw:innerWidth,vh:innerHeight,label,next:select.length===1?clean(select[0].getAttribute('aria-label')):null,p:field.value,box:box(field),authored:outs[0].innerText,cssBox:box(outs[0]),paint};
}"""


def _same_page(a,b):
    x,y=urlsplit(a),urlsplit(b)
    return ((x.scheme,x.netloc,x.path,x.query)==(y.scheme,y.netloc,y.path,y.query)
            and x.scheme=='https' and x.netloc=='preview.invalid' and not x.query)


def _fragment(url, state):
    fragment=urlsplit(url).fragment
    if not fragment:
        return True
    parts=fragment.split('-')
    if len(parts)!=len(state[1]):
        return False
    for item,(rgb,pct) in zip(parts,state[1]):
        m=re.fullmatch(r'([0-9]{1,3}(?:\.[0-9]{1,6})?):([a-fA-F0-9]{6})',item)
        if not m or Decimal(m[1])!=pct or ('%02x%02x%02x'%rgb)!=m[2].lower():
            return False
    return True


def _sample(raw,url):
    if not raw or not raw.get('paint') or len(raw['paint'])>12:
        return None
    states=[observation(p['c'], raw['authored'], raw['p']) for p in raw['paint']]
    state=states[0]
    if not state or any(s!=state for s in states) or not _fragment(url,state):
        return None
    # Duplicate decorations are acceptable only when they paint identical stops.
    box=max((p['b'] for p in raw['paint']), key=lambda b:b[2]*b[3])
    return {'state':state,'paintBox':box,'cssBox':raw['cssBox'],'positionBox':raw['box'],'label':raw['label'],'clock':raw.get('clock'),'vw':raw.get('vw'),'vh':raw.get('vh')}


def target(state):
    _,stops,idx=state
    pos=stops[idx][1]; li=stops[idx-1][1]; hi=stops[idx+1][1]
    # Prefer a short, visible change; never cross either neighboring stop.
    candidates=[n for n in range(1,100) if li+1<=n<=hi-1 and 4<=abs(n-pos)<=12]
    return min(candidates,key=lambda n:(abs(abs(n-pos)-8),-n)) if candidates else None


class _Icons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]

    def handle_starttag(self, tag, attrs):
        pairs=dict(attrs)
        if tag=='link' and (pairs.get('rel') or '').lower().split()==['icon'] and pairs.get('type')=='image/png':
            self.links.append(pairs.get('href'))


def declared_archive_icon(snapshot,entry):
    """Caller supplies the same checked snapshot used by the offline route."""
    if getattr(snapshot,'content_type')(entry,entry).split(';')[0]!='text/html':
        return None
    parser=_Icons()
    source=snapshot.raw(entry)
    if not source or len(source)>1024*1024:return None
    try:parser.feed(source.decode('utf-8',errors='strict'))
    except (UnicodeDecodeError,ValueError):return None
    if len(parser.links)!=1 or not isinstance(parser.links[0],str):
        return None
    relative=parser.links[0]
    if not re.fullmatch(r'/?(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\.png',relative):
        return None
    url=urljoin('https://preview.invalid/'+entry,relative)
    asset=snapshot.route_asset(entry,urlsplit(url).path.lstrip('/'))
    if not asset or snapshot.content_type(asset,entry).split(';')[0]!='image/png':
        return None
    raw=snapshot.raw(asset)
    if not raw or raw!=snapshot.read(asset,entry):return None
    if not 33<=len(raw)<=262144 or not raw.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'):
        return None
    return url


def _icon_request(req,icon):
    return bool(icon and req.url==icon and req.method=='GET' and req.resource_type=='other'
                and not req.is_navigation_request())


def perform(page,*,control,snapshot=None,entry=None,checkpoint=None,capture=False):
    """Operate a preselected native interior stop. Returns a raw cold-run pair or None."""
    raw=page.evaluate(_SCAN); url=page.url
    if not raw or not _same_page(url,url):
        return None
    doc=page.evaluate_handle('document')
    incidents=[]
    icon=declared_archive_icon(snapshot,entry) if snapshot is not None and entry else None
    icon_requests=[]
    icon_responses=[]
    applying=[False]
    def check_request(req):
        if not control and applying[0] and not icon_requests and _icon_request(req,icon):
            icon_requests.append(req)
        else:
            incidents.append('request')
    def check_response(res):
        if icon_requests and res.request==icon_requests[0]:
            if res.status==200 and res.headers.get('content-type','').split(';')[0]=='image/png':
                icon_responses.append(res)
            else:
                incidents.append('icon_response')
    def native_nav(frame):
        if frame==page.main_frame and not _same_page(url,frame.url):incidents.append('navigation')
    listeners=[('request',check_request),('response',check_response),('framenavigated',native_nav),
               ('popup',lambda _:incidents.append('popup')),('dialog',lambda _:incidents.append('dialog'))]
    for event,callback in listeners:page.on(event,callback)
    try:
        actions=[]
        before=_sample(raw,url)
        if not before:
            original=gradient(raw['authored'])
            if (not original or len(original[1])<3 or not raw['next'] or not raw['paint'] or
                any(gradient(p['c'])!=original for p in raw['paint']) or
                not _fragment(url,original) or not re.fullmatch(r'0(?:\.0+)?\s*%',raw['p'].strip()) or
                original[1][0][1]!=0):
                return None
            select=page.get_by_role('button',name=raw['next'],exact=True)
            if select.count()!=1 or select.bounding_box() is None:return None
            b=select.bounding_box()
            actions.append(('click',time.monotonic(),[b[k] for k in ('x','y','width','height')]))
            select.click(timeout=1400)
            if checkpoint:checkpoint()
            if incidents or page.url!=url or not doc.evaluate('(d) => d === document'):return None
            before=_sample(page.evaluate(_SCAN),page.url)
            if not before or before['state'][:2]!=original or before['state'][2]!=1:return None
        desired=target(before['state'])
        if desired is None:return None
        field=page.get_by_role('textbox',name=before['label'],exact=True)
        if field.count()!=1 or field.bounding_box() is None:return None
        before_frame=page.screenshot(type='jpeg',quality=94,timeout=2200) if capture else None
        if control:
            actions.append(('hover',time.monotonic(),before['positionBox']))
            field.hover(timeout=1400)
        else:
            actions.append(('fill',time.monotonic(),before['positionBox']))
            field.fill(str(desired),timeout=1400)
            if checkpoint:checkpoint()
            if incidents or not doc.evaluate('(d) => d === document'):return None
            applying[0]=True
            actions.append((OP,time.monotonic(),before['positionBox']))
            field.press('Enter',timeout=1400)
        if checkpoint:checkpoint()
        page.wait_for_timeout(150)
        raw_after=page.evaluate(_SCAN)
        page.wait_for_timeout(80)
        if len(icon_requests)!=len(icon_responses) or incidents or not _same_page(url,page.url) or not doc.evaluate('(d) => d === document'):return None
        after=_sample(raw_after,page.url)
        if not after or before['label']!=after['label']:return None
        if control:
            if page.url!=url or before['state']!=after['state']:return None
        else:
            result=movement(before['state'],after['state'])
            if not result or result[-1]!=desired:return None
        after['servedLocalIcon']=bool(icon_requests)
        if capture:
            after_frame=page.screenshot(type='jpeg',quality=94,timeout=2200)
            if incidents or not doc.evaluate('(d) => d === document'):return None
            after.update(frames=(before_frame,after_frame),actions=actions)

        return before,after
    finally:
        for event,callback in listeners:page.remove_listener(event,callback)
        doc.dispose()

KIND="native-gradient-position"
SCOPE="paint-and-native-generated-css/1"
OP="gradient_position_commit"
PROBE="commit-gradient-position"
TAG="local-gradient-position"
SLOT=69200


def _key(raw):
    return sha256((raw['label']+"|"+raw['authored']).encode()).hexdigest()


def candidate_rows(page):
    raw=page.evaluate(_SCAN)
    if not raw or not _same_page(page.url,page.url):
        return []
    base=gradient(raw['authored'])
    if (not base or len(base[1])<3 or not raw['paint'] or
        any(gradient(x['c'])!=base for x in raw['paint']) or not _fragment(page.url,base)):
        return []
    current=_sample(raw,page.url)
    if not current and not (raw['next'] and raw['p'].strip() in ('0%', '0 %') and base[1][0][1]==0):
        return []
    return [dict(i=SLOT,id=None,tag=TAG,type='',hint='',label='Move the selected gradient stop',
                 box=raw['box'],gradientPositionKey=_key(raw))]


def run(page,row,probe,*,control,snapshot,entry,checkpoint=None):
    options=candidate_rows(page)
    if probe!=PROBE or len(options)!=1 or row.get('gradientPositionKey')!=options[0]['gradientPositionKey']:
        return None
    result=perform(page,control=control,snapshot=snapshot,entry=entry,checkpoint=checkpoint,capture=True)
    return dict(before=result[0],after=result[1],key=options[0]['gradientPositionKey'],control=control) if result else None


def state_at(sample):
    return sha256(repr(sample['state']).encode()).hexdigest() if sample else None


def _box(sample,field):
    x,y,w,h=sample[field]; vw,vh=sample['vw'],sample['vh']
    if field=='paintBox':
        # Use the visible strip at the top of the original gradient; exclude controls.
        x,y,w,h=x+w*.14,y+min(15,h*.12),w*.72,min(32,h*.36)
    if not 0<=x<x+w<=vw or not 0<=y<y+h<=vh:return None
    return [(x+w/2)/vw,(y+h/2)/vh,w/vw,h/vh]


def proof(negative,one,two,plan):
    from io import BytesIO
    from PIL import Image,ImageChops
    from tools.native_gradient_position_proof import verify
    runs=[r.get('gradientPositionReceipt') for r in (negative,one,two)]
    if not all(runs) or len(plan)!=1:return None,0
    if any(r['control'] is not (i==0) or r['key']!=plan[0]['row'].get('gradientPositionKey') for i,r in enumerate(runs)):
        return None,0
    if len({r['before']['clock'] for r in runs})!=3 or any(r['before']['clock']!=r['after']['clock'] for r in runs):
        return None,0
    witness=verify(*[(r['before']['state'],r['after']['state']) for r in runs])
    if not witness:return None,0
    roi=_box(runs[1]['after'],'cssBox');paint=_box(runs[1]['after'],'paintBox')
    if not roi or not paint:return None,0
    pixels=[]
    for i,r in enumerate(runs):
        if _box(r['after'],'cssBox')!=roi or _box(r['after'],'paintBox')!=paint:return None,0
        before,after=[Image.open(BytesIO(buf)).convert('RGB') for buf in r['after']['frames']]
        d=ImageChops.difference(before,after).convert('L')
        counts=[]
        for x,y,w,h in (roi,paint):
            tile=d.crop(tuple(round(v) for v in ((x-w/2)*d.width,(y-h/2)*d.height,(x+w/2)*d.width,(y+h/2)*d.height)))
            counts.append(sum(tile.histogram()[14:]))
        if i==0:
            if max(counts)>75:return None,0
        elif min(counts)<50:return None,0
        else:pixels.append(min(counts))
    end=runs[1]['after']
    surface=dict(kind=KIND,scope=SCOPE,probe=PROBE,key=runs[1]['key'],sameDocument=True,
                 independentPositiveReplays=2,hoverStayedOriginal=True,literalText=False,
                 beforeSig=state_at(runs[1]['before']),afterSig=state_at(end),
                 resultROI=roi,paintROI=paint,value=witness['toPercent']+'%',**witness)
    return dict(surface=surface,region=roi,targetROI=roi,matched=[surface['value']],pixels=min(pixels)),min(pixels)
