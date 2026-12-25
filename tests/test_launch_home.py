"""The production homepage, real requests, and the optional visual preference."""
from __future__ import annotations

import json
import os
import re
import threading
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend import api, film_direction as D


ROOT_URL="https://github.com/sample-lab/local-table"
DID="diag-"+"2"*18
REV="1"*40
ORIGIN="http://127.0.0.1:44328"
EXPECTED={"schema":D.SCHEMA,"palette":"warm","pacing":"quick-start"}
PROMPT="\u6696\u8272\uff0c\u8282\u594f\u5feb\u4e00\u70b9"


def scene(status="working", *, id=DID):
    return dict(id=id,repo="sample-lab/local-table",revision=REV,sourceBranch="main",
                stage="startup" if status=="working" else "result",status=status,filmPass=False,
                reason=None if status=="working" else "no_repeatable_visible_business_result")


class DirectionTests(unittest.TestCase):
    def test_blank_and_unrecognized_words_do_not_change_edit(self):
        self.assertIsNone(D.from_prompt(" \n"))
        no=D.from_prompt("npm run start -- --port 9888; make promises")
        self.assertEqual(no,dict(schema=D.SCHEMA,pacing=None,palette=None))
        self.assertNotIn("npm", json.dumps(no))
        self.assertIsNone(D.from_prompt("\u51b7\u8272\u548c\u6696\u8272\u90fd\u60f3\u8bd5")["palette"])

    def test_pacing_and_palette_affect_only_proved_edit_bookends(self):
        self.assertEqual(D.from_prompt(PROMPT),EXPECTED)
        default=("283836","7fbabc","c9faaa")
        self.assertNotEqual(D.colors(EXPECTED,default),default)
        before=[dict(role="hook",frames=56),dict(role="setup",frames=158),dict(role="result",frames=145),
                dict(role="end",frames=97,nativeHoldFrames=80)]
        segment=[dict(x) for x in before]
        D.apply_timing(segment,EXPECTED,30)
        self.assertEqual(segment[0]['frames'],44)
        self.assertEqual(segment[1:3],before[1:3])
        self.assertEqual(sum(x["frames"] for x in segment),sum(x["frames"] for x in before))
        self.assertEqual(segment[-1]["nativeHoldFrames"],92)
        prior=[dict(x) for x in before]
        D.apply_timing(prior,D.from_prompt("\u628a\u6210\u54c1\u7559\u4e45\u4e00\u70b9"),30)
        self.assertEqual(prior[0:3],before[0:3])
        self.assertEqual(prior[-1]["frames"],118)

    def test_malformed_metadata_or_accidental_credential_is_refused(self):
        with self.assertRaisesRegex(ValueError,"invalid_saved_film_direction"):
            D.validated({"schema":D.SCHEMA,"palette":"warm","pacing":"quick-start","extra":1})
        with self.assertRaisesRegex(ValueError,"film_prompt_does_not_need_credentials"):
            D.from_prompt("sk-"+"x"*24)
        for v in (None,{},123,"x"*361,"abc\u0000"):
            with self.assertRaisesRegex(ValueError,"invalid_film_prompt"):D.from_prompt(v)


class LaunchHomeTests(unittest.TestCase):
    def test_home_and_old_review_are_distinct(self):
        with TestClient(api.app,base_url=ORIGIN) as cli:
            response=cli.get("/")
            self.assertEqual(response.status_code,200)
            self.assertRegex(response.text,'name="session" content="[a-f0-9]{48}"')
            for selector in ('launch-url','launch-prompt','launch-start'):
                self.assertIn('id="'+selector+'"', response.text)
            for legacy in ('repoBranch','initialClip','initialRole','diagHistory'):
                self.assertNotIn(legacy,response.text)
            self.assertIn('id="repoUrl"',cli.get("/review").text)
            for uri in ('/launch-ui.js','/launch.css','/reel-ui.js'):
                self.assertEqual(cli.get(uri).status_code,200)
            self.assertEqual(cli.get("/api/launch/not-a-job").status_code,404)

    def test_prompt_routes_only_as_pure_render_preference_and_progress_has_own_id(self):
        enter,leave=threading.Event(),threading.Event()
        seen=[]
        def diagnose(url,id,announce,**kwargs):
            seen.append((url,kwargs))
            announce(scene(id=id))
            enter.set()
            leave.wait(timeout=5)
            announce(scene("failed",id=id))
        with (patch.object(api,"diag_task",{"busy":False,"current":None}),
              patch.object(api.github_diagnosis,"diagnose",side_effect=diagnose),
              TestClient(api.app,base_url=ORIGIN) as cli):
            try:
                res=cli.post("/api/diagnosis",headers={"x-session":api.token},json={"url":ROOT_URL,"prompt":PROMPT})
                self.assertEqual(res.status_code,202,res.text)
                self.assertTrue(enter.wait(3))
                did=res.json()["id"]
                view=cli.get("/api/launch/"+did).json()
                self.assertEqual(seen,[(ROOT_URL,{"branch":"","film_direction":EXPECTED})])
                self.assertEqual(view["current"]["id"],did)
                self.assertTrue(view["busy"])
                self.assertEqual(cli.get("/api/launch/diag-"+"f"*18).status_code,404)
                self.assertNotIn(PROMPT,json.dumps(view,ensure_ascii=False))
            finally:
                leave.set()

    def test_hidden_advanced_fields_and_wrong_origin_are_not_accepted(self):
        with TestClient(api.app,base_url=ORIGIN) as cli:
            headers={"x-session":api.token}
            self.assertEqual(cli.post("/api/diagnosis",headers=headers,
                    json={"url":ROOT_URL,"build":"run script"}).status_code,400)
            self.assertEqual(cli.post("/api/launch",headers=headers,
                    json={"url":ROOT_URL,"branch":"other"}).status_code,400)
            self.assertEqual(cli.post("/api/diagnosis",headers=headers,
                    json={"url":ROOT_URL,"prompt":{"command":"test"}}).status_code,400)
            self.assertEqual(cli.post("/api/diagnosis",headers={"x-session":api.token,"Origin":"https://other.invalid"},
                    json={"url":ROOT_URL}).status_code,403)


@unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_LAUNCH_HOME_BROWSER")=="1",
                     "opt in to the actual local Edge browser")
class LaunchHomeBrowserTests(unittest.TestCase):
    def test_two_fields_submit_and_show_truthful_result_on_real_desktop_and_phone(self):
        from urllib.parse import urlsplit
        from playwright.sync_api import sync_playwright
        submitted=[]
        outside=[]
        attended=[]
        released=threading.Event()
        complete=threading.Event()

        def diagnose(url,id,announce,**kw):
            submitted.append((url,kw))
            announce(scene(id=id))
            released.wait(timeout=9)
            announce(scene("failed",id=id))
            complete.set()

        with (patch.object(api,"diag_task",{"busy":False,"current":None}),
              patch.object(api.github_diagnosis,"diagnose",side_effect=diagnose),
              TestClient(api.app,base_url=ORIGIN) as cli,sync_playwright() as pw):
            browser=pw.chromium.launch(channel="msedge",headless=True,chromium_sandbox=True,timeout=18000,
                args=["--disable-background-networking","--disable-extensions","--disable-sync",
                      "--disable-component-update","--dns-prefetch-disable","--host-resolver-rules=MAP * ~NOTFOUND",
                      "--proxy-server=http://preview-deny.invalid:9","--proxy-bypass-list=<-loopback>"])
            try:
                for width,height,prompt in ((1366,900,""),(390,844,PROMPT)):
                    released.clear()
                    complete.clear()
                    ctx=browser.new_context(viewport={"width":width,"height":height},service_workers="block",
                                            permissions=[],accept_downloads=False)
                    def serve(route):
                        req=route.request
                        u=urlsplit(req.url)
                        if (u.scheme,u.netloc)!=("http","127.0.0.1:44328"):
                            outside.append(u.netloc)
                            return route.abort()
                        full=u.path+("?"+u.query if u.query else "")
                        attended.append((req.method,u.path))
                        headers={k:v for k,v in req.headers.items() if k in ('x-session','content-type','origin','range','sec-fetch-site')}
                        res=cli.request(req.method,full,headers=headers,content=req.post_data_buffer)
                        return route.fulfill(status=res.status_code,headers=dict(res.headers),body=res.content)
                    ctx.route("**/*",serve)
                    page=ctx.new_page()
                    page.set_default_timeout(5500)
                    page.goto(ORIGIN+"/",wait_until="domcontentloaded")
                    self.assertEqual(page.locator("#launch-form input,#launch-form textarea,#launch-form select").count(),2)
                    self.assertTrue(page.evaluate("innerWidth === document.documentElement.scrollWidth"))
                    self.assertEqual(page.locator("#launch-video").is_visible(),False)
                    page.locator("#launch-url").fill(ROOT_URL)
                    if prompt:page.locator("#launch-prompt").fill(prompt)
                    with page.expect_response(lambda r:r.url==ORIGIN+"/api/launch" and r.request.method=="POST") as sent:
                        page.locator("#launch-start").click()
                    self.assertEqual(sent.value.status,202)
                    posted=sent.value.request.post_data_json
                    self.assertEqual(posted,{"url":ROOT_URL,"prompt":prompt} if prompt else {"url":ROOT_URL})
                    did=sent.value.json()["id"]
                    self.assertRegex(did,"^diag-[a-f0-9]{18}$")
                    page.wait_for_function("()=>document.querySelector('#launch-repository').textContent==='sample-lab/local-table'")
                    self.assertTrue(page.locator("#launch-start").is_disabled())
                    released.set()
                    self.assertTrue(complete.wait(3))
                    page.wait_for_function("wanted=>document.querySelector('#launch-receipt').getAttribute('href')===wanted",arg="/diagnosis/"+did+"/receipt.json")
                    self.assertIn("\u6ca1\u6709\u81ea\u52a8\u51fa\u7247",page.locator("#launch-phase").inner_text())
                    self.assertFalse(page.locator("#launch-video").is_visible())
                    self.assertTrue(page.locator("#launch-start").is_enabled())
                    ctx.close()
            finally:
                released.set()
                browser.close()
        self.assertFalse(outside)
        self.assertEqual(submitted,[(ROOT_URL,{"branch":"","temporary_source":True}),
                                    (ROOT_URL,{"branch":"","temporary_source":True,"film_direction":EXPECTED})])
        self.assertIn(("GET","/launch.css"),attended)
        self.assertTrue(any(url.startswith("/api/launch/diag-") for method,url in attended if method=="GET"))
