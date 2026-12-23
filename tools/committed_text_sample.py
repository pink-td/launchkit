"""Optional native reset of a uniquely bound committed author example."""
from __future__ import annotations

import hashlib
from html.parser import HTMLParser
import math
import re
import unicodedata

from tools.native_palette_action import URL, _element

_LIMIT = 512 * 1024
_ID = re.compile(r"[A-Za-z][A-Za-z0-9_.:-]{0,63}\Z")
_TITLE = re.compile(r"\b(?:word counter|word count(?:er)?|character counter|text stat(?:s|istics)|text counter|word and character count(?:er)?)\b", re.I)
_PLACE = re.compile(
    r"(?:start typing(?: here)?(?: or paste your text)?|(?:type|enter|paste) (?:or paste )?(?:your )?text(?: here| to count(?: words| characters)?)?|text to count)(?:[.!]|\.\.\.|\u2026)?\Z",
    re.I,
)
_RISK = re.compile(
    r"(?:https?[:/]|www\.|mailto:|[\w.+-]+@[\w.-]+|(?<!\w)\d{4,}|"
    r"\b(?:password|passphrase|credential|api[ _-]?key|access[ _-]?token|secret|private[ _-]?key|seed phrase|"
    r"credit card|social security|phone number|bank account|sign[ -]?(?:in|up)|login|upload|"
    r"encryp\w*|crypt\w*|bitcoin|wallet|prompt|home address)\b)",
    re.I,
)
_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
_BLOCK = frozenset("form iframe template noscript select option svg math object embed dialog".split())
_ATTR = frozenset("id class placeholder rows cols aria-label aria-describedby spellcheck autocomplete".split())


class CommittedSampleRejected(RuntimeError):
    """A native reset started but the session no longer has certified startup conditions."""


class _Stop(Exception):
    pass


class _Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.active=None
        self.inside=None
        self.fields=[]
        self.headings=[]
        self.restricted=[]
        self.tags=0
        self.script=None
        self.scripts=[]

    def handle_starttag(self, tag, attrs):
        self.tags+=1
        if self.tags>6000 or self.active is not None:
            raise _Stop()
        if len(attrs)>30 or len(set(k for k,_ in attrs))!=len(attrs):
            raise _Stop()
        a=dict(attrs)
        if tag=="script":
            if self.script is not None:
                raise _Stop()
            suitable=(not self.restricted and not a.get("src") and
                      ("type" not in a or a["type"] in ("","text/javascript","application/javascript","module")))
            self.script=(suitable,[])
        if tag in _BLOCK and tag not in _VOID:
            self.restricted.append(tag)
        if tag=="input" and a.get("type","").lower() in ("password","file","email","tel"):
            raise _Stop()
        if tag in ("title","h1","h2") and not self.restricted:
            if self.inside:
                raise _Stop()
            self.inside=(tag,[])
        if tag=="textarea":
            if self.restricted or self.inside or self.fields:
                raise _Stop()
            if any(k not in _ATTR or v is None or len(v)>180 or _RISK.search(v) for k,v in attrs):
                raise _Stop()
            if not _ID.fullmatch(a.get("id","")) or not _PLACE.fullmatch(a.get("placeholder","")):
                raise _Stop()
            if a.get("autocomplete","off").lower()!="off":
                raise _Stop()
            self.active=(a,[])

    def handle_startendtag(self,tag,attrs):
        if tag not in _VOID:
            raise _Stop()
        self.handle_starttag(tag,attrs)

    def handle_endtag(self,tag):
        if self.active is not None:
            if tag!="textarea":
                raise _Stop()
            attrs,pieces=self.active
            self.active=None
            self.fields.append((attrs,''.join(pieces)))
            return
        if tag=="script" and self.script is not None:
            suitable,pieces=self.script
            self.script=None
            if suitable:
                self.scripts.append(''.join(pieces))
        if tag=="textarea":
            raise _Stop()
        if tag in _BLOCK and tag not in _VOID:
            if not self.restricted or self.restricted[-1]!=tag:
                raise _Stop()
            self.restricted.pop()
        if self.inside and self.inside[0]==tag:
            self.headings.append(' '.join(''.join(self.inside[1]).split()))
            self.inside=None

    def handle_data(self,text):
        if self.active is not None:
            self.active[1].append(text)
        elif self.script is not None:
            self.script[1].append(text)
        elif self.inside is not None:
            self.inside[1].append(text)

    def handle_comment(self,text):
        if self.active is not None:
            raise _Stop()

    def handle_pi(self,data):
        raise _Stop()

    def unknown_decl(self,data):
        raise _Stop()



def _ordinary(value):
    return (12<=len(value.encode('utf-8'))<1024 and len(value.split())>=3 and not _RISK.search(value) and
            all(c in '\n\t' or unicodedata.category(c)[0] in 'LMNPZ' for c in value))


