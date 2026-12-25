"""Identify a plausible real, offline product document before asking it to act.

A deployment declaration is not a deployable page. Inventory is read only,
bounded, and never interprets project commands, expands Compose, or runs CI.
"""
import ast
from html.parser import HTMLParser
import json
import posixpath
import re
from urllib.parse import unquote, urlsplit

MAX_PAGE_READ = 196608
MAX_CANDIDATES = 96
DEPLOY = re.compile(r'(?:^|/)(?:compose|docker-compose)(?:\.[a-z0-9_-]+)?\.ya?ml$',re.I)
LOCK = {'package-lock.json','npm-shrinkwrap.json','pnpm-lock.yaml','yarn.lock','bun.lock','bun.lockb'}
SERVER = {'manage.py','asgi.py','wsgi.py','Gemfile','composer.json','pom.xml','Dockerfile','Procfile'}
OUTPUT = {'dist','build','out','_site','site','www'}
PUBLIC_ASSETS = OUTPUT | {'public','static'}
PUBLIC_REFERENCE = re.compile(
    r'^(?P<status>400|401|403|404|410|500|503)(?:[._-][a-z]{2,3}(?:[-_][a-z]{2,8})?)?$|'
    r'^(?:privacy|terms|tos|legal)(?:[._-][a-z]{2,3}(?:[-_][a-z]{2,8})?)?$', re.I)
SOFT = {'demo','demos','example','examples','sample','samples','playground','doc','docs','documentation','guide','guides'}
HARD = re.compile(r'^(?:proto(?:type)?(?:s|[-_.]?(?:ui|page|site))?|mock-?up(?:s)?|story-?book|design-mock)(?:[-_.][a-z0-9-]+)?$',re.I)
LITERATE = {'code','pre','textarea','samp','kbd','template','style','script','noscript','xmp'}
STRONG = re.compile(r'\{%\s*(?:extends|include|load|url|block|endblock|csrf_token|for|endfor|if|endif|assign|paginate|render)\b[^{}%]{0,240}%\}|<%[=#-]?[^<>]{1,160}%>|<\?php\b',re.I)
WEAK = re.compile(r'\{\{\s*[A-Za-z_$][\w.$ -]{0,72}(?:\|[^{}]{1,54})?\s*\}\}')
BUNDLE_MARK = re.compile(r"(?im)^\s*@@(?:include|loop|if|for)\s*[(]|<!--\s*(?:#include\s+(?:virtual|file)|<include\b|include\s*[:(])")
FRAGMENT_FOLDERS = {'templates','partials','views','fragments','components','snippets','layouts'}
LEGAL_DOCUMENT = re.compile(r"^(?:tos|terms[-_.](?:of[-_.])?(?:service|use)|terms[-_.]and[-_.]conditions|privacy[-_.](?:policy|notice)|cookie[-_.]policy|legal[-_.]notice|eula)(?:[-_.](?:example|sample|template))?$",re.I)
TEST_MARKUP = re.compile(r'(?:\bselenium[.]base\b|openqa[.]org/profiles/test-case|\bdata-test-report\b)',re.I)
APP_HINT = re.compile(r'\b(?:open|launch|use|run|try|start|live|product|application|self-contained|works offline)\b|打开|启动|在线使用|产品|应用',re.I)
HTML_LINK = re.compile(r'\[[^\]\n]{1,100}\]\(\s*(<?[^)\s>]+>?)\s*\)',re.I)


def clean_link(value):
    try:
        u=urlsplit(value.strip('<>'))
        if u.scheme or u.netloc:return None
        s=unquote(u.path).lstrip('/').removeprefix('./')
    except ValueError:return None
    if not s.lower().endswith('.html') or len(s)>180 or '..' in s.split('/'):return None
    return s


