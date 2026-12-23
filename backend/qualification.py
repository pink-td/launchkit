"""Read-only dashboard of pre-registered public trials; never generalize samples."""
import re
from backend import evidence_reel as E
from backend.core import DATA

def overview():
    folder=E.secure(DATA,'acceptance')
    sets=[]
    if not folder.is_dir():return {'sets':[],'commercialApproved':False}
    for f in sorted(folder.glob('*-preregistration.json'))[:80]:
        if not re.fullmatch(r'(blind|independent|positive|regression)-[a-z0-9-]{2,24}-preregistration\.json',f.name):continue
        try:
            reg=E.read(E.secure(folder,f.name),90000);tag=reg['freeze'];finger=reg.get('fingerprint') or reg.get('productSha256')
            if reg.get('schema')=='studio/unseen-single-case/v1' and reg.get('n')==1 and reg.get('includeAllOutcomes') is True:
                tag,finger=reg.get('tag',''),reg.get('freeze','');cases=reg.get('slots',[])
            else:cases=reg.get('cases',[])
            if not re.fullmatch('[a-z0-9-]{2,24}',tag) or not re.fullmatch('[a-f0-9]{64}',finger):continue
            seal=E.read(E.secure(folder,'freeze-'+tag+'.json'))
            if seal.get('fingerprint')!=finger:continue
            rows=[]
            for c in cases[:10]:
                slot=c['slot'];repo=c['repo'];rev=c['revision']
                if not re.fullmatch('[a-z0-9]{1,4}',slot) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}',repo) or not re.fullmatch('[0-9a-f]{40}',rev):continue
                out=E.secure(folder,'blind-'+tag+'-'+slot+'.json')
                r=E.read(out,90000) if out.is_file() else {}
                if r and (r.get('freeze')!=finger or r.get('repo')!=repo or r.get('revision')!=rev):r={}
                rid=r.get('nativeCandidate');did=r.get('id')
                candidate=bool(r.get('fullPass') is True and r.get('status')=='candidate' and isinstance(rid,str) and re.fullmatch('[0-9a-f]{16}',rid) and isinstance(did,str) and re.fullmatch('diag-[0-9a-f]{18}',did))
                rows.append({'slot':slot,'repo':repo,'revision':rev,'status':r.get('status','registered'),
                             'stage':r.get('failureStage'),'reason':str(r.get('reason',''))[:170],'sourceHistory':c.get('reviewHistory',''),
                             'technicalCandidate':candidate,'id':did if isinstance(did,str) and re.fullmatch('diag-[0-9a-f]{18}',did) else None,
                             'nativeCandidate':rid if candidate else None})
            if rows:sets.append({'group':f.name.split('-')[0],'tag':tag,'fingerprint':finger,'denominator':len(rows),
                                 'passed':sum(r['technicalCandidate'] for r in rows),'registeredAt':str(reg.get('registeredAt','')),'cases':rows})
        except (ValueError,OSError,KeyError,TypeError):continue
    return {'sets':sorted(sets,key=lambda z:z['registeredAt'],reverse=True),'commercialApproved':False,
            'note':'A release requires human creative and rights review. Never count a skipped input or synthetic exercise as a pass.'}
