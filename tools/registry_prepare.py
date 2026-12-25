"""Trusted package download stage. The capture workers never call the registry."""
from pathlib import Path
import argparse,json,re,sys,time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.offline_trial import Snapshot,digest
from tools.job_storage import allowed_archive
from tools.reviewed_vendor_projection import possible as possible_reviewed
from tools import vue2_static_precompile as vue
from tools import vue2_static_cache as vue_cache
from tools.locked_cdn_assets import Refuse as CacheRefused

def run(path,repo,rev,expected,selected=None):
    doc={"mode":"locked-browser-dependency-preflight","attempts":[],"npmRegistry":"registry.npmjs.org",
         "pinnedClassicScriptSources":["api.cdnjs.com","cdnjs.cloudflare.com"],"reviewedVendorProfiles":["reviewed-bootstrap-5-3-7-v1",vue.PROFILE],"sameBytesOfficialFallbackSources":["registry.npmjs.org","api.github.com","official cdnjs/packages mapping"],"ranRepositoryScripts":False}
    if not allowed_archive(path) or not (0<path.stat().st_size<=12*1024**2):
        raise ValueError('official_snapshot_not_in_copy_cache')
    with path.open('rb') as stream:
        if digest(stream)!=expected:raise ValueError('official_snapshot_archive_digest_mismatch')
        stream.seek(0)
        snap=Snapshot(stream,repo,rev)
        try:
            choices=snap.entries(8,manual=True)
            chosen=[selected] if selected and selected in choices else [] if selected else snap.entries()
            end=time.monotonic()+42
            for member in chosen[:3]:
                if time.monotonic()>end:break
                base=member.rpartition('/')[0]
                key=(base+'/package-lock.json').lstrip('/')
                html=snap.raw(member)
                # Only this exact static entry shape has a Vue dependency
                # preparation path. A package-cache hit is not a startup claim.
                if not base and vue.possible(html):
                    try:
                        ready=vue_cache.prepare_original(html,deadline=end)
                    except (vue.Rejected,CacheRefused,OSError,ValueError,TypeError) as exc:
                        code=str(getattr(exc,"code",exc))
                        if not re.fullmatch(r"(?:vue|cdnjs|official)_[a-z0-9_]{2,100}",code):
                            code="vue_official_dependency_preflight_unavailable"
                        doc["attempts"].append(dict(entry=member,status="blocked",reason=code,
                                                    moduleLocation=None,ranRepositoryScripts=False))
                    else:
                        if ready:
                            doc["attempts"].append(dict(entry=member,status="prepared",reason=None,
                                                        moduleLocation=None,officialVuePreparation=ready))
                            break
                    continue
                if (key not in snap.files and not possible_reviewed(html) and
                    not (html and b"https://cdnjs.cloudflare.com/ajax/libs/" in html and b"integrity" in html.lower())):
                    continue
                issue=snap.references(member,registry_fetch=True)
                attempt={'entry':member,'status':'blocked' if issue else 'qualified','reason':issue,'moduleLocation':snap.build_failures.get(member)}
                qualified=snap.build_receipts.get(member,{}).get('publicBrowserDependencyGraph')
                if qualified:attempt["dependencyGraph"]=qualified
                runtime=snap.build_receipts.get(member,{}).get("officialReactRuntime")
                if runtime:attempt["officialReactRuntime"]=runtime
                cdn=snap.build_receipts.get(member,{}).get("pinnedCdn")
                if cdn:attempt["pinnedCdn"]=cdn
                reviewed=snap.build_receipts.get(member,{}).get("reviewedBrowserVendor")
                if reviewed:attempt["reviewedBrowserVendor"]=reviewed
                doc["attempts"].append(attempt)
                if (qualified or cdn or reviewed or runtime) and not issue:break
        finally:
            snap.z.close()
    return doc

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archive',required=True);p.add_argument('--repo',required=True)
    p.add_argument('--revision',required=True);p.add_argument('--archive-sha',required=True);p.add_argument('--entry')
    a=p.parse_args()
    if (not re.fullmatch(r'[A-Za-z0-9_-]{1,60}/[A-Za-z0-9_.-]{1,100}',a.repo) or '..' in a.repo
        or not re.fullmatch(r'[a-f0-9]{40}',a.revision) or not re.fullmatch(r'[a-f0-9]{64}',a.archive_sha)):
        p.error('expected pinned public repository input')
    try:out=run(Path(a.archive),a.repo,a.revision,a.archive_sha,a.entry)
    except (OSError,ValueError):out={'mode':'locked-browser-dependency-preflight','status':'blocked','reason':'preflight_input_unavailable'}
    print(json.dumps(out,ensure_ascii=True),flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
