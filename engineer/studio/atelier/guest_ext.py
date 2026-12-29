def script_activity(start):
    """Observe executed functions after navigation. Never return source text."""
    import hashlib
    from urllib.parse import urlsplit, unquote
    if start:
        cdp("Debugger.enable")
        cdp("Profiler.enable")
        cdp("Profiler.startPreciseCoverage",callCount=True,detailed=False)
        cdp("Profiler.takePreciseCoverage")
        return dict(active=True)
    scripts=[]
    try:
        for row in cdp("Profiler.takePreciseCoverage")["result"]:
            if len(scripts)>=32:
                break
            if not row["url"].startswith(("http://127.0.0.1:","http://localhost:")):
                continue
            url=urlsplit(row["url"])
            path=unquote(url.path).lstrip("/")
            if url.hostname not in ("127.0.0.1","localhost") or not path.endswith((".js",".mjs",".cjs")):
                continue
            calls=[f["ranges"][0] for f in row["functions"] if f["ranges"]
                   and f["ranges"][0]["count"]>0 and f["ranges"][0]["startOffset"]>0]
            if not calls:
                continue
            text=cdp("Debugger.getScriptSource",scriptId=row["scriptId"])["scriptSource"]
            scripts.append(dict(path=path[:512],sha=hashlib.sha256(text.encode()).hexdigest(),
                                functions=len(calls),calls=sum(x["count"] for x in calls)))
    finally:
        cdp("Profiler.stopPreciseCoverage")
        cdp("Profiler.disable")
        cdp("Debugger.disable")
    return dict(scripts=scripts)


def dispatch(x):
    if x["op"]=="renderIdentity":
        import hashlib, subprocess
        fonts=subprocess.check_output(["fc-list","--format=%{file}\\n"]).splitlines()
        if not fonts:
            raise ValueError("missing font inventory")
        h=hashlib.sha256()
        for font in sorted(set(fonts)):
            with open(font,"rb") as stream:
                h.update(font)
                for chunk in iter(lambda:stream.read(262144),b""):
                    h.update(chunk)
        return dict(fonts=h.hexdigest(),engine=cdp("Browser.getVersion"))
    if x["op"]=="scriptActivity":return script_activity(x["start"])
    if x["op"]=="separate":return separate_ui(x)
    if x['op']=='cinema':
        if not web:start()
        cdp('Page.navigate',url='file:///tmp/shot.html')
        time.sleep(.55)
        return dict(ready=js('typeof paint==="function" && typeof snap==="function"'),events=events[-3:])
    if x['op']=='expose':
        if x['data']:
            decoded=cdp('Runtime.evaluate',expression='decodeFrame('+json.dumps(x['idx'])+','+json.dumps(x['data'])+')',
                        awaitPromise=True,returnByValue=True)
            if 'exceptionDetails' in decoded:raise ValueError('source frame decode failed')
        args=','.join(json.dumps(x[k]) for k in ['i','width','idx'])
        started=time.monotonic()
        try:
            a=cdp('Runtime.evaluate',expression='snap('+args+')',timeout=2500,awaitPromise=True,returnByValue=True)
        except ValueError as error:
            if time.monotonic()-started>=2.49:raise TimeoutError('frame drawing timeout') from error
            raise
        if 'exceptionDetails' in a:raise ValueError(a['exceptionDetails'].get('exception',{}).get('description','')[:480])
        if time.monotonic()-started>2.5:raise TimeoutError('frame drawing timeout')
        return dict(values=a['result']['value'])
    if x['op'] in ('init','startCamera','stopCamera','step','traffic'):return additional(x)
    if x['op']=='check':
        path=x['log'];p=services[path]
        with open(path,'rb') as a:
            a.seek(max(0,os.stat(path).st_size-4300))
            return dict(status='running' if p.poll() is None else p.returncode,output=a.read().decode('utf8','replace'),log=path)
    if x['op']=='chunk':
        if not re.fullmatch('[a-z0-9_]+[.](json|tgz|bin)',x['file']):raise ValueError()
        with open('/tmp/'+x['file'],'rb') as a:
            a.seek(x['offset']);return dict(chunk=base64.b64encode(a.read(2400000)).decode())
