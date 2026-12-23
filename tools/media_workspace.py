"""Per-render sandbox profile and byte-budgeted publication. Offline, stdlib only.
All writes happen in this copy. An authenticated former D: area is only a read source."""
import atexit,hashlib,json,os,re,shutil,stat,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'workbench'
MIB=1048576
C_RESERVE=320*MIB
# Keep room for the final bounded status files even if a shot itself won't fit.
META_HEADROOM=4*MIB
def plain_path(p,anchor):
    p=Path(p);anchor=Path(anchor)
    if p.resolve()!=p or anchor.resolve()!=anchor or not p.is_relative_to(anchor):raise ValueError('Non-local render path')
    return p
def render_scratch():
    """Verify the former scratch grant for read-only compatibility, never create it."""
    descriptor=plain_path(DATA/'render-scratch.json',ROOT)
    if not descriptor.is_file():return None
    if descriptor.stat().st_size>3000:raise ValueError('Invalid legacy scratch descriptor')
    grant=json.loads(descriptor.read_text('utf8'))
    if not isinstance(grant,dict):raise ValueError('Invalid legacy scratch descriptor')
    base=Path(grant.get('root',''))
    if base.parent!=Path('D:/') or not re.fullmatch(r'StudioDot-Render-20261223-PM(?:-[0-9a-f]{8})?',base.name) :raise ValueError('Not an authorised rendering volume')
    if not base.is_dir():return None
    plain_path(base,base)
    ident=hashlib.sha256(('dot-studio-v1:'+str(ROOT)).encode()).hexdigest()[:24]
    marker=plain_path(base/'.studio-dot-owner.json',base)
    if grant.get('schema')!='studio-dot/scratch-v1' or grant.get('instance')!=ident or not re.fullmatch('[0-9a-f]{48}',grant.get('nonce','')) or not marker.is_file() or marker.stat().st_size>3000 or json.loads(marker.read_text('utf8'))!=grant:
        raise ValueError('Rendering volume ownership mismatch')
    return base
def media_headroom():
    return 95*MIB
def enough_for(path,bytes_needed):
    """Budget writes only inside this copy; reads do not need a write budget."""
    path=plain_path(path,ROOT);size=max(0,int(bytes_needed))
    available=path
    while not available.is_dir():
        if available==ROOT or available==available.parent:raise ValueError('Could not locate copy-owned media volume')
        available=available.parent
    if shutil.disk_usage(available).free<C_RESERVE+META_HEADROOM+size:
        raise ValueError('C: reserved system and metadata space')
def _safe_release(folder,base):
    # Remove only the exact just-created, marked, now-closed render profile.
    plain_path(base,ROOT)
    if plain_path(folder,base).parent!=base or not re.fullmatch(r'capture-[a-z0-9_]+',folder.name) or not (folder/'.studio-profile-owned').is_file():return False
    for walker,dirs,files in os.walk(folder,topdown=True,followlinks=False):
        for name in list(dirs)+files:
            q=Path(walker)/name
            if q.is_symlink() or getattr(q,'is_junction',lambda:False)():
                if not q.resolve().is_relative_to(folder):return False
                if name in dirs:dirs.remove(name)
    shutil.rmtree(folder);return True
def workspace(out):
    """Create one disposable browser profile exclusively in the owning C: job."""
    from tools.job_storage import writable_media
    out=Path(out)
    if not writable_media(out) or not out.is_dir():raise ValueError('Unowned writable recording output')
    enough_for(out,media_headroom())
    temp=Path(tempfile.mkdtemp(prefix='capture-',dir=out))
    plain_path(temp,ROOT)
    (temp/'.studio-profile-owned').write_text(out.name,encoding='ascii')
    atexit.register(_safe_release,temp,out)
    return temp
