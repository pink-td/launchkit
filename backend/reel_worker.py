"""One bounded process per evidence render: release native codec and image memory."""
import json,sys
from backend.evidence_reel import build
if __name__=='__main__':
    try:
        if len(sys.argv)!=2:raise ValueError('A screened source ID is required')
        m=build(sys.argv[1])
        print(json.dumps({'id':m['id']}),flush=True)
    except Exception as exc:
        print(json.dumps({'error':str(exc)[:300]}),flush=True);sys.exit(1)
