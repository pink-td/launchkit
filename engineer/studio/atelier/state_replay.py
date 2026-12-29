"""Bind replay to the original build and a fresh instance of the simulated state."""
from record import START, HERE, sha, load
from pathlib import Path
from build import module_id


def environment(root):
    build, source = (load(root / n) for n in ("build.json", "source.json"))
    if any(build.get(k) != source[k] for k in ("repo", "source", "client", "web", "sub")):
        raise ValueError("stale source")
    if build["digest"] != sha(root / "app.tgz") or build["lock"] != sha(root / "lock.json"):
        raise ValueError("stale build or dependency lock")
    projection = root / "projection.json"
    return dict(module=module_id(build),app=build["digest"], lock=build["lock"], build=sha(root / "build.json"),
                source=source["source"]["hash"], client=source["client"]["hash"],
                seed=sha(root / "service.py"), contract=sha(root / "contract.md"),
                projection=sha(projection) if projection.exists() else None,
                server=sha(HERE / "server.py"), start=START,
                health="running + browser init + successful API response")


def assertions(checks):
    return [{k: v for k,v in hit.items() if k not in ("prior", "stamp", "again")}
            for hit in checks["transitions"]]


def restore(root, take, source, spec):
    from writers import valid_media
    name = take.get("folder", "")
    if (take.get("mode") != "stateful" or not name.startswith("raw-")
            or Path(name).name != name or take.get("sourceHash") != source
            or take.get("briefHash") != spec):
        return None
    folder = root / name
    if not valid_media(folder, take):
        return None
    recipe = load(folder / "recipe.json")
    if (recipe.get("briefHash") != spec or recipe.get("environment") != environment(root)
            or recipe["environment"]["source"] != source
            or take.get("module",recipe["environment"]["module"]) != recipe["environment"]["module"]):
        return None
    expected = assertions(take["route"]["proof"])
    if not expected or not recipe.get("actions") or recipe.get("assertions") != expected:
        return None
    return recipe


def detail(folder, views, hit):
    """Export a crop of the actual final frame around a unique visible entity."""
    from projector import Reader
    from PIL import Image
    from io import BytesIO
    nodes = views[-1]["nodes"]
    anchors = [y for _, text, x, y, w, h in nodes
               if text == str(hit["id"]) and 0 < y < 864 and 0 < x < 1536 and w > 0 and h > 0]
    if len(anchors) != 1:
        raise ValueError("result identity missing or ambiguous")
    y, = anchors
    line = [(x-w/2, x+w/2) for _, text, x, cy, w, h in nodes
            if text and abs(cy-y) < 5 and 0 < x < 1536 and h < 72]
    if len(line) < 2:
        raise ValueError("result row not visible")
    box = [max(0, int(min(x for x,_ in line))-12), max(0,int(y)-52),
           min(1536,int(max(x for _,x in line))+12), min(864,int(y)+52)]
    reader = Reader(folder)
    try:
        with Image.open(BytesIO(reader.data(reader.index(1e9)))) as image:
            image.resize((1536,864)).crop(box).save(folder/"detail.png")
    finally:
        reader.file.close()
    return dict(file="detail.png", box=box, sha=sha(folder/"detail.png"), id=hit["id"])
