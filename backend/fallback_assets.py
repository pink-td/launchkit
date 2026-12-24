"""Discover explicitly licensed, versioned documentary image candidates.

This does not run a project, fetch media, or certify commercial clearance.
The returned bytes are for local processing only, not serving as raw downloads.
"""
from __future__ import annotations

from dataclasses import dataclass
from fnmatch import fnmatchcase
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import stat
import tomllib
import warnings
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED

from PIL import Image


_MAX_ARCHIVE = 256 * 1024 * 1024
_MAX_IMAGE = 6 * 1024 * 1024
_MAX_TOTAL = 16 * 1024 * 1024
_MAX_PIXELS = 5_000_000
_MAX_METADATA = 48 * 1024
_MAX_DECLARATIONS = 48
_MAX_ASSETS = 5
_MANIFEST = "LAUNCHKIT-ASSETS.json"
_REUSE = "REUSE.toml"
_REUSE_SCREEN_SCOPE = frozenset({"docs/screenshots/**", "docs/screenshot/**"})
_PERMITTED = frozenset({"CC0-1.0", "CC-BY-4.0"})
_COMPONENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,79}\Z")
_RESERVED = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", re.I)
_SCREEN = re.compile(r"(?:^|[._ /-])(?:screenshots?|screen[-_ ]?shots?|previews?|demo|ui)(?:[._ /-]|$)", re.I)
_RISK = re.compile(r"(?:^|[._ /-])(?:avatar|profile|contributors?|people|customers?|private|credentials?|secrets?|invoices?|receipts?|personal|logos?|brands?|stock|photos?)(?:[._ /-]|$)", re.I)
_EXTENSIONS = {".png": ("PNG", "image/png"), ".jpg": ("JPEG", "image/jpeg"), ".jpeg": ("JPEG", "image/jpeg"), ".webp": ("WEBP", "image/webp")}
_HOLDER = re.compile(r"[\w][\w .,&'()©+-]{0,119}\Z")
_SAFE_IMAGE_INFO = frozenset({"dpi", "gamma", "srgb", "transparency", "jfif", "jfif_version", "jfif_unit", "jfif_density", "aspect", "loop", "background"})


@dataclass(frozen=True, slots=True)
class Asset:
    path: str
    media_type: str
    width: int
    height: int
    sha256: str
    license: str
    credit: str
    data: bytes
    license_source: str
    original_sha256: str | None = None
    projection: str | None = None

    def evidence(self):
        row = {"path": self.path, "mediaType": self.media_type, "width": self.width,
                "height": self.height, "sha256": self.sha256, "license": self.license,
                "credit": self.credit, "licenseSource": self.license_source,
                "licenseURL": "https://creativecommons.org/" +
                ("publicdomain/zero/1.0/" if self.license == "CC0-1.0" else "licenses/by/4.0/")}
        if self.original_sha256:
            row.update(originalSha256=self.original_sha256,rasterProjection=self.projection)
        return row


@dataclass(frozen=True, slots=True)
class Discovery:
    assets: tuple[Asset, ...]
    receipt: dict


class Rejected(ValueError):
    pass


def _safe_path(name):
    parts = name.split("/")
    return (0 < len(name) <= 240 and 0 < len(parts) <= 10 and
            all(_COMPONENT.fullmatch(p) and not _RESERVED.match(p) and
                not p.endswith((".", " ")) for p in parts))


def _read(zip_, member, limit):
    if (member.flag_bits & 1 or member.compress_type not in (ZIP_DEFLATED, ZIP_STORED)
            or not 0 < member.file_size <= limit
            or member.file_size > max(4096, member.compress_size * 300)):
        raise Rejected("member_limits")
    with zip_.open(member) as source:
        output = source.read(limit + 1)
    if len(output) != member.file_size or len(output) > limit:
        raise Rejected("member_size")
    return output


def _unique(pairs):
    output = {}
    for key, value in pairs:
        if key in output:
            raise Rejected("duplicate_declaration_key")
        output[key] = value
    return output


def _credit(value):
    return (isinstance(value, str) and value.strip() == value and
            bool(_HOLDER.fullmatch(value)) and bool(re.search(r"[^\W\d_]", value))
            and not re.search(r"\b(?:none|noassertion|unknown|anonymous)\b", value, re.I))


