"""Extract separately on a fresh replay. Admit only plates with reversible composition."""

from record import vm, op, pull, load, save, sha, deploy, traffic
from PIL import Image, ImageStat, ImageChops
import math, hashlib


def region_errors(diff, alpha, out=None):
    import numpy as np
    from PIL import ImageFilter

    error = np.asarray(diff).max(axis=2)
    opacity = np.asarray(alpha)
    # Include translucent interiors and a two-pixel band on both sides of the silhouette.
    edge = ((np.asarray(alpha.filter(ImageFilter.MaxFilter(5))) > 0)
            & (np.asarray(alpha.filter(ImageFilter.MinFilter(5))) < 255))
    metrics = {}
    for name, mask in (("edge", edge), ("target", opacity > 0),
                       ("background", (opacity == 0) & ~edge)):
        values = error[mask]
        stats = dict(pixels=int(values.size), peak=int(values.max(initial=0)),
                     mean=round(float(values.mean()), 5) if values.size else 0)
        if out is not None:
            path = out / (name + "-error.png")
            heat = np.where(mask, np.minimum(error.astype("uint16") * 16, 255), 0)
            Image.fromarray(heat.astype("uint8")).save(path)
            stats.update(file=path.name, sha=sha(path))
        metrics[name] = stats
    return metrics


def assess(before, base, subject, box, out=None, foreground=None):

    if before.size != base.size or subject.size != base.size:
        raise ValueError("size mismatch")
    alpha = subject.getchannel("A")
    rect = alpha.getbbox()
    if (
        not rect
        or rect[0] < box[0] - 24
        or rect[1] < box[1] - 24
        or rect[2] > box[2] + 24
        or rect[3] > box[3] + 24
    ):
        raise ValueError("uncertain silhouette")
    prior = before.convert("RGB")
    restored = Image.alpha_composite(
        base.convert("RGBA"), subject.convert("RGBA")
    ).convert("RGB")
    if foreground is not None:
        if foreground.size!=before.size or not foreground.getchannel("A").getbbox():
            raise ValueError("missing occlusion layer")
        restored=Image.alpha_composite(restored.convert("RGBA"),foreground).convert("RGB")
    diff = ImageChops.difference(restored, prior)
    regions = region_errors(diff, alpha, out)
    if out is not None:
        save(out/"errors.json", regions)
        restored.save(out/"restored.png")
        diff.save(out/"difference.png")
        left, top, right, bottom = rect
        crop = (max(0,left-12), max(0,top-12), min(prior.width,right+12),
                min(prior.height,bottom+12))
        w, h = prior.crop(crop).size
        pair = Image.new("RGB", (2*w+2, h), "#777777")
        pair.paste(prior.crop(crop))
        pair.paste(restored.crop(crop), (w+2,0))
        pair.save(out/"comparison.png")
    if any(row["peak"] > 16 or row["mean"] > 1.8 for row in regions.values()):
        raise ValueError("local reconstruction error: " + max(regions, key=lambda k: regions[k]["peak"]))
    err = max(ImageStat.Stat(diff.crop(rect)).mean)
    impact = max(
        ImageStat.Stat(
            ImageChops.difference(prior, base.convert("RGB")).crop(rect)
        ).mean
    )
    outside = diff.copy()
    outside.paste((0, 0, 0), rect)
    if impact < 1 or err > 1.8 or max(ImageStat.Stat(outside).mean) > 0.45:
        raise ValueError("plate drift or masked subject")
    return rect, restored, diff, round(err, 4)


