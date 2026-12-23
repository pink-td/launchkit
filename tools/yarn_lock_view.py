"""Restricted Yarn Classic v1 lock view for the offline browser npm graph."""
from dataclasses import dataclass
import json
import re
from types import MappingProxyType

from tools import browser_vendor as V

_TOKEN=r'"[^"\\\r\n]{1,260}"|[^ ,:"\t\r\n]{1,260}'
_TOK=re.compile(_TOKEN)
_RANGE=re.compile(r'(?:[~^]?[0-9][0-9A-Za-z.*+-]{0,99}|[xX*]|(?:[<>]=?|=)[0-9][0-9.]{0,30}(?: (?:[<>]=?|=)[0-9][0-9.]{0,30}){0,3})')
_FIELDS=('dependencies','devDependencies','peerDependencies')
_MIRROR='https://registry.yarnpkg.com'


@dataclass(frozen=True)
class YarnLockView:
    npm_lock_bytes: bytes
    original_sha256: str
    derived_sha256: str
    package_dependencies: MappingProxyType
    adapter: str = 'yarn-classic-browser/v1'


def _check(value, reason='grammar'):
    V._check(value,'yarn_classic_'+reason)


def _range(value):
    _check(isinstance(value,str) and bool(_RANGE.fullmatch(value)),'unsupported_range')
    return value


def _words(line,separator):
    words=[]
    while True:
        m=_TOK.match(line)
        _check(m is not None)
        word=m[0]; words.append(word[1:-1] if word.startswith('"') else word)
        line=line[m.end():]
        if not line:return words
        _check(len(words)<32 and line.startswith(separator))
        line=line[len(separator):]


def _url(value,name,version):
    canonical=V._url(name,version)
    head,sep,frag=value.partition('#')
    _check(not sep or bool(re.fullmatch('[a-fA-F0-9]{40}',frag)),'invalid_hash_fragment')
    _check(head in (canonical,_MIRROR+canonical[len(V.REGISTRY):]),'noncanonical_registry_tarball')
    return canonical


