"""Read-only readiness summary from small, non-secret repository metadata.
Never reads scripts, commands, .env, credentials or private URLs; does not install.
"""
from pathlib import PurePosixPath
import json,re,zipfile
FRONT={'react','vue','svelte','vite','solid-js','preact','@angular/core','next','nuxt','typescript'}
BACK={'express','fastify','koa','@nestjs/core','hono','mongoose','pg','prisma','sequelize','drizzle-orm'}
def inspect(archive,repo,rev):
    root=repo.split('/')[1]+'-'+rev+'/'
    from tools.reviewed_vendor_projection import possible as possible_reviewed
    from tools.vue2_static_precompile import possible as possible_vue
    hints=set();backend=set();entries=[];scanned=[];npm_locked=False;pinned_html=False;reviewed_html=False;html_scanned=0;vue_html=False;vue_scanned=0
    with zipfile.ZipFile(archive) as z:
        for i in z.infolist()[:20000]:
            if not i.filename.casefold().startswith(root.casefold()) or i.is_dir() or i.flag_bits&1:continue
            path=i.filename[len(root):]
            if not re.fullmatch(r'[A-Za-z0-9_.+/-]{1,160}',path):continue
            p=PurePosixPath(path)
            if p.is_absolute() or any(n.startswith('.') or n in ('node_modules','vendor','fixtures','test','tests','example','examples') for n in p.parts):continue
            if len(p.parts)<=3 and p.name.lower()=="index.html":
                entries.append(path)
            index_scan=p.name.lower()=="index.html" and len(p.parts)<=3 and len(entries)<=8 and not pinned_html
            reviewed_scan=len(p.parts)<=3 and p.suffix.lower()==".html" and html_scanned<8 and not reviewed_html
            vue_scan=len(p.parts)==1 and p.suffix.lower()==".html" and vue_scanned<8 and not vue_html
            if (index_scan or reviewed_scan or vue_scan) and 0<i.file_size<=512*1024 and i.file_size<=220*max(1,i.compress_size):
                if reviewed_scan:html_scanned+=1
                if vue_scan:vue_scanned+=1
                try:
                    with z.open(i) as f:header=f.read(128*1024)
                    if reviewed_scan:reviewed_html=possible_reviewed(header)
                    if vue_scan:vue_html=possible_vue(header)
                    if index_scan:pinned_html=b"https://cdnjs.cloudflare.com/ajax/libs/" in header and b"integrity" in header.lower()
                except (ValueError,OSError,zipfile.BadZipFile):pass
            if len(p.parts)>2:continue
            if p.name=='package.json' and 0<i.file_size<=100000 and i.file_size<=220*max(1,i.compress_size) and len(scanned)<6:
                try:d=json.loads(z.read(i).decode('utf8'));keys=set()
                except (ValueError,UnicodeError):continue
                if not isinstance(d,dict):continue
                for n in ('dependencies','devDependencies','peerDependencies'):
                    if isinstance(d.get(n),dict):keys.update(k for k in d[n] if isinstance(k,str))
                hints.update(keys&FRONT);backend.update(keys&BACK);scanned.append(path)
            if p.name in ('manage.py','alembic.ini','prisma.schema','go.mod','Cargo.toml','pom.xml'):backend.add('manifest:'+p.name)
            if p.name=="package-lock.json" and 0<i.file_size<=2*1024**2 and i.file_size<=220*max(1,i.compress_size):npm_locked=True
    return dict(schema='studio/repository-readiness/v1',hasEligibleNpmLock=npm_locked,possiblePinnedClassicCdn=pinned_html,possibleReviewedBrowserVendor=reviewed_html,possibleExactVue2=vue_html,staticEntryHints=sorted(entries)[:8],
                declaredFrontend=sorted(hints),backendIndicators=sorted(backend),manifestEvidence=sorted(scanned),
                limits=['These are declared dependencies, not proof the app needs a backend for its main workflow.',
                        'Only safe committed or supported local-transformed browser assets are run; no backend/API or framework is fabricated.'],
                suggestedWhenBlocked='请提供该版本可在断网浏览器运行的公开构建产物，或用你自己的本地录屏补交缺镜。' if hints or backend else '请核对这个提交中是否包含可离线打开的公开产品入口。')
