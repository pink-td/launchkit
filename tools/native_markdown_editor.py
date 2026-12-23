"""Native keyboard path into a visible, independently previewed legacy CodeMirror."""
from __future__ import annotations
import math
import re
import weakref
from html.parser import HTMLParser
from urllib.parse import urlsplit

from tools import markup_proof

OP='fill_native_markup'
TAG='native-markup-surface'
INDEX=52000
_DECLARED=weakref.WeakKeyDictionary()
_WATCHED=weakref.WeakSet()
SOURCE=r"""
(request)=>{
 const {samples,declared}=request;
 if(location.origin!=='https://preview.invalid'||innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1)return null;
 const reject='iframe,object,embed,dialog,[role=dialog],nav,[hidden],[inert],[aria-hidden=true],a[href]';
 const trap=/\b(?:password|secret|private key|api key|access token|credential|login|sign in|account|authentication|bank|payment|medical|patient|customer data)\b|密码|密钥|隐私|登录|凭证/i;
 const clean=x=>String(x||'').trim().replace(/\s+/g,' ');
 const semantic=/\bmarkdown(?:\s+live)?[\s-]+(?:editor|preview(?:er)?)\b|\b(?:editor|preview(?:er)?)\s+(?:for\s+)?markdown\b|Markdown\s*(?:编辑|预览|編輯|預覽)/i;
 const heads=Array.from(document.querySelectorAll('h1,h2,[role=heading]')).slice(0,50);
 const title=clean(document.title);
 const anchored=declared&&declared.path===location.pathname&&declared.stamp===performance.timeOrigin;
 if(trap.test(title)||!(anchored||semantic.test(title)||heads.some(e=>rect(e)&&semantic.test(clean(e.innerText))))||
    heads.some(e=>rect(e)&&trap.test(clean(e.innerText))))return null;
 function measurable(e, checkBlocked=true){
   if(!e||checkBlocked&&e.closest(reject))return false;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
      const s=getComputedStyle(n);
      if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.45)return false;
   }
   return true;
 }
 function rect(e, checkBlocked=true){
   if(!measurable(e,checkBlocked))return null;
   const r=e.getBoundingClientRect();
   if(![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.x<-.35||r.y<-.35||r.width<1||r.height<5||
      r.right>innerWidth+.35||r.bottom>innerHeight+.35)return null;
   const x=Math.max(0,r.x),y=Math.max(0,r.y),w=Math.min(innerWidth,r.right)-x,h=Math.min(innerHeight,r.bottom)-y;
   return [x,y,w,h];
 }
 function contains(a,b){
   return b[0]>=a[0]-.35&&b[1]>=a[1]-.35&&b[0]+b[2]<=a[0]+a[2]+.35&&b[1]+b[3]<=a[1]+a[3]+.35;
 }
 function overlap(a,b){
   return Math.min(a[0]+a[2],b[0]+b[2])-Math.max(a[0],b[0])>1&&
          Math.min(a[1]+a[3],b[1]+b[3])-Math.max(a[1],b[1])>1;
 }
 function linePoint(line,box,viewport){
   const blocked=reject+',input,textarea,button,select,summary,label,[role=button],[role=link],[contenteditable]:not([contenteditable=false]),.CodeMirror-widget,.CodeMirror-linewidget,[onclick],[onmousedown],[onpointerdown]';
   function within(b,x,y){return x>b[0]&&y>b[1]&&x<b[0]+b[2]&&y<b[1]+b[3];}
   function hit(x,y){
     if(!within(box,x,y)||!within(viewport,x,y))return null;
     const node=document.elementFromPoint(x,y);
     return node&&(node===line||line.contains(node))&&measurable(node)&&!node.closest(blocked)?[x,y]:null;
   }
   const walk=document.createTreeWalker(line,NodeFilter.SHOW_TEXT);
   for(let i=0,n;i<12&&(n=walk.nextNode());i++){
     if(!n.nodeValue?.trim()||!measurable(n.parentElement)||n.parentElement.closest(blocked))continue;
     const range=document.createRange();range.selectNodeContents(n);
     for(const r of Array.from(range.getClientRects()).slice(0,3)){
       if(![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.width<1||r.height<1)continue;
       for(const f of [.5,.25,.75]){
         const found=hit(r.x+r.width*f,r.y+r.height*.5);if(found)return found;
       }
     }
   }
   // Blank lines still have a real render box; never let a parent count as the hit.
   for(const offset of [5,10,18,32])for(const f of [.5,.3,.7]){
     const found=hit(box[0]+offset,box[1]+box[3]*f);if(found)return found;
   }
   return null;
 }
 function passiveForm(root,input){
   const form=root.closest('form');
   if(!form)return !input.form&&!input.hasAttribute('form');
   if(input.form!==form||['action','target','method','enctype','novalidate','rel'].some(k=>form.hasAttribute(k))||
      form.querySelector('button,input,select,a[href],iframe,[contenteditable]:not([contenteditable=false]),[role=button],[role=link]'))return false;
   const fields=Array.from(form.elements);
   if(fields.length!==2||!fields.includes(input))return false;
   const original=fields.find(x=>x!==input);
   const redirected=['form','formaction','formtarget','formmethod','formenctype','formnovalidate'];
   return original.tagName==='TEXTAREA'&&original.form===form&&!root.contains(original)&&form.contains(original)&&
      !redirected.some(k=>input.hasAttribute(k)||original.hasAttribute(k))&&
      (original.hidden||getComputedStyle(original).display==='none');
 }
 function key(e){
   if(e.id&&/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&document.getElementById(e.id)===e)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body&&p.length<7;n=n.parentElement){
      if(!n.parentElement||n.parentElement.children.length>999)return null;
      p.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
      if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 if(Array.from(document.querySelectorAll('input[type=password],input[type=email],input[autocomplete=username]')).some(e=>rect(e,false)))return null;
 const editors=Array.from(document.querySelectorAll('.CodeMirror')).filter(e=>rect(e));
 if(editors.length!==1)return null;
 const root=editors[0],ek=key(root);
 if(!ek||root.querySelector('form,input,select,iframe,[contenteditable]:not([contenteditable=false])'))return null;
 const list=Array.from(root.querySelectorAll('textarea'));
 const scroll=Array.from(root.querySelectorAll('.CodeMirror-scroll')), lines=Array.from(root.querySelectorAll('.CodeMirror-lines')),
       codes=Array.from(root.querySelectorAll('.CodeMirror-code'));
 if(list.length!==1||scroll.length!==1||lines.length!==1||codes.length!==1||
    !scroll[0].contains(lines[0])||!lines[0].contains(codes[0]))return null;
 const input=list[0], carrier=input.parentElement;
 if(!passiveForm(root,input)||input.disabled||input.readOnly||input.getAttribute('role')==='combobox'||
    !carrier||carrier===root||!(carrier.parentElement===root||carrier.parentElement?.parentElement===root)||
    scroll[0].contains(input)||carrier.querySelectorAll('textarea').length!==1||
    trap.test(clean(input.getAttribute('name')||input.getAttribute('aria-label')||input.getAttribute('placeholder'))))return null;
 const outer=rect(root), sb=scroll[0].getBoundingClientRect();
 if(!outer||![sb.x,sb.y,sb.right,sb.bottom].every(Number.isFinite))return null;
 const vx=Math.max(outer[0],sb.x),vy=Math.max(outer[1],sb.y);
 const viewport=[vx,vy,Math.min(outer[0]+outer[2],sb.right)-vx,Math.min(outer[1]+outer[3],sb.bottom)-vy];
 if(viewport[2]<120||viewport[3]<75||
    Math.abs(scroll[0].scrollTop)>1||Math.abs(scroll[0].scrollLeft)>1||
    scroll[0].scrollHeight>scroll[0].clientHeight+30)return null;
 let ls=Array.from(codes[0].querySelectorAll('.CodeMirror-line'));
 if(!ls.length){
   ls=Array.from(codes[0].querySelectorAll('pre')).filter(e=>e.closest('.CodeMirror-code')===codes[0]&&
       !e.parentElement?.closest('pre')&&!e.closest('.CodeMirror-linewidget,.CodeMirror-widget')&&rect(e));
 }
 if(!ls.length||ls.length>9||ls.some(e=>!rect(e)||!contains(viewport,rect(e))))return null;
 // Only read truly visible rendered lines, never the generated textarea value.
 const raw=ls.map(e=>String(e.textContent||'').replace(/\u200b/g,'').replace(/\u00a0/g,' ')).join('\n');
 const matched=Object.keys(samples).find(k=>samples[k]===raw)||null;
 const empty=!raw.trim();
 const forbidden=trap.test(raw)||/https?:\/\/|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}|[a-z0-9_-]{24,}|[^\x20-\x7e\r\n\t\u4e00-\u9fff]|[<>{}]|\b\d{5,}\b|(?:!?\[[^\]]*\]\s*\()/.test(raw);
 const demo=!!matched||(!empty&&raw.length<=180&&ls.length<=5&&!forbidden&&
    /^(?:#{1,3}\s+(?:hello(?: world)?|welcome|markdown(?: (?:editor|example|demo|preview))?|sample(?: (?:text|markdown))?|demo|example|new document|untitled(?: document)?)(?:[.! ]|$)|(?:type|write|enter|start writing) (?:some |your )?markdown\b)/i.test(raw));
 if(!empty&&!demo)return null;
 const candidates=[];
 for(const e of Array.from(document.querySelectorAll('main,section,article,div,[role=region]')).slice(0,900)){
   if(root.contains(e)||e.contains(root)||e.closest('.CodeMirror,form')||
      e.matches('textarea,input')||e.querySelector('textarea,input,form,[contenteditable]:not([contenteditable=false])'))continue;
   const words=[e.id,clean(e.getAttribute('aria-label')),...String(e.getAttribute('class')||'').split(/\s+/)];
   if(!words.some(w=>/^(?:preview|markdown[ -_]?preview(?:er)?|live[ -_]?preview|rendered[ -_]?markdown|markdown[-_]body|preview[-_]pane)$/i.test(w)))continue;
   const p=rect(e),k=key(e);
   if(!p||p[2]<110||p[3]<65||overlap(p,viewport)||!k||k===ek)continue;
   const z=document.elementFromPoint(p[0]+p[2]*.58,p[1]+p[3]*.44);
   if(z&&(z===e||e.contains(z)))candidates.push({p,k});
 }
 if(candidates.length!==1)return null;
 const top=rect(ls[0]);if(!top)return null;
 const point=linePoint(ls[0],top,viewport);
 if(!point)return null;
 return {kind:'native-markdown-editor',key:ek,previewKey:candidates[0].k,box:viewport,previewBox:candidates[0].p,
      point,stamp:performance.timeOrigin,focused:document.activeElement===input,empty,demo,matchedSample:matched};
}
"""