def parse_yarn_classic(root_manifest, yarn_lock_bytes):
    _check(isinstance(yarn_lock_bytes,bytes) and 0<len(yarn_lock_bytes)<=V.MAX_LOCK,'lock_size')
    if isinstance(root_manifest,bytes):
        root_manifest=V._json(root_manifest,V.MAX_MANIFEST,'yarn_classic_invalid_root_manifest')
    _check(isinstance(root_manifest,dict),'invalid_root_manifest')
    _check(not any(k in root_manifest for k in ('resolutions','optionalDependencies','workspaces','bundledDependencies','bundleDependencies','overrides','publishConfig','packageManager','peerDependenciesMeta')),'unsupported_manifest_feature')
    _check(not root_manifest.get('private',False),'private_manifest')
    declared={}; root={}
    for field in _FIELDS:
        if field not in root_manifest:continue
        deps=root_manifest[field]
        _check(isinstance(deps,dict) and len(deps)<=150,'invalid_dependencies')
        root[field]={}
        for name,req in deps.items():
            V._name(name); _range(req)
            _check(name not in declared or declared[name]==req,'conflicting_root_selector')
            declared[name]=req; root[field][name]=req
    try: content=yarn_lock_bytes.decode('utf-8')
    except UnicodeDecodeError:raise V.Unsupported('yarn_classic_lock_utf8') from None
    lines=content.replace('\r\n','\n').split('\n')
    _check(len(lines)<=32000 and not any(ord(c)<32 and c!='\n' for c in '\n'.join(lines)),'invalid_control_or_line_budget')
    selectors={}; active=[]; fields={}; deps={}; in_deps=False; header=False
    def finish():
        if not active:return
        _check(set(fields)=={'version','resolved','integrity'},'fields_required')
        ver=V._version(fields['version']); sri=fields['integrity']; V._sri(sri)
        for name,rng in active:
            _check((name,rng) not in selectors and len(selectors)<7000,'duplicate_or_excess_selector')
            _check(V._matches(rng,ver),'version_disagrees_with_selector')
            selectors[name,rng]=(ver,_url(fields['resolved'],name,ver),sri,dict(deps))
    for line in lines:
        _check(len(line)<=8192,'line_budget')
        if not line:continue
        if line.startswith('#'):
            _check(not active and not selectors,'misplaced_comment')
            if line=='# yarn lockfile v1':
                _check(not header,'duplicate_header'); header=True
            continue
        _check(header,'v1_header_required')
        if not line.startswith(' '):
            finish()
            _check(line.endswith(':'))
            active=[]
            for select in _words(line[:-1],', '):
                name,sep,req=select.rpartition('@')
                _check(bool(sep and name),'unsupported_selector')
                active.append((V._name(name),_range(req)))
            _check(len({n for n,r in active})==1,'mixed_package_selector_group')
            fields={}; deps={}; in_deps=False
        elif line.startswith('    '):
            _check(active and in_deps and len(deps)<150,'invalid_dependencies')
            pair=_words(line[4:],' ')
            _check(len(pair)==2)
            name,req=pair
            _check(V._name(name) not in deps,'duplicate_dependency')
            deps[name]=_range(req)
        else:
            _check(active and line.startswith('  ') and not in_deps)
            if line=='  dependencies:':
                in_deps=True
                continue
            key,sep,value=line[2:].partition(' ')
            _check(sep and key in ('version','resolved','integrity') and key not in fields)
            if value.startswith('"'):
                _check(bool(re.fullmatch(r'"[^"\\]{1,260}"',value)))
                value=value[1:-1]
            else:
                _check(0<len(value)<=260 and not any(c.isspace() or c in '"\\' for c in value))
            fields[key]=value
    finish()
    _check(header,'v1_header_required')
    packages={}; queue=list(declared.items()); visited=set()
    for key in queue:
        if key in visited:continue
        visited.add(key)
        _check(key in selectors,'missing_selector')
        name,req=key
        ver,url,sri,children=selectors[key]
        record={'version':ver,'resolved':url,'integrity':sri,'dependencies':children}
        if name in packages:
            _check(packages[name]==record,'ambiguous_flat_package')
        else:
            _check(len(packages)<V.MAX_PACKAGES,'package_budget')
            packages[name]=record
            queue.extend(children.items())
    lock=json.dumps({'lockfileVersion':3,'packages':{'':root,**{'node_modules/'+n:p for n,p in packages.items()}}},
                    sort_keys=True,separators=(',',':')).encode('ascii')
    V.LockedBrowserPackages(lock,root_manifest)
    immutable=MappingProxyType({n:MappingProxyType(dict(p['dependencies'])) for n,p in packages.items()})
    return YarnLockView(lock,V._sha(yarn_lock_bytes),V._sha(lock),immutable)


_REACT18_STOCK = {"react":"18.3.1","react-dom":"18.3.1","scheduler":"0.23.2"}


def verify_stock_react18(view, provenance):
    """Compare the three Yarn runtime tarball pins to independently locked provenance.

    The caller bears responsibility for pinning the local provenance document
    itself before it is parsed. No package is downloaded or loaded by this check.
    """
    _check(isinstance(view,YarnLockView) and isinstance(provenance,dict) and
           provenance.get('versions')==_REACT18_STOCK,'react18_provenance')
    dependencies=provenance.get('dependencies')
    _check(isinstance(dependencies,list) and len(dependencies)==3,'react18_provenance')
    for row in dependencies:
        _check(isinstance(row,dict) and isinstance(row.get('name'),str),'react18_provenance')
    proofs={row['name']:row for row in dependencies}
    _check(set(proofs)==set(_REACT18_STOCK),'react18_provenance')
    lock=json.loads(view.npm_lock_bytes)
    packages=lock['packages']
    for name,version in _REACT18_STOCK.items():
        row=proofs[name]
        got=packages.get('node_modules/'+name)
        url=V._url(name,version)
        _check(row.get('version')==version and row.get('tarball')==url,'react18_provenance')
        sri=row.get('npmDistIntegrity');V._sri(sri)
        _check(isinstance(got,dict) and got.get('version')==version and
               got.get('resolved')==url and got.get('integrity')==sri,
               'react18_official_runtime_pin_mismatch')
    declared=view.package_dependencies.get('react-dom',{}).get('scheduler')
    _check(isinstance(declared,str) and V._matches(declared,_REACT18_STOCK['scheduler']),
           'react18_scheduler_edge_required')
    return lock
