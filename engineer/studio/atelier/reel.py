"""Embedded into the guest; a separate CDP session listens while input is replayed."""

rec = None


def instant():
    return time.monotonic()


def startCamera():
    global rec
    import websocket

    url = json.load(
        urllib.request.urlopen("http://127.0.0.1:9222/json/list", timeout=2)
    )[0]["webSocketDebuggerUrl"]
    sock = websocket.create_connection(url, suppress_origin=True, timeout=4)
    sock.send(
        json.dumps(
            dict(
                id=1,
                method="Page.startScreencast",
                params=dict(
                    format="jpeg",
                    quality=90,
                    maxWidth=1920,
                    maxHeight=1080,
                    everyNthFrame=1,
                ),
            )
        )
    )
    rec = dict(start=instant(), frames=[], events=[], stop=False)
    state = rec

    def worker():
        offset = instant() - time.time()
        try:
            with open("/tmp/video.bin", "wb") as stream:
                while not state["stop"]:
                    try:
                        item = json.loads(sock.recv())
                    except websocket.WebSocketTimeoutException:
                        continue
                    if item.get("method") != "Page.screencastFrame":
                        continue
                    p = item["params"]
                    sock.send(
                        json.dumps(
                            dict(
                                id=2,
                                method="Page.screencastFrameAck",
                                params={"sessionId": p["sessionId"]},
                            )
                        )
                    )
                    ts = p["metadata"].get("timestamp", time.time()) + offset
                    data = base64.b64decode(p["data"])
                    if stream.tell() > 175000000:
                        raise ValueError("recording limit")
                    stream.write(data)
                    state["frames"].append([round(ts - state["start"], 6), len(data)])
        except Exception as exc:
            state["fault"] = str(exc)[:200]
        finally:
            sock.close()

    state["thread"] = threading.Thread(target=worker, daemon=True)
    state["thread"].start()
    for _ in range(40):
        if state["frames"]:
            break
        time.sleep(0.05)
    time.sleep(0.42)


def stopCamera():
    global rec
    time.sleep(0.8)
    rec["end"] = instant()
    rec["stop"] = True
    rec.pop("thread").join(7)
    result = rec
    rec = None
    Path("/tmp/time.json").write_text(json.dumps(result))
    return len(result["frames"])


def log_event(a):
    if rec:
        rec["events"].append(dict(time=round(instant() - rec["start"], 5), **a))


def sample():
    data = js(observe)
    # visible semantic labels, including non-button controls in component frameworks
    data["scrollY"] = js("Math.max(0,Math.floor(scrollY))")
    data["nextViewport"] = js("Math.max(0,Math.min(Math.floor(innerHeight*.75),document.scrollingElement.scrollHeight-scrollY-innerHeight))")
    data["nodes"] = js(
        """((rows)=>rows.length<=320?rows:rows.slice(0,240).concat(rows.slice(-80)))(Array.from(document.querySelectorAll('input,textarea,button,[role=menuitem],.el-menu-item,td .cell, .el-dropdown-menu__item,.el-select-dropdown__item, .el-submenu__title, [role=tab],.el-message__content')).map(e=>{const r=e.getBoundingClientRect();return [e.tagName,(e.placeholder||e.innerText||e.title||'').trim().slice(0,50),Math.round(r.left+r.width/2),Math.round(r.top+r.height/2),Math.round(r.width),Math.round(r.height)]}).filter(x=>x[4]>0&&x[5]>0&&x[3]>0&&x[3]<900))"""
    )
    # Repeated siblings often implement drag targets without native controls.
    # Preserve DOM order and visible centres without assigning semantic identity.
    data["groups"] = js("""(()=>{
      const groups=[];
      for(const parent of Array.from(document.querySelectorAll('body *')).slice(0,800)){
        if(groups.length>=10)break;
        if(parent.childElementCount<2 || parent.closest('nav,header,footer,[role=navigation]'))continue;
        const items=[];
        for(const el of Array.from(parent.children).slice(0,100)){
          const r=el.getBoundingClientRect(),x=Math.round(r.left+r.width/2),y=Math.round(r.top+r.height/2);
          if(x<0||x>=innerWidth||y<0||y>=innerHeight||r.height<8||r.height>innerHeight/2||r.width<8)continue;
          const label=(el.getAttribute('aria-label')||el.innerText||'').trim();
          if(!label||label.length>80||!el.contains(document.elementFromPoint(x,y)))continue;
          items.push([label.slice(0,40),x,y,el.tagName]);
          if(items.length===12)break;
        }
        if(items.length>=2&&items.every(i=>i[3]===items[0][3]))groups.push(items.map(i=>i.slice(0,3)));
      }
      return groups;
    })()""")
    if "SEMANTIC_MAP" in globals():
        data["identities"]=js(SEMANTIC_MAP+"(null)")
    data["commands"] = js(
        """Array.from(document.querySelectorAll('button,[role=button]')).filter(e=>e.offsetHeight>0&&!e.disabled).map(e=>e.innerText.trim()).filter(Boolean).slice(-22)"""
    )
    data["layers"] = js(
        """Array.from(document.querySelectorAll('canvas,svg,[contenteditable],a,button,input,textarea,select,[role],[draggable=true],img,h1,h2,pre,output')).map((e,i)=>{let r=e.getBoundingClientRect();return [i,e.nodeName,(e.getAttribute('aria-label')||e.title||e.innerText||e.id||'').trim().slice(0,38),...[r.left,r.top,r.width,r.height].map(Math.round)]}).filter(a=>a[5]>1&&a[6]>1&&a[4]+a[6]>0&&a[4]<864&&a[3]<1536).slice(0,95)"""
    )
    data["error"] = events[-2:]
    return data