class EditorRejected(ValueError):
    pass

def _box(b):
    return (isinstance(b,(list,tuple)) and len(b)==4 and
            all(type(x) in (int,float) and math.isfinite(x) for x in b) and
            b[0]>=0 and b[1]>=0 and min(b[2:])>=5 and b[0]+b[2]<=1600+.35 and b[1]+b[3]<=1000+.35)

def _valid(r):
    if not isinstance(r,dict) or r.get('kind')!='native-markdown-editor':return False
    a,b=r.get('key'),r.get('previewKey')
    if not (isinstance(a,str) and isinstance(b,str) and a!=b and markup_proof.KEY.fullmatch(a) and markup_proof.KEY.fullmatch(b) and
        _box(r.get('box')) and _box(r.get('previewBox')) and
        type(r.get('stamp')) in (int,float) and math.isfinite(r['stamp']) and
        all(type(r.get(k)) is bool for k in ('focused','empty','demo')) and
        (r.get('matchedSample') is None or r['matchedSample'] in markup_proof.SAMPLES) and (r['empty'] or r['demo'])):return False
    x,y,w,h=r['box'];p,q,j,k=r['previewBox']
    if min(x+w,p+j)-max(x,p)>1 and min(y+h,q+k)-max(y,q)>1:return False
    at=r.get('point')
    return (isinstance(at,list) and len(at)==2 and all(type(t) in (int,float) and math.isfinite(t) for t in at) and
            x<at[0]<x+w and y<at[1]<y+h)