def extract(v, root, point, slot, key, change=None, check_anchor=None):
    meta = op(v, "separate", point=point, slot=slot, change=change or [])
    if not meta.get("box"):
        return
    out = root / key
    out.mkdir(exist_ok=True, parents=True)
    images = []
    for k in ("before", "plate", "subject"):
        pull(v, k + ".bin", out / (k + ".png"), 12 * 1024**2)
        with Image.open(out / (k + ".png")) as img:
            images.append(img.convert("RGBA"))
    if check_anchor:
        check_anchor(dict(id=key,meta=meta,source=sha(out/"before.png")))
    scale = [a / b for a, b in zip(images[0].size, meta["viewport"])]
    box = [round(x * scale[i % 2]) for i, x in enumerate(meta["box"])]
    # Native scrollbars may survive CSS masking. Only discard pixels outside
    # the DOM box plus the existing shadow allowance, never invent alpha.
    w, h = images[2].size
    l, t, r, b = box
    limit = (max(0,l-24),max(0,t-24),min(w,r+24),min(h,b+24))
    isolated = Image.new("RGBA", (w,h))
    isolated.paste(images[2].crop(limit), limit)
    rect = isolated.getchannel("A").getbbox()
    if not rect or any(a==v and a!=border for a,v,border in zip(rect,limit,(0,0,w,h))):
        raise ValueError("uncertain silhouette at crop boundary")
    images[2] = isolated
    isolated.save(out/"subject.png")
    foreground=None
    if meta.get("front"):
        pull(v,"front.bin",out/"front.png",12*1024**2)
        with Image.open(out/"front.png") as image:
            foreground=image.convert("RGBA")
    rect, _, _, err = assess(*images, box, out,foreground)
    clip=meta.get("semantic",{}).get("clip",[0,0,*meta["viewport"]])
    bounds=[round(v*scale[i%2]) for i,v in enumerate(clip)]
    movement=[bounds[0]-rect[0],bounds[1]-rect[1],bounds[2]-rect[2],bounds[3]-rect[3]]
    if movement[0]>0 or movement[1]>0 or movement[2]<0 or movement[3]<0:
        raise ValueError("shadow outside clipping region")
    images[2].crop(rect).save(out / "object.png")
    return dict(
        id=key,
        meta=meta,
        bounds=list(rect),
        imageSize=images[0].size,
        moveRange=movement,
        foreground=sha(out/"front.png") if foreground is not None else None,
        mae=err,
        regions=load(out/"errors.json"),
        reconstruction={p:sha(out/p) for p in ("restored.png", "comparison.png",
                        "difference.png", "errors.json", "subject.png")},
        source=sha(out / "before.png"),
        plate=sha(out / "plate.png"),
        subject=sha(out / "object.png"),
    )


def layer_options(requests, result, take, events, usable):
    """Never imply that a recorded region can reveal a hidden background."""
    rows = {row["id"]:row for row in events if row["id"] in usable}
    source = take.get("raw")
    isolated = {(obj["event"],obj["id"]) for obj in result["objects"]
                if source and result.get("source")==source and not obj.get("foreground")}
    choices = []
    for request in requests:
        if not isinstance(request,dict):
            continue
        eid,kind = request.get("event"),request.get("kind")
        slot = {"target":0,"group":1,"result":2}.get(kind) if isinstance(kind,str) else None
        row = rows.get(eid) if type(eid) is int else None
        key = f"anchor-{eid}-{slot}"
        choice = dict(event=eid,kind=kind,level="unavailable",limit="缺少可用实拍，不得模拟遮挡内容")
        if row and slot is not None and source:
            if (eid,key) in isolated:
                choice.update(level="independent",source=source,object=key,limit="仅已验证的前景与底板")
            elif (all(type(row.get(k)) in (int,float) and math.isfinite(row[k])
                      for k in ("at","until")) and 0 <= row["at"] < row["until"]):
                issues = [issue[1] for issue in result.get("issues",[])
                          if isinstance(issue,list) and len(issue)>1 and issue[0]==eid]
                region = row.get("changed") if kind=="result" else None
                if not (isinstance(region,(list,tuple)) and len(region)==4
                        and all(type(v) in (int,float) for v in region)
                        and 0<=region[0]<region[2]<=1536 and 0<=region[1]<region[3]<=864):
                    region = [0,0,1536,864]
                choice.update(level="recorded",source=source,
                              range=[row["at"],row["until"]],region=region or [0,0,1536,864],
                              reason=next(iter(issues),result.get("reason","未取得可逆图层")),
                              limit="仅可跟拍、裁切原录像，不得单独移走对象或补造遮挡背景")
        choices.append(choice)
    return choices


def require_identity(meta,recorded,replay):
    for field in ("semantic","front"):
        identity=meta.get(field)
        if not identity:
            continue
        for state in (recorded,replay):
            matches=[row for row in state.get("identities",[]) if row.get("identity")==identity["identity"]]
            if matches!=[identity]:
                raise ValueError("missing, ambiguous or changed "+field+" anchor")


