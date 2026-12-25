from backend.core import ROOT,cfg,BRANCH_ID
from backend import api
import os,sys,urllib.request as web,re,json,threading,webbrowser,uvicorn,time
url=f'http://127.0.0.1:{api.PORT}'
local_open=web.build_opener(web.ProxyHandler({})).open
def state():
    try:
        with local_open(url+'/api/status',timeout=1) as reply:
            info=json.loads(reply.read(2000000))
    except OSError:return None
    except (ValueError,TypeError):sys.exit('Port occupied by an unknown service; refusing to open or stop it.')
    if not isinstance(info,dict) or info.get('instance')!=BRANCH_ID:
        sys.exit('Port belongs to a different instance; refusing to open or stop it.')
    return info
if '--stop' in sys.argv:
    if not state():sys.exit(0)
    token=re.search('name="session" content="([0-9a-f]+)"',local_open(url,timeout=3).read().decode()).group(1)
    local_open(web.Request(url+'/api/stop',data=b'',headers={'X-Session':token}),timeout=5)
elif state():
    if '--open' in sys.argv:webbrowser.open(url)
    else:sys.exit('LaunchKit already running')
else:
    if '--open' in sys.argv:
        def show():
            for i in range(140 if api.PORT!=44328 else 30):
                if state():webbrowser.open(url);return
                time.sleep(.25)
        threading.Thread(target=show,daemon=True).start()
    print('LaunchKit Studio 6  '+url,flush=True)
    api.service=uvicorn.Server(uvicorn.Config(api.app,host='127.0.0.1',port=api.PORT,log_level='warning',access_log=False))
    api.service.run()