_ORIENT=re.compile(r'\bmarkdown(?:\s+live)?[\s-]+(?:editor|preview(?:er)?)\b|\b(?:editor|preview(?:er)?)\s+(?:for\s+)?markdown\b|Markdown\s*(?:编辑|预览|編輯|預覽)',re.I)
_SENSITIVE=re.compile(r'\b(?:password|secret|private key|api key|access token|credential|login|sign in|account|authentication|bank|payment|medical|patient|customer data)\b|密码|密钥|隐私|登录|凭证',re.I)

class _StaticTitle(HTMLParser):
    _ignored={'script','style','template','svg','math','noscript'}
    def __init__(self,text):
        super().__init__(convert_charrefs=True)
        self.bad=False;self.head=False;self.heads=0;self.body=False
        self.title=False;self.title_count=0;self.done=False;self.parts=[];self.guard=[]
        self.source_offsets=[0]
        for line in text.splitlines(keepends=True):self.source_offsets.append(self.source_offsets[-1]+len(line))
    def handle_starttag(self,t,attrs):
        if self.guard:
            if t in self._ignored:self.guard.append(t)
            return
        if self.title:
            self.bad=True
            return
        if t in self._ignored:
            self.guard.append(t)
            return
        if t=='head':
            self.heads+=1
            if self.heads!=1 or self.body:self.bad=True
            self.head=True
        elif t=='body':
            self.body=True
            if self.head:self.bad=True
        elif t=='title':
            self.title_count+=1
            line,col=self.getpos()
            if attrs or not self.head or self.body or self.title_count!=1 or self.source_offsets[line-1]+col>8192:
                self.bad=True
            self.title=True
    def handle_endtag(self,t):
        if self.guard:
            if self.guard[-1]==t:self.guard.pop()
            return
        if t=='title':
            if not self.title:self.bad=True
            self.done=True;self.title=False
        elif self.title:self.bad=True
        elif t=='head':
            if not self.head:self.bad=True
            self.head=False
    def handle_startendtag(self,t,attrs):
        if self.title or not self.guard and t in ('title','head','body'):self.bad=True
    def handle_data(self,text):
        if self.title and not self.bad:
            self.parts.append(text)
            if sum(map(len,self.parts))>150:self.bad=True
    def handle_comment(self,text):
        if self.title:self.bad=True