def camera_context(a):
    point = json.dumps([a.get("x"),a.get("y")])
    return js("""(([x,y])=>{const e=document.activeElement,frames=[];
      let doc=document;
      if(Number.isFinite(x)&&Number.isFinite(y)){
        for(let i=0;i<8;i++){
          const el=doc.elementFromPoint(x,y);
          if(!el||el.tagName!=='IFRAME')break;
          const r=el.getBoundingClientRect(), kx=r.width/el.offsetWidth,ky=r.height/el.offsetHeight;
          if(!el.contentDocument||!kx||!ky){frames.push({unavailable:true});break}
          x=(x-r.left)/kx-el.clientLeft;y=(y-r.top)/ky-el.clientTop;
          doc=el.contentDocument;
          frames.push({box:[r.x,r.y,r.width,r.height],scale:[kx,ky],
            border:[el.clientLeft,el.clientTop],point:[x,y],
            scroll:[doc.defaultView.scrollX,doc.defaultView.scrollY]})
        }
      }
      return {viewport:[innerWidth,innerHeight],pixelRatio:devicePixelRatio,frames,
       zoom:visualViewport.scale,scroll:[scrollX,scrollY],
       focus:e?[e.tagName,e.id.slice(0,80)]:null,url:location.pathname.slice(0,240)}})("""+point+")")


def drag_input(a):
    x,y,tx,ty=(float(a[k]) for k in ("x","y","x2","y2"))
    if not (0<=x<1536 and 0<=tx<1536 and 0<=y<864 and 0<=ty<864):
        raise ValueError("drag outside viewport")
    mouse("mouseMoved",x,y,"none")
    points=[]
    def mark(kind,x,y):
        if rec:
            points.append([kind,round(instant()-rec["start"],6),x,y])
    mark("press",x,y)
    mouse("mousePressed",x,y,down=1)
    try:
        for i in range(1,18):
            px,py=x+(tx-x)*i/17,y+(ty-y)*i/17
            # A synchronous browser round trip is already part of this sample.
            # Do not add another full frame or burst to catch up after a late ack.
            due=instant()+1/60
            mark("move",px,py)
            mouse("mouseMoved",px,py,down=1)
            time.sleep(max(0,due-instant()))
        if a.get("cancel") is True:
            mark("escape",tx,ty)
            action(dict(op="key",text="Escape"))
    finally:
        mark("release",tx,ty)
        mouse("mouseReleased",tx,ty)
    if rec:
        rec.setdefault("gestures",[]).append(dict(start=points[0][1],end=points[-1][1],points=points))


