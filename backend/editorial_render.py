"""Silent, source-labelled editorial preview from licensed tracked raster images.

This route never builds or launches the target. It may not create a native
candidate, replace a failure, or grant permission to publish a project's brand.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote

from backend import evidence_reel as E
from backend.core import DATA, ROOT
from backend.selective_documentary import COVERAGE as SELECTED_COVERAGE, scope as source_scope
from tools.media_workspace import enough_for

SCHEMA = "launchkit.editorial-fallback.v1"
RECIPE = "editorial-source-cut/1"
DISCOVERY = "launchkit-documentary-assets/v1"
RASTER_FORMATS = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}
CANVAS = (1920, 1080)
FPS = 30
SHOT = 5
LIMIT = 32 * 1024 * 1024
ASSET_LIMIT = 6 * 1024 * 1024
LABEL = "Project documentation / No live interaction verified"
LICENSES = {
    "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/",
    "CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
}
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
DID = re.compile(r"diag-[0-9a-f]{18}")
REPO = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}")
SAFE_LEAF = re.compile(r"[\w .-]{1,120}", re.ASCII)


class EditorialBlocked(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _valid(rex, value):
    return isinstance(value, str) and rex.fullmatch(value) is not None


def _bounded_text(value, maximum):
    return (
        isinstance(value, str)
        and 0 < len(value) <= maximum
        and value.strip() == value
        and value.isprintable()
    )


def _parts(path):
    if not isinstance(path, str) or len(path) > 240:
        return False
    return all(
        _valid(SAFE_LEAF, piece) and piece not in (".", "..") and piece.strip() == piece
        for piece in path.split("/")
    )


def _package(did):
    if not _valid(DID, did):
        raise EditorialBlocked("invalid_editorial_task_id")
    return E.secure(DATA, "editorial-fallback", did)


def _draft(discovery, *, min_assets=2):
    if type(min_assets) is not int or min_assets not in (1, 2):
        raise EditorialBlocked("editorial_invalid_minimum_views")
    receipt = getattr(discovery, "receipt", None)
    assets = getattr(discovery, "assets", None)
    if not (
        isinstance(receipt, dict)
        and receipt.get("schema") == DISCOVERY
        and receipt.get("source") == "tracked_project_raster"
        and receipt.get("nativeProof") is False
        and receipt.get("publicationReviewRequired") is True
        and _valid(REPO, receipt.get("repo"))
        and _valid(HEX40, receipt.get("revision"))
        and source_scope(receipt)
    ):
        raise EditorialBlocked("editorial_discovery_identity_invalid")
    if receipt.get("status") != "materials_found":
        raise EditorialBlocked("editorial_no_licensed_material")
    details = receipt.get("assets")
    if not (isinstance(details, list) and isinstance(assets, tuple)
            and min_assets <= len(assets) == len(details) <= 8):
        raise EditorialBlocked("editorial_needs_two_distinct_licensed_views")
    result = []
    paths, digests = set(), set()
    for meta, asset in zip(details, assets):
        if not isinstance(meta, dict):
            raise EditorialBlocked("editorial_asset_metadata_invalid")
        row = {key: meta.get(key) for key in
               ("path", "mediaType", "width", "height", "sha256", "license", "credit",
                "licenseSource", "licenseURL")}
        data = getattr(asset, "data", None)
        lic = row["license"]
        credit = row["credit"]
        w, h = row["width"], row["height"]
        if not (
            isinstance(data, bytes) and 32 <= len(data) <= ASSET_LIMIT
            and _valid(HEX64, row["sha256"]) and _sha(data) == row["sha256"]
            and row["sha256"] not in digests
            and _parts(row["path"]) and row["path"].casefold() not in paths
            and isinstance(row["mediaType"], str) and row["mediaType"] in RASTER_FORMATS
            and type(w) is int and type(h) is int
            and 320 <= w <= 3840 and 180 <= h <= 2160 and w*h <= 5_000_000
            and isinstance(lic, str) and lic in LICENSES and row["licenseURL"] == LICENSES[lic]
            and _parts(row["licenseSource"]) and _bounded_text(credit, 240)
        ):
            raise EditorialBlocked("editorial_asset_metadata_invalid")
        for rk, ak in (("path", "path"), ("mediaType", "media_type"), ("width", "width"),
                       ("height", "height"), ("sha256", "sha256"), ("license", "license"),
                       ("credit", "credit"), ("licenseSource", "license_source")):
            if row[rk] != getattr(asset, ak, None):
                raise EditorialBlocked("editorial_asset_identity_mismatch")
        paths.add(row["path"].casefold())
        digests.add(row["sha256"])
        base = f"https://github.com/{receipt['repo']}/blob/{receipt['revision']}/"
        treatment="Uncropped resize and matte; disclosure overlays outside the image."
        if "originalSha256" in meta or "rasterProjection" in meta or getattr(asset,"original_sha256",None):
            from backend.screenshot_table import _ALLOWED_TABLES
            original_hash=meta.get("originalSha256")
            projection=meta.get("rasterProjection")
            if not (_valid(HEX64,original_hash) and original_hash!=row["sha256"] and
                    original_hash==getattr(asset,"original_sha256",None) and
                    projection==getattr(asset,"projection",None)=="jpeg-single-upright-exif-removed-before-decode" and
                    row["licenseSource"] in _ALLOWED_TABLES and row["mediaType"]=="image/jpeg"):
                raise EditorialBlocked("editorial_asset_projection_identity_invalid")
            row.update(originalSha256=original_hash,normalizedRasterSha256=row["sha256"],
                       rasterProjection=projection)
            treatment="Single upright Exif header removed before decode; uncropped resize and matte."
        if receipt.get("sourceCoverage")==SELECTED_COVERAGE:
            witnesses={w["path"]:w for w in receipt["materialWitnesses"]}
            source_sha=row.get("originalSha256") or row["sha256"]
            if (witnesses.get(row["path"],{}).get("sha256")!=source_sha
                    or row["licenseSource"] not in witnesses
                    or row["licenseSource"] in ("README.md","CONTENT-LICENSE.md")):
                raise EditorialBlocked("editorial_selected_source_identity_mismatch")
        row.update(treatment=treatment,originalURL=base+quote(row["path"], safe="/"),
                   rightsEvidenceURL=base+quote(row["licenseSource"], safe="/"))
        result.append((row, data))
    return receipt, result


def _frame(repo, index, count, row, data):
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    try:
        rgb = Image.open(io.BytesIO(data), formats=(RASTER_FORMATS[row["mediaType"]],))
        if (rgb.size != (row["width"], row["height"])
            or rgb.format != RASTER_FORMATS[row["mediaType"]]
            or getattr(rgb, "n_frames", 1) != 1):
            raise EditorialBlocked("editorial_original_raster_mismatch")
        rgb.verify()
        with Image.open(io.BytesIO(data), formats=(RASTER_FORMATS[row["mediaType"]],)) as original:
            original = ImageOps.exif_transpose(original)
            rgba = original.convert("RGBA")
            plain = Image.new("RGB", rgba.size, "#f1f4f7")
            plain.paste(rgba, mask=rgba.getchannel("A"))
        fitted = ImageOps.contain(plain, (1672, 830), Image.Resampling.LANCZOS)
    except (ValueError, OSError, SyntaxError) as exc:
        if isinstance(exc, EditorialBlocked):
            raise
        raise EditorialBlocked("editorial_original_raster_unreadable") from exc

    canvas = Image.new("RGB", CANVAS, "#11191f")
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, CANVAS[0], 105), fill="#101820")
    draw.rectangle((0, 988, CANVAS[0], CANVAS[1]), fill="#101820")
    draw.rectangle((60, 40, 65, 75), fill="#81dad0")
    draw.text((85, 32), LABEL, font=ImageFont.load_default(size=34), fill="#f1f7f7")
    draw.text((83, 1019), repo, font=ImageFont.load_default(size=26), fill="#dce8eb")
    badge = f"DOCUMENTED VIEW  {index:02d} / {count:02d}"
    draw.text((1839, 1018), badge, font=ImageFont.load_default(size=24), anchor="ra", fill="#9fccc8")
    x, y = (CANVAS[0] - fitted.width)//2, 132+(830-fitted.height)//2
    draw.rectangle((x-2, y-2, x+fitted.width+1, y+fitted.height+1), fill="#496161")
    canvas.paste(fitted, (x, y))
    return canvas, (x, y, x+fitted.width, y+fitted.height)


def _thumb(image, size=(80, 48)):
    from PIL import Image
    return image.resize(size, Image.Resampling.BILINEAR).tobytes()


def _error(a, b):
    return sum(abs(x-y) for x,y in zip(a,b))/len(a)


def _encode(work, scenes):
    ffmpeg, ffprobe = E.tool("ffmpeg"), E.tool("ffprobe")
    for tool in (ffmpeg, ffprobe):
        p = Path(tool)
        if not p.is_file() or p.resolve() != p or not p.is_relative_to(ROOT):
            raise EditorialBlocked("editorial_local_encoder_missing")
    env = {"TEMP": str(work), "TMP": str(work), "TMPDIR": str(work)}
    # Windows system loader settings only; no application token or external lookup on PATH.
    import os
    env.update({k: os.environ[k] for k in ("SystemRoot", "SYSTEMROOT", "WINDIR") if k in os.environ})

    def call(binary, args, seconds):
        try:
            return subprocess.run(
                [binary, *args], cwd=work, env=env, stdin=subprocess.DEVNULL, check=True,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=seconds,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout
        except (OSError, subprocess.SubprocessError) as exc:
            raise EditorialBlocked("editorial_local_encode_or_decode_failed") from exc

    # Only numbered fresh Pillow-rendered PNGs are presented to the encoder.
    # image2 supplies one approved frame per five-second shot; fps duplicates
    # the full frames into a silent 30 fps hard-cut preview.
    film = work/"film.mp4"
    call(ffmpeg, [
        "-nostdin", "-hide_banner", "-loglevel", "error", "-n",
        "-protocol_whitelist", "file", "-framerate", f"1/{SHOT}", "-start_number", "1",
        "-i", "shot-%02d.png", "-vf", f"fps={FPS}", "-frames:v", str(len(scenes)*SHOT*FPS),
        "-map", "0:v:0", "-map_metadata", "-1", "-map_chapters", "-1", "-an", "-sn", "-dn",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-threads", "2",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-t", str(len(scenes)*SHOT),
        "-f", "mp4", "-fs", str(LIMIT), film.name
    ], 105)
    if not (film.is_file() and 1024 <= film.stat().st_size < LIMIT):
        raise EditorialBlocked("editorial_final_size_missing_or_excessive")
    raw = call(ffprobe, [
        "-v", "error", "-protocol_whitelist", "file", "-show_entries",
        "stream=codec_type,codec_name,width,height,avg_frame_rate:format=duration",
        "-of", "json", film.name,
    ], 12)
    expected = [{"codec_type": "video", "codec_name": "h264", "width": CANVAS[0],
                 "height": CANVAS[1], "avg_frame_rate": "30/1"}]
    try:
        out = json.loads(raw)
        duration = float(out["format"]["duration"])
        if out["streams"] != expected or not abs(duration-len(scenes)*SHOT) <= 1/FPS:
            raise EditorialBlocked("editorial_final_tracks_or_duration_invalid")
    except (KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, EditorialBlocked):
            raise
        raise EditorialBlocked("editorial_final_tracks_or_duration_invalid") from exc
    from PIL import Image
    checks = []
    for i, (original, roi, row) in enumerate(scenes):
        second = i*SHOT+SHOT/2
        screen = call(ffmpeg, [
            "-nostdin", "-hide_banner", "-loglevel", "error", "-ss", str(second),
            "-protocol_whitelist", "file", "-i", film.name, "-map", "0:v:0",
            "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-threads", "1", "pipe:1",
        ], 14)
        with Image.open(io.BytesIO(screen), formats=("PNG",)) as decoded:
            actual = decoded.convert("RGB")
        if actual.size != CANVAS:
            raise EditorialBlocked("editorial_final_decoded_dimensions_invalid")
        truth = _thumb(original.crop(roi))
        observed = _thumb(actual.crop(roi))
        label_roi = (55, 20, 1020, 94)
        lab = _thumb(original.crop(label_roi), (192, 24))
        got = _thumb(actual.crop(label_roi), (192, 24))
        # Whole source image plus independent quadrants, and a separately
        # checked label strip: an average can otherwise hide a cropped detail.
        x0,y0,x1,y1 = roi
        xm,ym = (x0+x1)//2,(y0+y1)//2
        quadrants = ((x0,y0,xm,ym),(xm,y0,x1,ym),(x0,ym,xm,y1),(xm,ym,x1,y1))
        worst = max(_error(_thumb(original.crop(q)), _thumb(actual.crop(q))) for q in quadrants)
        if _error(truth, observed) > 5.0 or worst > 6.5 or _error(lab, got) > 3.2:
            raise EditorialBlocked("editorial_decoded_source_or_disclosure_mismatch")
        checks.append({"sourceSha256": row.get("originalSha256") or row["sha256"],
                       **({"normalizedRasterSha256": row["sha256"]} if row.get("originalSha256") else {}),
                       "atSeconds": second, "screenROI": roi,
                       "expectedSourcePatchSha256": _sha(truth), "decodedSourcePatchSha256": _sha(observed),
                       "decodedLabelPatchSha256": _sha(got), "patchMeanError": round(_error(truth, observed), 3),
                       "worstQuadrantMeanError": round(worst, 3)})
    return film, duration, checks


def _manifest(did, out):
    p = E.secure(out, "review.json")
    f = E.secure(out, "film.mp4")
    m = E.read(p, maxsize=32768)
    if not (isinstance(m, dict) and m.get("schema")==SCHEMA and m.get("did")==did
            and m.get("status")=="documentary_candidate" and m.get("audio")=="none"
            and all(m.get(key) is False for key in
                    ("filmPass", "nativeProof", "releaseApproved", "commerciallyApproved"))
            and _valid(REPO, m.get("repo")) and _valid(HEX40, m.get("revision"))
            and source_scope(m) and _valid(HEX64, m.get("filmSha256"))
            and _valid(HEX64, m.get("recipeSha256"))
            and f.is_file() and 1024 <= f.stat().st_size < LIMIT and f.stat().st_size==m.get("bytes")
            and E.sha(f)==m["filmSha256"]):
        raise EditorialBlocked("editorial_delivery_receipt_mismatch")
    return m


def media_path(did, name):
    """Return only fixed, locally verified playback/receipt files."""
    if name not in ("film.mp4", "review.json"):
        raise EditorialBlocked("editorial_media_not_found")
    try:
        folder = _package(did)
        _manifest(did, folder)
        return E.secure(folder, name)
    except EditorialBlocked:
        raise
    except (ValueError, OSError, TypeError) as exc:
        raise EditorialBlocked("editorial_media_not_found") from exc


def render(discovery, *, did):
    """Generate a bounded documentary fall-back, never an application success."""
    out = _package(did)
    receipt, assets = _draft(discovery)
    # Discovery order is meaningful and caller-controlled by documented rank.
    colors = []
    chosen = []
    for row, data in assets:
        canvas, roi = _frame(receipt["repo"], 1, 1, row, data)
        visual = _thumb(canvas.crop(roi))
        if not any(_error(visual, old)<1.1 for old in colors):
            chosen.append((row, data))
            colors.append(visual)
        if len(chosen)>=3:
            break
    if len(chosen)<2:
        raise EditorialBlocked("editorial_needs_two_distinct_licensed_views")
    key = {"recipe": RECIPE, "did": did, "repo": receipt["repo"], "revision": receipt["revision"],
           **source_scope(receipt), "assets": [row for row,_ in chosen]}
    recipe = _sha(json.dumps(key, sort_keys=True, ensure_ascii=True).encode("utf-8"))
    if out.exists():
        existing = _manifest(did, out)
        if existing["recipeSha256"] != recipe:
            raise EditorialBlocked("editorial_existing_task_identity_mismatch")
        return existing
    try:
        enough_for(out, 72*1024*1024)
    except (ValueError, OSError) as exc:
        raise EditorialBlocked("editorial_insufficient_copy_disk_space") from exc
    out.parent.mkdir(exist_ok=True)
    E.secure(DATA, "editorial-fallback")
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".editorial-") as tmp:
        tmp = E.secure(out.parent, Path(tmp).name)
        scenes = []
        for i,(row,data) in enumerate(chosen, 1):
            frame, roi = _frame(receipt["repo"], i, len(chosen), row, data)
            frame.save(E.secure(tmp, f"shot-{i:02d}.png"), format="PNG", compress_level=1)
            scenes.append((frame, roi, row))
        film, duration, checks = _encode(tmp, scenes)
        m = {**key, "schema": SCHEMA, "status": "documentary_candidate",
             "mode": "licensed-tracked-screenshots", "disclosure": LABEL,
             "audio": "none", "filmPass": False, "nativeProof": False,
             "releaseApproved": False, "commerciallyApproved": False,
             "publicationReviewRequired": True, "duration": duration,
             "filmSha256": E.sha(film), "bytes": film.stat().st_size,
             "recipeSha256": recipe, "checks": checks}
        finished = E.secure(tmp, "publish")
        finished.mkdir()
        film.rename(E.secure(finished, "film.mp4"))
        E.secure(finished, "review.json").write_text(
            json.dumps(m, ensure_ascii=True, sort_keys=True, indent=2), encoding="utf-8")
        _manifest(did, finished)
        if out.exists():
            raise EditorialBlocked("editorial_output_collision")
        finished.rename(out)
        return m