def _declared_title(raw):
    if type(raw) is not bytes or not 10<=len(raw)<=1_500_000:return None
    try:
        text=raw.decode('utf-8-sig')
        if '\x00' in text:return None
        p=_StaticTitle(text);p.feed(text);p.close()
        title=' '.join(''.join(p.parts).split())
        if (p.bad or p.heads!=1 or p.head or p.title_count!=1 or p.title or not p.done or
            not 1<=len(title)<=140 or _SENSITIVE.search(title) or
            re.search(r'[{}<>$%]|https?:|[\w.+-]+@[\w.-]+',title,re.I) or not _ORIENT.search(title)):
            return None
        return title
    except (UnicodeError,ValueError,IndexError):return None

def _watch(page):
    if page in _WATCHED:return
    ref=weakref.ref(page)
    def navigated(frame):
        p=ref()
        if p is not None and frame==p.main_frame:_DECLARED.pop(p,None)
    page.on('framenavigated',navigated)
    _WATCHED.add(page)

def bind_declared(page, original_html: bytes):
    """Bind a verified snapshot's original HTML, never HTML supplied by the active page."""
    _DECLARED.pop(page,None)
    if _declared_title(original_html) is None:return False
    url=str(page.url)
    try:u=urlsplit(url)
    except ValueError:return False
    if u.scheme!='https' or u.netloc!='preview.invalid':return False
    try:
        _watch(page)
        stamp=page.evaluate('()=>performance.timeOrigin')
    except Exception:return False
    if str(page.url)!=url or type(stamp) not in (int,float) or not math.isfinite(stamp):return False
    _DECLARED[page]={'url':url,'path':u.path or '/','stamp':stamp}
    return True