_WORD=re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*")
_OPER=re.compile(r"===|!==|=>|\+\+|--|[+\-*/%&|^]=|==|!=|<=|>=|\?\.")
_EXPR=frozenset(("(","[","{",",",":",";","=","=>","return","case","throw","?","!","+","-","*","%","&","|","^"))
_SAMPLE=frozenset(("sampleText","exampleText","defaultText"))


def _tokens(source):
    if len(source)>180000 or "<!--" in source or "-->" in source:
        raise _Stop()
    n=len(source)

    def scan(i,depth=0,embedded=False):
        if depth>12:
            raise _Stop()
        out=[]
        braces=0
        while i<n:
            c=source[i]
            if c.isspace():
                i+=1
                continue
            if source.startswith('//',i):
                i+=2
                while i<n and source[i] not in '\r\n\u2028\u2029':
                    i+=1
                continue
            if source.startswith('/*',i):
                j=source.find('*/',i+2)
                if j<0:raise _Stop()
                i=j+2
                continue
            if embedded and c=='}' and not braces:
                return out,i+1
            if c in ("'",'"','\x60'):
                q=c;start=i+1;i=start;plain=True
                while i<n and source[i]!=q:
                    if source[i]=='\\':
                        i+=2;plain=False
                    elif q=='\x60' and source.startswith('$'+'{',i):
                        _,i=scan(i+2,depth+1,True);plain=False
                    elif q!='\x60' and source[i] in '\r\n\u2028\u2029':
                        raise _Stop()
                    else:
                        i+=1
                if i>=n:raise _Stop()
                out.append(("template" if q=='\x60' else "string",source[start:i]) if plain else ("opaque",""))
                i+=1
                continue
            if c=='/' and (not out or out[-1][1] in _EXPR):
                i+=1;bracket=False
                while i<n and source[i] not in '\r\n\u2028\u2029':
                    if source[i]=='\\':
                        i+=2;continue
                    if source[i]=='/' and not bracket:break
                    if source[i]=='[':bracket=True
                    elif source[i]==']':bracket=False
                    i+=1
                if i>=n or source[i]!='/':raise _Stop()
                i+=1
                flags=_WORD.match(source,i)
                if flags:i=flags.end()
                out.append(("opaque",""))
                continue
            m=_WORD.match(source,i)
            if m:
                out.append(("word",m[0]));i=m.end();continue
            m=_OPER.match(source,i)
            if m:
                out.append(("punct",m[0]));i=m.end();continue
            if c=='{':braces+=1
            if c=='}':braces-=1
            if braces<0:raise _Stop()
            out.append(("punct",c));i+=1
        if embedded or braces or len(out)>22000:raise _Stop()
        return out,i
    return scan(0)[0]


def _runtime_sample(scripts,identifier):
    if not scripts or len(scripts)>18:return None
    try: sequences=[_tokens(x) for x in scripts]
    except _Stop:return None
    w=lambda x:("word",x)
    t=lambda x:("punct",x)
    alias=[]; examples=[]; depth=[]
    for si,tokens in enumerate(sequences):
        block=0;top=[]
        for i,token in enumerate(tokens):
            top.append(block==0)
            block+=int(token==t('{'))-int(token==t('}'))
            if not top[-1] or token!=w('const') or i+4>=len(tokens):continue
            name=tokens[i+1]
            if name[0]!="word" or tokens[i+2]!=t('='):continue
            if tokens[i+3:i+10]==[w('document'),t('.'),w('getElementById'),t('('),
                                  ('string',identifier),t(')'),t(';')]:
                alias.append((si,i,name[1]))
            if name[1] in _SAMPLE and tokens[i+3][0]=='template' and tokens[i+4]==t(';'):
                examples.append((si,i,name[1],tokens[i+3][1]))
        depth.append(top)
    if len(alias)!=1 or len(examples)!=1:return None
    si,ai,alias_name=alias[0]
    ei,ex,sample,value=examples[0]
    if si!=ei or alias_name==sample or alias_name in ('document','window','globalThis') or not _ordinary(value):return None
    uses=nested=0
    for current,tokens in enumerate(sequences):
        for i,token in enumerate(tokens):
            if token in (w(alias_name),w(sample)) and i and tokens[i-1] in map(w,('const','var','let','function','class')):
                if (current,i-1) not in ((si,ai),(si,ex)):return None
            if token==w("document") and i and tokens[i-1] in map(w,("const","var","let","function","class")):
                return None
            if token!=w(alias_name):continue
            tail=tokens[i+1:i+4]
            if tail in ([t('['),('string','value'),t(']')],[t('['),('string','defaultValue'),t(']')]):
                return None
            if tail[:2] not in ([t('.'),w('value')],[t('.'),w('defaultValue')]) or i+3>=len(tokens):
                continue
            op=tokens[i+3]
            if (i and tokens[i-1] in (t('++'),t('--'))) or op in map(t,('+=','-=','*=','/=','%=','&=','|=','^=','++','--')):
                return None
            if op==t('='):
                if current!=si or tail[1]!=w('value') or i<=max(ai,ex) or i+5>=len(tokens) or tokens[i+5]!=t(';'):
                    return None
                if depth[current][i]:
                    if tokens[i+4]!=w(sample):return None
                    uses+=1
                else:
                    if tokens[i+4] not in (w(sample),('string','')):return None
                    nested+=1
                    if nested>3:return None
    return value if uses==1 else None


