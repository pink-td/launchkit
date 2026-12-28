"""Extract separately on a fresh replay. Admit only plates with reversible composition."""

from record import vm, op, pull, load, save, sha
from PIL import Image, ImageStat, ImageChops
import math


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


def assess(before, base, subject, box, out=None):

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


def extract(v, root, point, slot, key, change=None):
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
    scale = [a / b for a, b in zip(images[0].size, meta["viewport"])]
    box = [round(x * scale[i % 2]) for i, x in enumerate(meta["box"])]
    rect, _, _, err = assess(*images, box, out)
    images[2].crop(rect).save(out / "object.png")
    return dict(
        id=key,
        meta=meta,
        bounds=list(rect),
        imageSize=images[0].size,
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
                if source and result.get("source")==source}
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
            elif row.get("until",0)>row.get("at",0) and "at" in row:
                issues = [issue[1] for issue in result.get("issues",[])
                          if isinstance(issue,list) and len(issue)>1 and issue[0]==eid]
                region = row.get("changed") if kind=="result" else None
                choice.update(level="recorded",source=source,
                              range=[row["at"],row["until"]],region=region or [0,0,1536,864],
                              reason=next(iter(issues),result.get("reason","未取得可逆图层")),
                              limit="仅可跟拍、裁切原录像，不得单独移走对象或补造遮挡背景")
        choices.append(choice)
    return choices


def recover_layers(t, take, assets, requested):
    from explorer import Expedition

    folder = t.path / take["folder"]
    recipe = load(folder / "recipe.json")
    if not recipe.get("commands") or not requested:
        return dict(objects=[], reason="no reusable setup")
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
    with vm(1500) as v:
        cam.v = v
        v.serve()
        if v.load(t.src)["status"] != 0:
            raise ValueError("no snapshot")
        op(v, "init")
        for cmd in recipe["commands"]:
            cam.execute("shell", cmd)
        point = []
        for i, a in enumerate(actions):
            row = op(v, "step", actions=[a])["state"]
            if "x" in a:
                point = [a.get("x2", a["x"]), a.get("y2", a["y"])]
            if a["op"] in ("type", "key"):
                point = []
            for (eid, slot), purpose in todo.items():
                if eid != i - 1:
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
                    info = extract(v, out, point, slot, key, e.get("changed"))
                    if info:
                        objects.append(dict(info, event=eid, purpose=purpose))
                    else:
                        errors.append([eid, "no target"])
                except (ValueError, KeyError, OSError) as ex:
                    errors.append([eid, str(ex)[:110]])
            if i > max(event for event, slot in todo):
                break
    result = dict(objects=objects, issues=errors, source=take["raw"])
    save(folder / "layers.json", result)
    return result


def coord(v, size):
    return v * size if 0 <= v <= 1 else min(size, max(v, 0))


def tracks(plan, plates, direction):
    selected = direction.get("carry", [])
    if not isinstance(selected, list):
        return []
    available = {a["id"]: a for a in plates.get("objects", [])}
    out = []
    for item in selected:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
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
