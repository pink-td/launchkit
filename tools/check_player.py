"""Read-only local browser and playback integration test for the desktop installation."""
from pathlib import Path
import sys,time,os,json,urllib.request,hashlib
from playwright.sync_api import sync_playwright
addr='http://127.0.0.1:4328/'
for _ in range(12):
    try:
        status=json.load(urllib.request.urlopen(addr+'api/status',timeout=2))
        break
    except Exception:time.sleep(.7)
else:raise RuntimeError('startup timeout')
ids=sys.argv[1:]
j={x['id']:x['state'] for x in status['jobs']}
print('API version',status['version'],'configured',len([v for v in status['roles'] if v['ready']]),'ready',list(j.values()).count('ready'),flush=True)
assert status['version']==6 and all(j[k]=='ready' for k in ids)
for k in ids:
    res=urllib.request.urlopen(urllib.request.Request(addr+'api/jobs/'+k+'/film.mp4',headers={'Range':'bytes=0-23'}))
    assert res.status==206 and b'ftyp' in res.read(24)
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge',headless=True,chromium_sandbox=True,args=['--disable-background-networking'])
    try:
        page=browser.new_page(viewport={'width':1440,'height':900})
        page.set_default_timeout(6500)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(addr)
        page.wait_for_selector('.builder-intro:has-text("Demo Builder")',state='attached')
        page.goto(addr+'#films')
        page.wait_for_selector('h2:has-text("作品库")')
        for i in ids:
            page.goto(addr+'#'+i)
            page.wait_for_function('id=>document.querySelector("video")?.src.includes(id)',arg=i)
            page.wait_for_selector('.builder summary')
            assert page.locator('.builder').count()==1
            page.locator('.builder summary').click()
            if page.locator('.builder img').count():page.wait_for_function('()=>document.querySelector(".builder img").naturalWidth>0')
            page.locator('.builder summary').click()
            v=page.locator('video').first
            v.evaluate("v=>{v.muted=true;return v.play()}")
            page.wait_for_function('()=>document.querySelector("video").currentTime>.12')
            w,h,d=v.evaluate('v=>{v.pause();v.currentTime=10;return [v.videoWidth,v.videoHeight,v.duration]}')
            page.wait_for_function('()=>!document.querySelector("video").seeking')
            print(i[:6],w,h,d,flush=True)
            assert w==1920 and h==1080 and abs(d-next(v['request']['seconds'] for v in status['jobs'] if v['id']==i))<.07
        if errors:raise RuntimeError(errors[:2])
        print('Library, UI, download ranges, film playback & seeking OK',flush=True)
    finally:browser.close()