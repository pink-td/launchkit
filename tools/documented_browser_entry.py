"""Recognize a narrowly documented official Pages product entry; no runtime admission."""
from hashlib import sha256
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit

ENTRY='docs/index.html'
CAP=320000
REPO=re.compile(r'([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,95})')
URL=re.compile(r'https://[^\s<>()\[\]"\x60]+',re.I)
SIDE_ENTRY=re.compile(r'\[([^\]\n]{1,95})\]\(([^)\n]{1,160})\)')
LOCAL=re.compile(r'(?im)^(?:\s{0,5}(?:[-*+] |[1-9]\d?\. ))?\s*(?:to (?:run|launch|use|start) (?:it )?locally,?\s+|locally:?\s+)?(?:open|launch|run|view)\s+`?(?:\./)?docs/index\.html`?(?=[\s.,!?)]|$)')
PUBLISH=re.compile(r'(?i)\b(?:deploy(?:ed|ing)?|publish(?:ed|ing)?|serv(?:e|ed|ing)|host(?:ed|ing)?|deployment|publish source)\b[^\n]{0,125}(?<![A-Za-z0-9_./-])/docs(?![A-Za-z0-9_./-])')
SOURCE=re.compile(r'(?im)^\s*(?:[-*+]\s*)?(?:\*\*)?(?:pages (?:source|folder)|source folder|folder|publish directory|publish folder)(?:\*\*)?\s*:\s*`?/docs`?(?=\s|$)')
AUX=re.compile(r'\b(?:story\s*book|api\s*(?:documentation|reference)|component\s*(?:gallery|showcase|playground)|test\s*(?:suite|harness|runner)|documentation\s+site|example\s+gallery|demo\s+(?:gallery|selector|index)|sign[ -]?in|log[ -]?in|shell\s+placeholder|coming soon)\b',re.I)
EXAMPLE=re.compile(r'\b(?:demo(?:nstration)?s?|examples?|playground|sample apps?)\b',re.I)
AUTH=re.compile(r'\b(?:password|credential|log[ -]?in|sign[ -]?in|authenticate|payment|billing|token)\b',re.I)
PATH=re.compile(r'(?:\./)?(?:[A-Za-z0-9_@-][A-Za-z0-9_@.-]{0,65}/){0,7}[A-Za-z0-9_@-][A-Za-z0-9_@.-]{0,65}\.(?:js|mjs)',re.I)
VOID=frozenset(('area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'))
HIDE=frozenset(('template','noscript','script','style','head','nav','footer','iframe','pre','code','dialog'))
CONTROL=frozenset(('input','textarea','select','button'))


def _decode(x):
    if isinstance(x,bytes) and 0<len(x)<=CAP:
        return x.decode('utf-8-sig')
    if isinstance(x,str) and 0<len(x)<=CAP and len(x.encode('utf-8'))<=CAP:
        return x
    raise ValueError()


def _title(s):
    s=' '.join(s.split())
    return s if 3<=len(s)<=110 and len([c for c in s if c.isalpha()])>=3 and not AUX.search(s) and not re.fullmatch(r'(?i)(?:vite(?: \+ react)?(?: app)?|react app|hello world|starter(?: app| project)?|index|example|demo|docs)',s) else None


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[];self.titles=[];self.scripts=[];self.controls=[];self.active={};self.bad=False;self.steps=0
    def handle_starttag(self,tag,attrs):
        self.steps+=1
        if self.steps>5000 or len(self.stack)>80:raise ValueError()
        d=dict(attrs)
        if tag in CONTROL|{'script','title'} and len(d)!=len(attrs):
            self.bad=True;return
        inert=any(q[0] in ('template','noscript') for q in self.stack)
        hidden=inert or any(q[1] for q in self.stack) or tag in HIDE or 'hidden' in d or 'inert' in d or d.get('aria-hidden')=='true'
        css=(d.get('style') or '').lower()
        classes=set((d.get('class') or '').lower().split())
        hidden=hidden or bool(classes&{'hidden','visually-hidden','sr-only'}) or bool(re.search(r'(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?:\s|;|$))',css))
        if tag=='input' and not hidden and d.get('type','').lower()=='password':self.bad=True
        if tag=='base' and not inert:self.bad=True
        if tag=='script' and not inert and not any(q[0] in ('pre','code','iframe') for q in self.stack):
            src=d.get('src')
            if isinstance(src,str) and PATH.fullmatch(src) and (d.get('type') or '').lower() in ('','module','text/javascript','application/javascript'):
                self.scripts.append('docs/'+src.removeprefix('./'))
        if tag=='title' and not inert:
            if not self.titles:self.titles.append('')
            else:self.bad=True
        if tag in CONTROL and not hidden and 'disabled' not in d and 'readonly' not in d:
            typ=(d.get('type') or ('text' if tag=='input' else '')).lower()
            initial=' '.join((d.get(k) or '') for k in ('aria-label','title','placeholder','name','id')).strip()
            if AUTH.search(initial):self.bad=True
            if tag!='input' or typ in ('text','range','number','search','checkbox','radio','color'):
                if tag=='button':self.active[len(self.stack)]=[tag,initial]
                else:self.controls.append((tag,typ,initial))
        if tag not in VOID:self.stack.append((tag,hidden))
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:self.handle_endtag(tag)
    def handle_endtag(self,tag):
        n=next((i for i in range(len(self.stack)-1,-1,-1) if self.stack[i][0]==tag),None)
        if n is None:return
        if tag=='button' and n in self.active:
            _,text=self.active.pop(n)
            self.controls.append(('button','',text))
        for j in list(self.active):
            if j>=n:del self.active[j]
        del self.stack[n:]
    def handle_data(self,text):
        if self.stack and self.stack[-1][0]=='title' and self.titles:
            self.titles[-1]+=text[:160]
        for v in self.active.values():
            if len(v[1])<150:v[1]+=' '+text[:100]


