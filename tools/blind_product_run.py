"""Run the frozen product's actual HTTP entry point once. Preserve failed trials too."""
import argparse,hashlib,json,re,sys,time
from pathlib import Path
from urllib import request,error
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tools')]
from backend.core import DATA,BRANCH_ID,utc
from backend.github_trial import parse_input
from backend.evidence_reel import read,secure,sha
from frozen_product import load_or_create
BASE='http://127.0.0.1:44328'
def get(path):
    with request.urlopen(BASE+path,timeout=10) as f:return json.load(f)
def main():
    p=argparse.ArgumentParser();p.add_argument('--freeze',required=True);p.add_argument('--slot',required=True,choices=['a','b','c','d','p','x','y']);p.add_argument('--url',required=True)
    a=p.parse_args();repo,rev=parse_input(a.url)
    if not rev:raise ValueError('Blind source must have a full pinned commit URL')
    frozen=load_or_create(a.freeze,True);root=secure(DATA,'acceptance');out=secure(root,'blind-'+a.freeze+'-'+a.slot+'.json')
    if out.exists():raise ValueError('Refusing to overwrite a previous blind attempt')
    matched=[]
    for regfile in root.glob('*-preregistration.json'):
        if not re.fullmatch(r'(?:blind|regression|independent|positive)-[a-z0-9-]{2,24}-preregistration\.json',regfile.name):continue
        reg=read(secure(root,regfile.name),90000)
        if reg.get('freeze')!=a.freeze or (reg.get('fingerprint') or reg.get('productSha256'))!=frozen['fingerprint']:continue
        if any(c.get('slot')==a.slot and c.get('repo')==repo and c.get('revision')==rev for c in reg.get('cases',[])):matched.append(regfile.name)
    if len(matched)!=1:raise ValueError('Exactly one immutable pre-registration must identify this source, slot and freeze')
    assert get('/api/status')['instance']==BRANCH_ID
    with request.urlopen(BASE+'/',timeout=5) as page:token=re.search('name="session" content="([0-9a-f]+)"',page.read().decode())[1]
    start=utc()
    with request.urlopen(request.Request(BASE+'/api/diagnosis',data=json.dumps({'url':a.url}).encode(),headers={'x-session':token,'content-type':'application/json'}),timeout=10) as resp:did=json.load(resp)['id']
    entry=dict(schema='studio-blind-run/1',slot=a.slot,freeze=frozen['fingerprint'],repo=repo,revision=rev,id=did,started=start,stages=[],status='running',commercialApproved=False,preregistration=matched[0])
    with out.open('x',encoding='utf8') as f:json.dump(entry,f,indent=2)
    # Keep first-run identity even if the workstation is interrupted.
    def save():
        pending=out.with_suffix('.new');pending.write_text(json.dumps(entry,indent=2,ensure_ascii=False),encoding='utf8');pending.replace(out)
    end=time.monotonic()+1000
    while time.monotonic()<end:
        try:doc=get('/diagnosis/'+did+'/receipt.json')
        except error.HTTPError:time.sleep(.7);continue
        stage=doc.get('stage')
        if stage and (not entry['stages'] or entry['stages'][-1]!=stage):entry['stages'].append(stage);save()
        if doc.get('status') not in ('working','running'):break
        time.sleep(1)
    else:raise TimeoutError('Product deadline passed; first attempt receipt remains intact.')
    if doc.get('repo')!=repo or doc.get('revision')!=rev:raise ValueError('Receipt provenance mismatch')
    load_or_create(a.freeze,True)
    entry.update(finished=utc(),status=doc['status'],failureStage=None if doc.get('status')=='candidate' else doc.get('stage'),reason=doc.get('reason'),archiveSha256=doc.get('archiveSha256'),source=doc.get('sourceClass'),singleActionVerified=bool(doc.get('singleActionVerified')),capturedSteps=doc.get('capturedSteps',0),nativeCandidate=doc.get('nativeCandidate'),fullPass=False)
    if doc.get('status')=='candidate':
        rid=doc.get('nativeCandidate')
        if not re.fullmatch('[0-9a-f]{16}',rid or ''):raise ValueError('Missing film ID')
        meta=get('/review-media/'+rid+'/review.json')
        assert meta.get('provenance')=='native-github-single-session' and meta.get('source')==did and meta.get('revision')==rev and meta.get('archiveSha256')==doc.get('archiveSha256')
        assert meta.get('technicalCandidate') and meta.get('automaticFirstPass') is True and not meta.get('operatorSupplement') and not meta.get('releaseApproved') and len(meta['cut']['nativeDecodedChecks'])>=4
        with request.urlopen(BASE+'/review-media/'+rid+'/film.mp4?download=1',timeout=30) as video:actual=hashlib.file_digest(video,'sha256').hexdigest()
        if actual!=meta['sha256']:raise ValueError('Download checksum mismatch')
        entry.update(fullPass=True,outputSha256=actual,duration=meta['duration'],nativeChecks=len(meta['cut']['nativeDecodedChecks']))
    save();print(json.dumps(entry,ensure_ascii=True),flush=True)
if __name__=='__main__':main()
