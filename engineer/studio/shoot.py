import tempfile,asyncio,importlib.util,base64,subprocess as sp,io,json,os
from pathlib import Path
from PIL import Image,ImageStat,ImageChops
import machine,imageio_ffmpeg
EXT="""def dispatch(x):
    if x['op']=='mount':
        if not web:start()
        cdp('Emulation.setDeviceMetricsOverride',width=1920,height=1080,deviceScaleFactor=1,mobile=False)
        cdp('Page.navigate',url='file:///tmp/shot.html')
        time.sleep(.7)
        return dict(events=events)
    if x['op']=='film':
        check=cdp('Runtime.evaluate',expression='window.seek('+str(float(x['t']))+');true',returnByValue=True)
        if 'exceptionDetails' in check:return dict(error=str(check['exceptionDetails'].get('exception',{}).get('description',check['exceptionDetails']))[:420],events=events)
        return dict(frame=cdp('Page.captureScreenshot',format='jpeg',quality=96)['data'],text=js('document.body.innerText.slice(0,340)'),events=events)
"""
def vm(tmp):
 spec=importlib.util.spec_from_file_location('shot_machine',machine.__file__)
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 p=machine.BASE/'vm/guest.py';m.BASE=Path(tmp)
 q=m.BASE/'vm/guest.py';q.parent.mkdir()
 q.write_bytes(p.read_bytes().replace(b'def dispatch(x):\n',EXT.encode()))
 return m.VM(memory=1640)