def _author_url(text,owner,project):
    for candidate in URL.findall(text):
        try:
            u=urlsplit(candidate.rstrip('.,;'))
            if (u.scheme=='https' and u.netloc.lower()==owner.lower()+'.github.io' and
                u.path in ('/'+project,'/'+project+'/') and not u.query and not u.fragment):return True
        except ValueError:continue
    return False


def _docs_publishing(text):
    if PUBLISH.search(text):return True
    if not re.search(r'\bGitHub Pages\b',text,re.I):return False
    if SOURCE.search(text):return True
    # GitHub setup prose often puts Branch and Folder on the same
    # numbered Markdown step. Only evidence of an exact /docs source.
    for l in text.splitlines()[:400]:
        q=l.replace('**','').replace(chr(96),'').strip()
        if re.fullmatch(r'(?:[1-9]\d?\.\s+)?Set\s+(?:Branch:\s*[A-Za-z0-9_./-]{1,60}\s+(?:and|,)\s+)?Folder:\s*/docs[.!]?',q,re.I):
            return True
    return False


def _competing(text,paths):
    other=set()
    for label,link in SIDE_ENTRY.findall(text):
        if not EXAMPLE.search(label+' '+link):continue
        candidate=link.removeprefix('./').lstrip('/')
        if candidate!=ENTRY and (candidate in paths or candidate.lower().endswith(('.html','.htm')) or
                                 re.match(r'^(?:examples?|demos?|playgrounds?)/',candidate,re.I) or
                                 re.match(r'^https?://[^/]+/[^#?]{1,110}',link,re.I)):other.add(candidate)
    menus=[v for v in text.splitlines() if re.match(r'^\s{0,4}#{1,4}\s+',v) and
           re.search(r'\b(?:examples|demos|component showcase|playgrounds)\b',v,re.I)]
    return len(other)>=2 or bool(other and menus)


def recognize(repo,readme,entries,read):
    """Return evidence to rank docs/index.html only; callers retain all safety gates."""
    try:
        if not isinstance(repo,str) or (m:=REPO.fullmatch(repo)) is None or m[2] in ('.','..') or not callable(read):return {}
        if not isinstance(entries,(set,frozenset,list,tuple,dict)) or not 1<=len(entries)<=512 or ENTRY not in entries:return {}
        text=_decode(readme)
        text=re.sub(r'<!--.*?-->','',text,flags=re.S)
        # Evidence only, never execute README snippets or follow links.
        if not _author_url(text,m[1],m[2]) or not LOCAL.search(text) or not _docs_publishing(text) or _competing(text,entries):return {}
        page=read(ENTRY); html=_decode(page)
        check=_Page();check.feed(html);check.close()
        title=_title(check.titles[0]) if len(check.titles)==1 else None
        if check.bad or not title or not check.scripts or len(check.scripts)>12 or not 1<=len(check.controls)<=80:return {}
        native=[(t,k,' '.join(l.split())) for t,k,l in check.controls if
                (t!='button' or l.strip()) and not AUTH.search(l)]
        if len(native)<2 or len(set((t,k,l.casefold()) for t,k,l in native))<2:return {}
        present=0
        for path in set(check.scripts):
            b=read(path)
            if isinstance(b,bytes) and 0<len(b)<=CAP and b.strip():present+=1
        if not present:return {}
        return {ENTRY:{'scope':'documented-official-pages-entry/v1','entry':ENTRY,
                'readmeSha256':sha256(readme if isinstance(readme,bytes) else readme.encode('utf-8')).hexdigest(),
                'htmlSha256':sha256(page if isinstance(page,bytes) else page.encode('utf-8')).hexdigest(),
                'officialPagesProjectPath':True,'documentedLocalOpen':True,'documentedDocsPublishing':True,
                'nativeControlCount':len(native),'committedLocalScripts':present,'runtimeReadinessProved':False}}
    except (OSError,ValueError,LookupError,TypeError,RecursionError):
        return {}