def align(folder, event, recorded, replay, obj):
    """Compare at the recorded event clock, never pick a lookalike from another event."""
    from projector import Reader
    from io import BytesIO
    import numpy as np
    from hub import digest
    require_identity(obj["meta"],recorded,replay)
    if (not recorded.get("nodes") and not obj["meta"].get("semantic")) or event.get("nodes") != recorded.get("nodes"):
        raise ValueError("capture layout mismatch")
    state = {k: recorded.get(k) for k in ("url","text","nodes","inputs")}
    if state != {k: replay.get(k) for k in state}:
        raise ValueError("replay state or layout mismatch")
    reader = Reader(folder)
    try:
        j = reader.index(event["until"])
        stamp = reader.times[j]
        # CDP emits no new frame while the screen is unchanged.
        if not event["at"] <= stamp <= event["until"]:
            raise ValueError("no source frame at anchor")
        frame = reader.data(j)
    finally:
        reader.file.close()
    before = folder/"layers"/obj["id"]/"before.png"
    if sha(before) != obj["source"]:
        raise ValueError("changed replay reference")
    def raster(image):
        return np.asarray(image.convert("RGB").resize((384,216), Image.Resampling.BILINEAR),
                          dtype="int16")
    with Image.open(BytesIO(frame)) as src, Image.open(before) as ref:
        delta = abs(raster(src)-raster(ref)).max(axis=2)
    meta = obj["meta"]
    if obj["id"].endswith(("-0","-1")) and "x" in event:
        x,y = event.get("x2",event["x"]), event.get("y2",event["y"])
        left,top,right,bottom = meta["box"]
        if not (left <= x <= right and top <= y <= bottom):
            raise ValueError("replay target misses recorded point")
    l,t,r,b = [round(v*n/meta["viewport"][i%2])
               for i,(v,n) in enumerate(zip(meta["box"],(384,216,384,216)))]
    region = delta[t:b,l:r]
    if not region.size:
        raise ValueError("empty replay target")
    stats = dict(event=event["id"], time=stamp, frame=j, until=event["until"],
                 state=digest(state), sourceFrame=hashlib.sha256(frame).hexdigest(),
                 replay=obj["source"], box=meta["box"], target=float(region.mean()), scene=float(delta.mean()),
                 worstTile=float(delta.reshape(27,8,48,8).mean(axis=(1,3)).max()))
    if stats["target"]>7 or stats["scene"]>3 or stats["worstTile"]>24:
        raise ValueError("source pixel drift frame %d target %.2f scene %.2f tile %.2f" %
                         (j, stats["target"],stats["scene"],stats["worstTile"]))
    return stats


def recover_layers(t, take, assets, requested):
    from explorer import Expedition

    folder = t.path / take["folder"]
    recipe = load(folder / "recipe.json")
    simulated = take["mode"] == "stateful"
    if not requested or (not simulated and not recipe.get("commands")):
        return dict(objects=[], reason="no reusable setup")
    evidence = load(folder / "evidence.json")
    views = evidence["views"][1:] if simulated else evidence
    if simulated:
        from state_replay import environment
        if recipe.get("environment") != environment(t.path):
            return dict(objects=[], reason="changed environment")
    cam = Expedition(t, t.src, take["folder"])
    cam.stage = take["mode"]
    actions = recipe["actions"]
    out = folder / "layers"
    todo = {}
    for req in requested:
        if type(req) != dict:
            continue
        event = req.get("event")
        if type(event) != int or not 0 <= event < len(assets["events"]):
            continue
        slot = {"target": 0, "group": 1, "result": 2}.get(req.get("kind"))
        if slot is not None:
            todo[(event, slot)] = req.get("purpose", "")
    if not todo:
        return dict(objects=[], reason="no target")
    objects = []
    errors = []
    anchors = {}
    with vm(1500) as v:
        cam.v = v
        if simulated:
            deploy(v,t.path)
        else:
            v.serve(t.path/"dependencies.jsonl")
            if v.load(t.src)["status"] != 0:
                raise ValueError("no snapshot")
        op(v, "init")
        for cmd in recipe.get("commands",[]):
            cam.execute("shell", cmd)
        if recipe.get("mount"):
            from showcase import await_sample
            await_sample(v,recipe["mount"])
        point = []
        for i, a in enumerate(actions):
            row = op(v, "step", actions=[a])["state"]
            if "x" in a:
                point = [a.get("x2", a["x"]), a.get("y2", a["y"])]
            if a["op"] in ("type", "key"):
                point = []
            for (eid, slot), purpose in todo.items():
                if eid != i - (0 if simulated else 1):
                    continue
                e = assets["events"][eid]
                if e.get("view") and row["text"][:430] != e["view"]:
                    errors.append(
                        [
                            eid,
                            "replay mismatch",
                            str(row["url"])[:90],
                            row["text"][:120],
                            e["view"][:120],
                        ]
                    )
                    continue
                key = f"anchor-{eid}-{slot}"
                try:
                    def check_anchor(ref):
                        anchors[key] = align(folder, e, views[i], row, ref)
                    info = extract(v, out, point, slot, key, e.get("changed"),check_anchor)
                    if info:
                        identity=info["meta"].get("semantic",{}).get("identity")
                        info["identity"]=identity
                        info["interval"]=[anchors[key]["time"],e["until"]]
                        info["planeIds"]={role:hashlib.sha256(str([take["raw"],eid,identity,role]).encode()).hexdigest()
                                          for role in ("base","subject","front") if role!="front" or info["foreground"]}
                        if info["foreground"]:
                            errors.append([eid,"occluded subject: retain native grouping"])
                        objects.append(dict(info, event=eid, purpose=purpose, alignment=anchors[key]))
                    else:
                        errors.append([eid, "no target"])
                except (ValueError, KeyError, OSError) as ex:
                    errors.append([eid, str(ex)[:110]])
            if not simulated and i > max(event for event, slot in todo):
                break
        if simulated:
            from state_replay import assertions
            from location_unit import state_proof
            if not recipe.get("assertions") or assertions(state_proof(traffic(v))) != recipe["assertions"]:
                objects.clear()
                anchors.clear()
                errors.append(["service", "replay readback mismatch"])
    result = dict(objects=objects, issues=errors, source=take["raw"], anchors=anchors)
    save(folder / "layers.json", result)
    return result