def observe(page):
    try:u=urlsplit(str(page.url))
    except (TypeError,ValueError):return None
    if u.scheme!='https' or u.netloc!='preview.invalid':
        _DECLARED.pop(page,None);return None
    a=_DECLARED.get(page)
    if a and a['url']!=str(page.url):_DECLARED.pop(page,None);a=None
    arg={'path':a['path'],'stamp':a['stamp']} if a else None
    r=page.evaluate(SOURCE,{'samples':markup_proof.SAMPLES,'declared':arg})
    if a and isinstance(r,dict) and r.get('stamp')!=a['stamp']:_DECLARED.pop(page,None)
    return r if _valid(r) else None

def candidate_rows(page):
    r=observe(page)
    if not r:return []
    return [dict(i=INDEX,id=r['key'],tag=TAG,type=TAG,label='Visible Markdown editor',
                 hint='',form=False,box=r['box'],point=r['point'],markupKey=r['key'],
                 markupPreviewKey=r['previewKey'],markupId=r['key'],markupPreviewId=r['previewKey'],
                 markupBasis='paired-native-markup-editor')]

def _near(a,b):
    return _box(a) and _box(b) and max(abs(x-y) for x,y in zip(a,b))<=7

def _same(a,b):
    return bool(a and b and a['key']==b['key'] and a['previewKey']==b['previewKey'] and a['stamp']==b['stamp'] and
                _near(a['box'],b['box']) and _near(a['previewBox'],b['previewBox']))

def _bind(page,row,value):
    if not isinstance(row,dict) or value not in markup_proof.SAMPLES:raise EditorRejected('native_markup_invalid_probe')
    r=observe(page)
    if (not r or row.get('i')!=INDEX or row.get('tag')!=TAG or row.get('markupKey')!=r['key'] or
        row.get('markupPreviewKey')!=r['previewKey'] or row.get('id')!=r['key'] or not _near(row.get('box'),r['box'])):
        raise EditorRejected('native_markup_surface_changed')
    return r

def apply(page,row,value):
    begin=_bind(page,row,value); url=page.url
    if begin['matchedSample']==value:raise EditorRejected('native_markup_probe_already_visible')
    page.mouse.click(*begin['point'])
    now=observe(page)
    if page.url!=url or not _same(begin,now) or not now['focused'] or now['matchedSample']!=begin['matchedSample']:
        raise EditorRejected('native_markup_editor_not_natively_focused')
    # No hidden focusing, clipboard, app setters, direct fill, Enter, or navigation.
    page.keyboard.press('Control+A')
    now=observe(page)
    if page.url!=url or not _same(begin,now) or not now['focused'] or now['matchedSample']!=begin['matchedSample']:
        raise EditorRejected('native_markup_selection_escaped')
    page.keyboard.insert_text(markup_proof.SAMPLES[value])
    for _ in range(4):
        now=observe(page)
        if page.url!=url or not _same(begin,now) or not now['focused']:
            raise EditorRejected('native_markup_edit_context_changed')
        if now['matchedSample']==value:return True
        page.wait_for_timeout(70)
    raise EditorRejected('native_markup_visible_lines_not_confirmed')

def hover(page,row,value):
    begin=_bind(page,row,value);url=page.url
    page.mouse.move(*begin['point'])
    live=observe(page)
    if page.url!=url or not _same(begin,live) or live['matchedSample']!=begin['matchedSample']:
        raise EditorRejected('native_markup_hover_changed_source')
    return True