def _index(zip_, root):
    index = {}
    observed = set()
    if len(zip_.infolist()) > 20_000:
        raise Rejected("archive_entry_budget")
    for entry in zip_.infolist():
        name = entry.orig_filename
        if "\x00" in name or "\\" in name or "/" not in name:
            raise Rejected("archive_path")
        prefix, path = name.split("/", 1)
        if prefix.casefold() != root.casefold():
            raise Rejected("archive_root")
        parts = path.rstrip("/").split("/")
        if any(p in ("", ".", "..") for p in parts):
            if not path and entry.is_dir():
                continue
            raise Rejected("archive_path")
        identity = path.rstrip("/").casefold()
        if identity in observed:
            raise Rejected("ambiguous_archive_path")
        observed.add(identity)
        mode = stat.S_IFMT(entry.external_attr >> 16)
        if (not entry.is_dir() and _safe_path(path) and mode in (0, stat.S_IFREG)
                and not (entry.create_system == 0 and entry.external_attr & 0x400)):
            index[path] = entry
    return index


def _manifest(zip_, index):
    if _MANIFEST not in index:
        return {}
    raw = _read(zip_, index[_MANIFEST], _MAX_METADATA)
    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if (not isinstance(doc, dict) or set(doc) != {"schema", "assets"} or
            doc["schema"] != "launchkit-documentary-assets/v1" or
            not isinstance(doc["assets"], list) or len(doc["assets"]) > _MAX_DECLARATIONS):
        raise Rejected("invalid_asset_manifest")
    output = {}
    for item in doc["assets"]:
        if (not isinstance(item, dict) or set(item) != {"path", "license", "credit"} or
                not isinstance(item["path"], str) or not _safe_path(item["path"]) or
                not isinstance(item["license"], str) or not isinstance(item["credit"], str) or
                item["path"].casefold() in output):
            raise Rejected("invalid_asset_manifest")
        output[item["path"].casefold()] = (item["path"], item["license"], item["credit"])
    return output


def _sidecar(zip_, member):
    txt = _read(zip_, member, 4096).decode("utf-8")
    ids = []
    credits = []
    for line in txt.splitlines():
        if not line.strip():
            continue
        if line.startswith("SPDX-License-Identifier: "):
            ids.append(line.removeprefix("SPDX-License-Identifier: "))
        elif line.startswith("SPDX-FileCopyrightText: "):
            credits.append(line.removeprefix("SPDX-FileCopyrightText: "))
        else:
            raise Rejected("invalid_asset_sidecar")
    if len(ids) != 1 or not 1 <= len(credits) <= 4 or not all(_credit(x) for x in credits):
        raise Rejected("invalid_asset_sidecar")
    credit = "; ".join(credits)
    if len(credit) > 160:
        raise Rejected("invalid_asset_sidecar")
    return (ids[0], credit)


def _reuse(zip_, index):
    if _REUSE not in index:
        return ()
    raw = _read(zip_, index[_REUSE], _MAX_METADATA)
    doc = tomllib.loads(raw.decode("utf-8"))
    rules = doc.get("annotations", [])
    if (type(doc.get("version")) is not int or doc["version"] != 1 or
            not isinstance(rules, list) or len(rules) > _MAX_DECLARATIONS):
        raise Rejected("invalid_reuse_asset_annotations")
    annotations = []
    remaining_paths = 128
    for rule in rules:
        if not isinstance(rule, dict):
            raise Rejected("invalid_reuse_asset_annotations")
        scope = rule.get("path")
        scope = [scope] if isinstance(scope, str) else scope
        if (not isinstance(scope, list) or not 1 <= len(scope) <= 32 or
                remaining_paths < len(scope) or
                not all(isinstance(s, str) and 1 <= len(s) <= 240 for s in scope)):
            raise Rejected("invalid_reuse_asset_annotations")
        remaining_paths -= len(scope)
        license_id = rule.get("SPDX-License-Identifier")
        holders = rule.get("SPDX-FileCopyrightText")
        holders = [holders] if isinstance(holders, str) else holders
        credit = ("; ".join(holders) if isinstance(holders, list) and
                  1 <= len(holders) <= 4 and all(_credit(value) for value in holders) else None)
        rights = ((license_id, credit) if isinstance(license_id, str) and license_id in _PERMITTED
                  and credit and len(credit) <= 160 and
                  set(rule) <= {"path", "precedence", "SPDX-License-Identifier", "SPDX-FileCopyrightText"}
                  and rule.get("precedence", "closest") in ("closest", "aggregate", "override") else None)
        for pattern in scope:
            exact = _safe_path(pattern)
            annotations.append((pattern, exact, pattern in _REUSE_SCREEN_SCOPE, rights))
    return tuple(annotations)