def coord(v, size):
    return v * size if 0 <= v <= 1 else min(size, max(v, 0))


def tracks(plan, plates, direction, *, take=None):
    if take is not None and (not take.get("raw") or plates.get("source") != take["raw"]):
        return []
    selected = direction.get("carry", [])
    if not isinstance(selected, list):
        return []
    available = {a["id"]: a for a in plates.get("objects", []) if not a.get("foreground")}
    out = []
    for item in selected:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            continue
        if item.get("leadScenes")==2:
            continue
        obj = available.get(item["id"])
        if not obj:
            continue
        for n, s in enumerate(plan["scenes"]):
            match = next((e for e in s["events"] if e["id"] == obj["event"]), None)
            if not match:
                continue
            cut = match["stop"]
            nxt = plan["scenes"][n + 1] if n + 1 < len(plan["scenes"]) else None
            seam = cut == s["end"] and nxt is not None
            # Internal action boundaries can still show an inline detail. Never obscure the next input.
            lo = int(match["time"] * 30) + 3
            hi = (
                (
                    int(nxt["events"][0]["time"] * 30) - 2
                    if nxt["events"]
                    else min(cut + 20, nxt["end"] - 6)
                )
                if seam
                else cut - 1
            )
            if seam and hi - cut < 3:
                seam = False
                hi = cut - 1
            if not seam:
                cut = (lo + hi) // 2
            span = min(15, cut - lo, 18 if seam else hi - cut)
            if span < 8 or any(abs(x["cut"] - cut) < 40 for x in out):
                continue

            def val(k, v):
                return (
                    item[k]
                    if type(item.get(k)) in (float, int) and math.isfinite(item[k])
                    else v
                )

            out.append(
                dict(
                    id=obj["id"],
                    bounds=obj["bounds"],
                    crossScene=seam,
                    start=cut - span,
                    cut=cut,
                    end=min(hi, cut + span),
                    x=coord(val("x", 960), 1920),
                    y=coord(val("y", 540), 1080),
                    scale=val("scale", 1.65),
                    source=obj["subject"],
                    plate=obj["plate"],
                )
            )
    return out


def embed_assets(plan, folder):
    import base64

    textures = {}
    for tr in plan.get("actorTracks", []):
        item = folder / tr["id"]
        data = []
        for k, field in [("plate", "plate"), ("object", "source")]:
            path = item / (k + ".png")
            if sha(path) != tr[field]:
                raise ValueError("changed layer")
            data.append(base64.b64encode(path.read_bytes()).decode("ascii"))
        textures[tr["id"]] = data
    return textures