class Markup(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.literal=0;self.script=False;self.meta_refresh=False;self.strong=0;self.weak=0;self.input_surface=0

    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if not self.literal:
            if tag=='script':
                kind=(attrs.get('type') or '').lower()
                self.script |= kind in ('','module','application/javascript','text/javascript')
            if tag=='meta' and (attrs.get('http-equiv') or '').lower()=='refresh':
                self.meta_refresh=True
            if tag in ('canvas','input','select','button','video','svg') or 'contenteditable' in attrs:
                self.input_surface+=1
            for key in ('src','href','action'):
                val=attrs.get(key) or ''
                if STRONG.search(val):self.strong+=1
        if tag in LITERATE or 'contenteditable' in attrs and (attrs['contenteditable'] or '').lower()!='false':
            self.literal+=1
            self._literal_tags=getattr(self,'_literal_tags',[])+[tag]

    def handle_endtag(self, tag):
        tags=getattr(self,'_literal_tags',[])
        if tags and tag==tags[-1]:
            tags.pop();self.literal-=1

    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        self.handle_endtag(tag)

    def handle_data(self, text):
        if not self.literal:
            self.strong+=len(STRONG.findall(text))
            self.weak+=len(WEAK.findall(text))

    def handle_pi(self, text):
        if not self.literal and re.match(r'php(?:\s|$)',text,re.I):
            self.strong+=1

    def handle_comment(self, text):
        if not self.literal and re.match(r'\s*(?:<include\b|include\s*[:(])',text,re.I):
            self.strong+=1


def _read(snapshot,path,n):
    return snapshot.peek(path,n).decode('utf-8-sig','replace')


def _routed_templates(snapshot,paths):
    """Read literal route-to-template declarations, never import the project."""
    bound={}
    tested=0
    for path in paths:
        parts=path.split('/')
        if (len(parts)>3 or parts[-1] not in ('app.py','main.py','server.py','routes.py','views.py','wsgi.py') or
                any(x.lower() in SOFT or HARD.match(x) for x in parts[:-1]) or snapshot.files[path].file_size>64000):
            continue
        tested+=1
        if tested>12:break
        try:
            tree=ast.parse(snapshot.peek(path,64000).decode('utf-8-sig'))
        except (OSError,ValueError,SyntaxError,RecursionError):
            continue
        # A route plus the framework's exact imported rendering function
        # binds a file through author code. A filename or braces alone don't.
        imported={x.asname or x.name for node in tree.body
                  if isinstance(node,ast.ImportFrom) and node.module=='flask' and node.level==0
                  for x in node.names if x.name=='render_template'}
        if not imported:
            continue
        base=posixpath.join(path.rpartition('/')[0],'templates')
        for node in tree.body[:100]:
            if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
            if not any(isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and
                       d.func.attr in ('route','get','post') and d.args and
                       isinstance(d.args[0],ast.Constant) and isinstance(d.args[0].value,str) and
                       d.args[0].value.startswith('/') for d in node.decorator_list):
                continue
            for response in node.body[:80]:
                v=response.value if isinstance(response,ast.Return) else None
                if (not isinstance(v,ast.Call) or not isinstance(v.func,ast.Name) or
                        v.func.id not in imported or not v.args or not isinstance(v.args[0],ast.Constant)):
                    continue
                name=v.args[0].value
                if (not isinstance(name,str) or re.fullmatch(r'(?:[A-Za-z0-9_-]{1,50}/){0,4}[A-Za-z0-9_.-]{1,100}\.html',name) is None):
                    continue
                template=posixpath.join(base,name)
                if template in snapshot.files:
                    bound.setdefault(template,path)
                if len(bound)>=32:return bound
    return bound


def scan(snapshot):
    paths=sorted(snapshot.files,key=lambda p:(p.count('/'),len(p),p.casefold()))
    routed=_routed_templates(snapshot,paths)
    declares=[];docs=set();scopes={};candidate_paths=[]
    for path in paths:
        bits=path.split('/');name=bits[-1]
        if name.lower().endswith('.html'):
            candidate_paths.append(path)
        if len(bits)>5 or any(HARD.match(d) or d.lower() in SOFT for d in bits[:-1]):
            continue
        parent=path.rpartition('/')[0];short=name.lower()
        kinds=scopes.setdefault(parent.casefold(),set()) if short in ('package.json','readme.md','readme.markdown') or name in LOCK or name in SERVER or DEPLOY.search(path) else None
        if kinds is None:continue
        if name in LOCK:
            kinds.add('dependency-lock')
        if name in SERVER:
            kinds.add('server-indicator')
        if DEPLOY.search(path):
            kinds.add('compose')
            if len(declares)<10:declares.append({'kind':'compose','path':path})
        if short=='package.json' and snapshot.files[path].file_size<=80000:
            try:pkg=json.loads(_read(snapshot,path,80000))
            except (ValueError,OSError):continue
            scripts=pkg.get('scripts') if isinstance(pkg,dict) else None
            if isinstance(scripts,dict) and isinstance(scripts.get('build'),str) and scripts['build'].strip():
                kinds.add('declared-build')
                if len(declares)<10:declares.append({'kind':'declared-build','path':path})
        if short in ('readme.md','readme.markdown') and len(bits)<=3 and len(docs)<24:
            for line in _read(snapshot,path,32000).splitlines()[:240]:
                if len(line)>250 or not APP_HINT.search(line):continue
                for raw in HTML_LINK.findall(line)[:4]:
                    ref=clean_link(raw)
                    if ref:
                        ref=posixpath.normpath(posixpath.join(parent,ref))
                        if ref in snapshot.files:docs.add(ref)
    def context(bits):
        for n in range(len(bits)-1,-1,-1):
            f=scopes.get('/'.join(bits[:n]),set())
            if f&{'declared-build','compose','server-indicator'}:
                return f
        return set()
    def rank_scan(path):
        bits=path.lower().split('/')
        entry=bits[-1]
        return (0 if path in docs else 1 if entry=='index.html' and any(d in OUTPUT for d in bits[:-1]) else 2 if entry=='index.html' else 3,
                any(HARD.match(p) or p in SOFT for p in bits[:-1]),len(bits),len(path),path.casefold())
    rows=[]
    for path in sorted(candidate_paths,key=rank_scan)[:MAX_CANDIDATES]:
        bits=path.lower().split('/');folders=bits[:-1];leaf=bits[-1]; stem=leaf[:-5]
        f=context(bits)
        order=rank_scan(path)
        kind='root-document' if not folders else 'nested-document'
        if leaf=='index.html' and any(d in OUTPUT for d in folders):
            kind='committed-build-output'
        elif path in docs:
            kind='documented-product-entry'
        elif any(p in SOFT for p in folders):
            kind='example-or-documentation';order=(7,)+order[1:]
        if any(HARD.match(p) for p in folders+[stem]):
            rows.append({'path':path,'kind':'prototype','allow':'blocked','reason':'prototype_not_product_entry','order':order})
            continue
        parser=Markup()
        try:
            html=_read(snapshot,path,MAX_PAGE_READ)
            parser.feed(html);parser.close()
        except (ValueError,OSError,AssertionError):
            rows.append({'path':path,'kind':kind,'allow':'blocked','reason':'archive_document_cannot_be_read','order':order})
            continue
        reason=None
        if parser.meta_refresh:
            reason='redirect_shell_is_not_product_entry'
        elif (folders and folders[-1] in PUBLIC_ASSETS and path not in docs and
              not parser.input_surface and not parser.script and (reference:=PUBLIC_REFERENCE.fullmatch(stem))):
            # Localized public-asset reference pages can have arbitrary titles and
            # a few ordinary links, but are not product starts or action failures.
            kind='reference-public-assets-document'
            reason='error_document_is_not_product_entry' if reference['status'] else 'legal_reference_is_not_product_entry'
        elif leaf in ('400.html','401.html','403.html','404.html','410.html','500.html','503.html') and re.search(
            r'<title(?:\s[^>]*)?>\s*(?:\d{3}\s*[:|\-]?\s*)?(?:page\s+not\s+found|not\s+found|forbidden|unauthorized|server\s+error|service\s+unavailable|error\s*\d{3})\s*</title\s*>',html[:16384],re.I):
            reason='error_document_is_not_product_entry'
        elif LEGAL_DOCUMENT.fullmatch(stem) and not parser.input_surface and not parser.script:
            # These ancillary files can give a convincing 200 on repositories
            # whose actual frontend is a server-rendered app. The name alone
            # must never reject a live policy editor or generator.
            kind='reference-policy-document'
            reason='legal_reference_is_not_product_entry'
        elif TEST_MARKUP.search(html[:16384]) and ('selenium-ide' in folders or re.search(r'(?i)profile=[\u0027\u0022][^\u0027\u0022]*openqa[.]org',html[:16384])):
            reason='test_recording_not_product_entry'
        elif path in routed and (parser.weak or parser.strong):
            kind='declared-server-template'
            reason='server_rendering_required_for_routed_template'
        elif parser.strong or (parser.weak>=2 and not parser.script and 'server-indicator' in f):
            reason='unrendered_template_not_product_entry'
        elif BUNDLE_MARK.search(html) and 'declared-build' in f:
            reason='build_preprocessing_required_for_html'
        elif any(d in FRAGMENT_FOLDERS for d in folders) and f&{'compose','server-indicator','declared-build'} and kind not in ('committed-build-output','documented-product-entry'):
            reason='server_rendering_required_for_html_fragment' if f&{'compose','server-indicator'} else 'bundled_fragment_not_product_entry'
        status='blocked' if reason else 'manual-only' if kind=='example-or-documentation' else 'automatic'
        rows.append({'path':path,'kind':kind,'allow':status,'reason':reason or ('example_not_selected_automatically' if status=='manual-only' else None),'order':order})
    rows.sort(key=lambda r:r['order'])
    return {'schema':'studio/entry-triage/v1','scanned':len(rows),'declaredRoutes':declares,
            'automatic':sum(r['allow']=='automatic' for r in rows),
            'requiresLockedBuild':any({'declared-build','dependency-lock'}<=x for x in scopes.values()),
            'declaresService':any(row['kind']=='declared-server-template' for row in rows) or any('compose' in x for x in scopes.values()),
            'rows':[{k:v for k,v in r.items() if k!='order'} for r in rows]}


CHECK_VISIBLE_TEMPLATE = r"""() => {
  const root=document.body;if(!root)return 0;
  const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT); let count=0,n;
  for(let i=0;i<1500&&(n=w.nextNode());i++){
    const e=n.parentElement;
    if(!e || e.closest('pre,code,textarea,samp,kbd,template,style,script,noscript,[contenteditable]:not([contenteditable="false"]),[aria-hidden=true],dialog:not([open])'))continue;
    const s=getComputedStyle(e);
    if(!e.getClientRects().length||s.visibility!=='visible'||s.display==='none'||Number(s.opacity)<.05)continue;
    const t=n.textContent.slice(0,4096);
    if(/\{%\s*(?:extends|include|load|url|block|endblock|csrf_token|for|endfor|if|endif|assign|paginate|render)\b[^{}%]{0,240}%\}|<%[=#-]?[^<>]{1,160}%>|<\?php\b/i.test(t))count++;
    if(count>=4)break;
  }
  return count;
}"""


def verify_visible(page):
    """Two startup observations, only when there are actual visible tokens."""
    if page.evaluate(CHECK_VISIBLE_TEMPLATE):
        page.wait_for_timeout(330)
        return not bool(page.evaluate(CHECK_VISIBLE_TEMPLATE))
    return True