def response_wait(state, now, deadline, active, last_motion):
    """A cursor blink or a single repainted frame must not restart the wait."""
    stamps = state["frames"]
    elapsed = now-state["start"]
    if active:
        last_motion = now
    elif len(stamps)>=3 and elapsed-stamps[-3][0]<=.28:
        last_motion = max(last_motion or 0,state["start"]+stamps[-1][0])
    if last_motion is None or now-last_motion>=.58:
        return "idle",last_motion
    if now>=deadline:
        return "limit",last_motion
    return "wait",last_motion


def settle_response():
    begin = instant()
    deadline = begin+3
    last_motion = None
    while True:
        try:
            active = js("""document.getAnimations().some(a=>{
              if(a.playState!=='running' || !a.effect || !a.effect.target ||
                 !Number.isFinite(a.effect.getComputedTiming().endTime))return false;
              const b=a.effect.target.getBoundingClientRect();
              return b.width>0&&b.height>0&&b.right>0&&b.bottom>0&&b.left<innerWidth&&b.top<innerHeight
            })""") is True
        except ValueError:
            active = False
        now = instant()
        status,last_motion = response_wait(rec,now,deadline,active,last_motion)
        if status!="wait":
            return dict(status=status,extra=round(now-begin,4),active=active,
                        lastMotion=round(last_motion-rec["start"],5) if last_motion is not None else None,
                        frameCount=len(rec["frames"]))
        time.sleep(.08)


def perform(actions):
    if globals().get("_replay_hover") is not None:
        release_replay_hover()
    rows = []
    for position,a in enumerate(actions[:25]):
        op = a["op"]
        if op == "goto":
            route = a["route"]
            if not route.startswith(("/", "#")) or route.startswith("//"):
                raise ValueError("invalid route")
            a = dict(
                op="open",
                url="http://127.0.0.1:8090" + ("/" if route[0] == "#" else "") + route,
            )
        if op == "button":
            label = json.dumps(a["text"])
            xy = js(
                """(()=>{let all=Array.from(document.querySelectorAll('button,[role=button]')).filter(e=>e.offsetHeight>0&&!e.disabled&&e.innerText.trim()==="""
                + label
                + """);if(!all.length)return null;let el=all.at(-1);el.scrollIntoView({block:'center',behavior:'instant'});let r=el.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()"""
            )
            if not xy:
                raise ValueError("no button with requested label " + a["text"])
            time.sleep(0.29)
            a = dict(op="button", text=a["text"], x=xy[0], y=xy[1])
        if "id" in a:
            xy = js(
                "(()=>{let e=window._lk["
                + str(int(a["id"]))
                + "];if(!e||!e.isConnected)return null;let r=e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()"
            )
            if not xy:
                raise ValueError("element not found")
            a = {k: v for k, v in a.items() if k != "id"}
            a.update(x=xy[0], y=xy[1])
        if rec:
            log_event(dict(input=a,before=camera_context(a)))
        if op=="drag":
            drag_input(a)
        else:
            action(dict(a, op="click") if op == "button" else a)
        time.sleep(0.48)
        if rec:
            if position==min(25,len(actions))-1:
                time.sleep(.75)
            if op in ("click","button","key","fill","type","drag"):
                rec["events"][-1]["settling"]=settle_response()
            rec["events"][-1]["after"]=camera_context(a)
            rec["events"][-1]["observedUntil"]=round(instant()-rec["start"],5)
        rows.append(a)
    if not rec or not rows:
        time.sleep(0.75)
    state = sample()
    log_event(
        dict(
            view=state.get("text", "")[:1200],
            nodes=state["nodes"],
            layers=state["layers"],
        )
    )
    return dict(state=state, actions=rows)


def additional(x):
    if x["op"] == "init":
        if not web:
            start()
        cdp(
            "Emulation.setDeviceMetricsOverride",
            width=1536,
            height=864,
            deviceScaleFactor=1.25,
            mobile=False,
        )
        return perform([dict(op="open", url="http://127.0.0.1:8090/")])
    if x["op"] == "startCamera":
        startCamera()
        return dict(started=True)
    if x["op"] == "stopCamera":
        return dict(frames=stopCamera())
    if x["op"] == "step":
        return perform(x["actions"])
    if x["op"] == "traffic":
        rows = (
            [json.loads(v) for v in Path("/tmp/traffic").read_text().splitlines()]
            if Path("/tmp/traffic").exists()
            else []
        )
        return dict(rows=rows[-60:])