def _example(html):
    if type(html) is not bytes or not 1<=len(html)<=_LIMIT:
        return None
    try:
        doc=_Document();doc.feed(html.decode('utf-8-sig'));doc.close()
        if doc.active is not None or doc.inside or doc.restricted or len(doc.fields)!=1 or len(doc.headings)>10:
            return None
        if (any(_RISK.search(s) for s in doc.headings) or
            not any(_TITLE.search(s) and len(s)<=140 for s in doc.headings)):
            return None
        attrs,raw=doc.fields[0]
        value=raw.replace('\r\n','\n').replace('\r','\n')
        if value.startswith('\n'):
            value=value[1:]
        if not _ordinary(value):
            return None
        return attrs['id'],attrs['placeholder'],value,_runtime_sample(doc.scripts,attrs['id'])
    except (UnicodeError,_Stop,ValueError):
        return None


_CHECK = r"""(e,p)=>{
 if(location.href!==p.url||window!==window.top||!e.isConnected||!(e instanceof HTMLTextAreaElement)||
    e.id!==p.id||e.getAttribute('placeholder')!==p.placeholder||e.form||e.disabled||e.readOnly||
    e.closest('form,nav,dialog,[role=dialog],[inert],[hidden],[aria-hidden=true],a[href]')||
    e.hasAttribute('autofocus')||e.hasAttribute('name')||e.hasAttribute('form')||e.hasAttribute('contenteditable')||
    document.querySelectorAll('textarea').length!==1||e.defaultValue!==p.original||
    (!p.after&&e.value!==p.original&&!(typeof p.alternate==='string'&&e.value===p.alternate))||
    (p.after&&e.value!=='')||(!p.after&&document.activeElement===e))return null;
 const b=e.getBoundingClientRect(),s=getComputedStyle(e);
 if(b.width<12||b.height<12||b.left<0||b.top<0||b.right>innerWidth||b.bottom>innerHeight||
    s.visibility!=='visible'||s.display==='none'||Number(s.opacity)<.8||
    document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)!==e)return null;
 return performance.timeOrigin;
}"""


def _observe(page):
    from tools.text_metrics_widgets import observe
    return observe(page)


def _zero(m):
    return isinstance(m,dict) and (m.get('value')=='0' or type(m.get('value')) is int and m['value']==0)


def prepare(page,html:bytes):
    """Reset only the exact author default, before evidence begins; disclose no text."""
    built=_example(html)
    url=page.url
    if not built or not isinstance(url,str) or not URL.fullmatch(url):
        return None
    identifier,placeholder,original,alternate=built
    payload=dict(url=url,id=identifier,placeholder=placeholder,original=original,alternate=alternate,after=False)
    element=None
    started=False
    try:
        element=_element(page,'id:'+identifier)
        stamp=element.evaluate(_CHECK,payload)
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or page.url!=url:
            return None
        started=True
        element.fill('',timeout=1250)
        page.wait_for_timeout(230)
        if element.evaluate(_CHECK,dict(payload,after=True))!=stamp or page.url!=url:
            raise CommittedSampleRejected('committed_sample_original_document_or_field_changed')
        after=_observe(page)
        metrics=after.get('metrics') if isinstance(after,dict) else None
        if (not isinstance(metrics,list) or len(metrics)!=2 or not all(_zero(m) for m in metrics) or
            not isinstance(after.get('input'),dict) or after['input'].get('key')!='id:'+identifier or
            after['input'].get('value')!='' or after.get('stamp')!=stamp or page.url!=url):
            raise CommittedSampleRejected('committed_sample_native_zero_unverified')
    except CommittedSampleRejected:
        raise
    except Exception:
        # Do not expose Playwright exception messages that may echo original text.
        if started:
            raise CommittedSampleRejected('committed_sample_native_reset_failed') from None
        return None
    finally:
        if element is not None:
            try:element.dispose()
            except Exception:pass
    return dict(sampleSourceSha256=hashlib.sha256(html).hexdigest(), defaultCleared=True,
                source='committed-static-textarea',readoutReset=True)
