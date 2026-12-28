def dispatch(x):
    if x["op"]=="separate":return separate_ui(x)
    if x['op']=='cinema':
        if not web:start()
        cdp('Page.navigate',url='file:///tmp/shot.html')
        time.sleep(.55)
        return dict(ready=js('typeof paint==="function" && typeof snap==="function"'),events=events[-3:])
    if x['op']=='expose':
        args=','.join(json.dumps(x[k]) for k in ['i','width','idx','data'])
        a=cdp('Runtime.evaluate',expression='snap('+args+')',awaitPromise=True,returnByValue=True)
        if 'exceptionDetails' in a:raise ValueError(a['exceptionDetails'].get('exception',{}).get('description','')[:480])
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
