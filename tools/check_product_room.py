"""Read the actual copy's loopback home using fresh Edge. Explicit QA only."""
import sys,os,hashlib,json,re,subprocess,tempfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.evidence_reel import scratch_root,tool,sha,read,secure
from backend.core import DATA,BRANCH_ID
from playwright.sync_api import sync_playwright

def until(read,seconds=9):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        if read():return
        time.sleep(.12)
    raise AssertionError('Expected browser state was not reached within deadline')
def run():
    base='http://127.0.0.1:44328'
    with tempfile.TemporaryDirectory(prefix='reel-',dir=scratch_root()) as d:
        tmp=Path(d);safeenv={**os.environ,'TEMP':d,'TMP':d}
        with sync_playwright() as pw:
            b=pw.chromium.launch(channel='msedge',headless=True,chromium_sandbox=True,env=safeenv,
                args=['--disable-background-networking','--disable-extensions','--disable-sync','--no-first-run','--no-proxy-server','--host-resolver-rules=EXCLUDE 127.0.0.1, MAP * ~NOTFOUND'])
            try:
                c=b.new_context(accept_downloads=True,permissions=[],viewport={'width':1200,'height':860},service_workers='block')
                c.route('**/*',lambda route: route.continue_() if route.request.url.startswith(base+'/') else route.abort())
                pg=c.new_page();errors=[];pg.on('pageerror',lambda e:errors.append(str(e)[:120]));pg.goto(base,wait_until='networkidle')
                assert pg.request.get(base+'/api/status').json()['instance']==BRANCH_ID
                assert pg.locator('#diagForm').is_visible() and pg.locator('#repoUrl').is_visible()
                pg.locator('#repoUrl').fill('https://other.invalid/test/private');pg.locator('#diagnose').click()
                until(lambda:'未开始' in pg.locator('#diagLive').inner_text())
                pg.locator('#repoUrl').fill('')
                info=pg.request.get(base+'/api/reel/status').json()
                assert info['reels'];m=info['reels'][0];v=pg.locator('#film');v.wait_for(state='visible')
                until(lambda:v.evaluate('v=>v.readyState')>=1)
                v.evaluate('v=>{v.muted=true;return v.play()}');until(lambda:v.evaluate('v=>v.currentTime')>.38)
                v.evaluate('v=>{v.currentTime=Math.min(7,v.duration*.6)}')
                until(lambda:v.evaluate('v=>v.currentTime>5 && !v.seeking'))
                v.evaluate('v=>v.pause()')
                player=v.evaluate('v=>({position:v.currentTime,duration:v.duration,decoded:v.getVideoPlaybackQuality().totalVideoFrames,w:v.videoWidth,h:v.videoHeight})')
                with pg.expect_download() as event:pg.get_by_role('link',name='下载 MP4',exact=True).click()
                f=tmp/'download.mp4';event.value.save_as(str(f))
                manifest=pg.request.get(base+'/review-media/'+m['id']+'/review.json').json();assert sha(f)==manifest['sha256']
                audio=subprocess.run([tool('ffmpeg'),'-hide_banner','-i',str(f),'-vn','-af','ebur128=peak=true','-f','null','-'],capture_output=True,timeout=25)
                summary=audio.stderr.decode('utf8','replace').rsplit('Summary:',1)[-1]
                loud=re.search(r'I:\s*([-+\d.]+)\s*LUFS',summary);peak=re.search(r'Peak:\s*([-+\d.]+)\s*dB',summary)
                assert loud and peak and -35<float(loud[1])<-7 and float(peak[1])<0
                assert not errors,errors
                return dict(browser=b.version,home=True,invalidURLBlocked=True,sourceForm=True,player=player,downloadSha256=sha(f),clip=m['id'],provenance=m['provenance'],audioMeasured={'LUFS':float(loud[1]),'dBTP':float(peak[1])},manualListening=False)
            finally:b.close()
if __name__=='__main__':
    result=run();print(json.dumps(result,ensure_ascii=True))
    folder=secure(DATA,'qa');folder.mkdir(exist_ok=True);from backend.core import save;save(secure(folder,'browser-latest.json'),result)