def _reuse_claim(path, annotations):
    scoped = []
    overlapping = []
    for pattern, exact, screenshot_scope, rights in annotations:
        if exact:
            if pattern == path:
                scoped.append(rights)
        elif screenshot_scope:
            if path.startswith(pattern[:-2]):
                scoped.append(rights)
        elif (fnmatchcase(path, pattern) or "\\" in pattern or
              any(fnmatchcase(path, value) for value in {pattern.replace("**/", ""), pattern.lstrip("/")})):
            # All other glob styles can only invalidate an otherwise explicit
            # grant; they can never grant authorization to a new asset.
            overlapping.append(rights)
    return scoped, overlapping


def _image(raw, fmt):
    # Do not decode vector, video, animated or metadata-bearing uploads.
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(BytesIO(raw), formats=(fmt,)) as image:
            w, h = image.size
            if (image.format != fmt or not 320 <= w <= 3840 or not 180 <= h <= 2160 or
                    w * h > _MAX_PIXELS or not 1 / 3 <= w / h <= 4 or
                    getattr(image, "is_animated", False) or getattr(image, "n_frames", 1) != 1 or
                    set(image.info) - _SAFE_IMAGE_INFO):
                raise Rejected("unsafe_image_profile")
            image.verify()
        with Image.open(BytesIO(raw), formats=(fmt,)) as image:
            image.load()
            if set(image.info) - _SAFE_IMAGE_INFO:
                raise Rejected("unsafe_image_profile")
    # Refuse concatenated image/trailing payloads on the supported formats.
    if (fmt == "PNG" and not raw.endswith(b"\x00\x00\x00\x00IEND\xaeB\x60\x82") or
        fmt == "JPEG" and not raw.endswith(b"\xff\xd9") or
        fmt == "WEBP" and int.from_bytes(raw[4:8], "little") + 8 != len(raw)):
        raise Rejected("unsafe_image_trailer")
    return w, h


def discover(zip_path, *, repo, revision, archive_sha256) -> Discovery:
    """Use a pinned GitHub ZIP, matching its actual bytes to the supplied digest.

    License declarations are upstream evidence, not assurances about what is
    visible in the pixels. Never treat this as native application action proof.
    """
    accepted = []
    counts = {}
    receipt = {"schema": "launchkit-documentary-assets/v1", "repo": str(repo),
               "revision": str(revision), "archiveSha256": str(archive_sha256),
               "source": "tracked_project_raster", "nativeProof": False,
               "publicationReviewRequired": True, "assets": []}

    def done(reason, missing_permission=None):
        return Discovery(tuple(accepted), {**receipt, "status": "materials_found" if accepted else "no_material",
                          "reason": reason, "rejections": counts,
                          "potentialRasterWithoutScopedDeclaration": missing_permission,
                          "assets": [a.evidence() for a in accepted]})

    if (not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repo)
            or not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision)
            or not isinstance(archive_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", archive_sha256)):
        return done("invalid_snapshot_identity")
    def rejected(reason):
        counts[reason] = counts.get(reason, 0) + 1

    try:
        with Path(zip_path).open("rb") as source:
            digest = sha256()
            size = 0
            for block in iter(lambda: source.read(1024 * 1024), b""):
                size += len(block)
                if size > _MAX_ARCHIVE:
                    return done("archive_size_limit")
                digest.update(block)
            if digest.hexdigest() != archive_sha256:
                return done("archive_digest_mismatch")
            source.seek(0)
            with ZipFile(source) as zip_:
                return _discover(zip_, repo, revision, accepted, done, rejected)
    except Rejected as e:
        return done(str(e))
    except (OSError, BadZipFile, UnicodeError, ValueError, RuntimeError, EOFError):
        return done("unreadable_archive_or_declaration")


def _published_table(zip_, index, root):
    from backend import screenshot_table
    names=("README.md","CONTENT-LICENSE.md")
    if not all(n in index for n in names) or root+"/.reuse/dep5" in zip_.namelist():
        return ()
    try:
        docs=[_read(zip_,index[n],_MAX_METADATA).decode("utf-8") for n in names]
        qualified=[]
        for name in sorted(set(index)&screenshot_table._ALLOWED_TABLES):
            directory=name.rpartition("/")[0]
            parents={directory,*[p.as_posix() for p in Path(directory).parents if p.as_posix()!="."]}
            if any(p.rpartition("/")[0] in parents and
                   re.match(r"(?:copyright|notice|licen[sc]e|reuse\.toml)(?:\.|$)",p.rpartition("/")[2],re.I)
                   for p in index):
                # Do not infer precedence over conflicting folder-specific licensing.
                continue
            found=screenshot_table.claims(_read(zip_,index[name],_MAX_METADATA).decode("utf-8"),*docs,name)
            if found:
                qualified.append(tuple(found))
        return qualified[0] if len(qualified)==1 else ()
    except (OSError,RuntimeError,ValueError,UnicodeError,BadZipFile):
        return ()


def _discover(zip_, repo, revision, accepted, done, rejected):
    root = repo.split("/")[1] + "-" + revision
    index = _index(zip_, root)
    manifest = _manifest(zip_, index)
    annotations = _reuse(zip_, index)
    table = {item.path:item for item in _published_table(zip_,index,root)}
    potential = {path for path in index if Path(path).suffix.lower() in _EXTENSIONS and
                 _SCREEN.search(path) and not _RISK.search(path)} | set(table)
    scopes = {path: _reuse_claim(path, annotations) for path in potential}
    missing = sum(not (path.casefold() in manifest or path + ".license" in index or scopes[path][0] or path in table)
                  for path in potential)
    candidates = list(table) if table else sorted(set(value[0] for value in manifest.values()) |
                        {name[:-8] for name in index if name.endswith(".license")} |
                        {path for path, (scoped, _) in scopes.items() if scoped},
                        key=lambda p: (not bool(re.search(r"(?:^|/)screenshots?/", p, re.I)), p.casefold()))
    if len(candidates) > _MAX_DECLARATIONS:
        return done("declaration_budget", missing)
    content_seen = set()
    total = 0
    for path in candidates:
        media = _EXTENSIONS.get(Path(path).suffix.lower())
        table_item = table.get(path)
        if (not media or path not in index or (not table_item and not _SCREEN.search(path)) or _RISK.search(path)):
            rejected("not_documentary_image")
            continue
        if len(accepted) >= _MAX_ASSETS:
            rejected("asset_budget")
            break
        declaration = manifest.get(path.casefold())
        license_member = index.get(path + ".license")
        try:
            if declaration and declaration[0] != path:
                raise Rejected("ambiguous_asset_scope")
            rights = (declaration[1], declaration[2]) if declaration else None
            sources = [_MANIFEST] if declaration else []
            if table_item:
                scope_rights=(table_item.license,table_item.credit)
                if rights and rights!=scope_rights:
                    raise Rejected("conflicting_asset_rights")
                rights=scope_rights
                sources.append(table_item.source)
            if license_member:
                sidecar = _sidecar(zip_, license_member)
                if rights and rights != sidecar:
                    raise Rejected("conflicting_asset_rights")
                rights = sidecar
                sources.insert(0, path + ".license")
            scoped, overlapping = scopes[path]
            if scoped:
                if not all(scoped):
                    raise Rejected("unsupported_asset_rights")
                if (rights and rights != scoped[0]) or any(claim != scoped[0] for claim in scoped):
                    raise Rejected("conflicting_asset_rights")
                rights = scoped[0]
                sources.append(_REUSE)
            if overlapping and any(claim != rights for claim in overlapping):
                raise Rejected("conflicting_asset_rights")
            if (not rights or rights[0] not in _PERMITTED or
                (declaration and not _credit(declaration[2]))):
                raise Rejected("unsupported_asset_rights")
            if total + index[path].file_size > _MAX_TOTAL:
                raise Rejected("asset_byte_budget")
            raw = _read(zip_, index[path], _MAX_IMAGE)
            source_digest = sha256(raw).hexdigest()
            treatment = None
            data = raw
            if table_item:
                if source_digest!=table_item.sha256:
                    raise Rejected("screenshot_table_original_digest_mismatch")
                if media[0]=="JPEG":
                    from backend import jpeg_documentary_projection as J
                    try:
                        data, removed = J.project(raw)
                    except J.ProjectionBlocked as exc:
                        raise Rejected(str(exc)) from None
                    if removed:
                        treatment = "jpeg-single-upright-exif-removed-before-decode"
            size = _image(data, media[0])
            digest = sha256(data).hexdigest()
            if digest in content_seen:
                raise Rejected("duplicate_image")
            content_seen.add(digest)
            total += len(raw)
            accepted.append(Asset(path, media[1], *size, digest, *rights, data,
                                  table_item.source if table_item else sources[0],
                                  source_digest if treatment else None,treatment))
        except Rejected as e:
            rejected(str(e))
        except (OSError, BadZipFile, UnicodeError, ValueError, RuntimeError, EOFError,
                SyntaxError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            rejected("unreadable_image_or_license")
    if table and {a.path for a in accepted}!=set(table):
        accepted.clear()
        rejected("screenshot_table_pair_not_verified")
    return done("licensed_images_found" if accepted else "no_explicitly_licensed_documentary_image", missing)
