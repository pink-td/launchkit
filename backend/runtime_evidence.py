"""Inventory immutable GitHub snapshots; this module cannot start any runner."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import stat
from typing import Literal, TypedDict
from zipfile import BadZipFile, ZipFile

MAX_ARCHIVE = 12 * 1024 * 1024
MAX_ENTRIES = 20_000
MAX_FACTS = 48
MAX_TEXT = 64 * 1024
_SHA40 = re.compile(r"[0-9a-f]{40}", re.ASCII)
_SHA256 = re.compile(r"[0-9a-f]{64}", re.ASCII)
_COMPONENT = re.compile(r"[A-Za-z0-9._-]{1,100}", re.ASCII)
_LOCKS = frozenset({
    "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lock", "bun.lockb",
    "poetry.lock", "uv.lock", "Pipfile.lock", "pdm.lock", "Gemfile.lock",
    "Cargo.lock", "go.sum", "composer.lock", "packages.lock.json", "gradle.lockfile",
})
_MANIFESTS = frozenset({
    "package.json", "pyproject.toml", "requirements.txt", "go.mod", "Cargo.toml",
    "Gemfile", "composer.json", "pom.xml", "build.gradle", "build.gradle.kts",
})
_CONTAINERS = frozenset({
    "Dockerfile", "Containerfile", "docker-compose.yml", "docker-compose.yaml",
    "compose.yaml", "compose.yml", ".devcontainer/devcontainer.json",
})
_TRY_NEXT = frozenset({"repository_declaration", "pinned_runnable_artifact_hint", "generic_discovery"})
_HIDDEN_OR_NONPRODUCT = frozenset({
    "test", "tests", "fixture", "fixtures", "example", "examples", "docs", "samples",
    "vendor", "node_modules", "coverage", "__macosx", ".git", "demo", "demos",
})
_IMAGE = re.compile(
    r"(?m)^[ ]{2,16}image:[ ]+(['\"]?)[a-z0-9][a-z0-9_./:-]{1,200}"
    r"@sha256:([0-9a-f]{64})\1[ ]*(?:#[^\r\n]*)?$",
    re.ASCII,
)
PathKind = Literal["container_declaration", "pinned_runtime_image_hint", "ci_declaration",
                   "dependency_lock", "manifest", "browser_entry", "committed_browser_output"]


@dataclass(frozen=True)
class Fact:
    kind: PathKind
    path: str
    artifactDigest: str | None = None


class Receipt(TypedDict):
    schema: str
    revision: str | None
    archiveSha256: str | None
    stage: str
    reason: str
    facts: list[dict]
    candidate: str | None
    requiresVerifiedIsolation: bool
    executionAuthorized: bool
    previewReady: bool
    stages: dict[str, str]


def _receipt(revision=None, digest=None, *, facts=(), candidate=None, reason, bad=False) -> Receipt:
    stage = "metadata" if bad or candidate is None else (
        "static_preflight" if candidate == "existing_static_preflight" else "capability"
    )
    return Receipt(
        schema="launchkit.runtime-evidence.v1", revision=revision, archiveSha256=digest,
        stage=stage, reason=reason, facts=[asdict(fact) for fact in facts], candidate=candidate,
        requiresVerifiedIsolation=candidate in _TRY_NEXT, executionAuthorized=False, previewReady=False,
        stages={
            "metadata": "unavailable" if bad else "observed",
            "capability": "unavailable" if candidate in _TRY_NEXT else "not_assessed",
            "dependency": "not_attempted", "build": "not_attempted",
            "startup": "not_attempted", "health": "not_attempted",
        },
    )


def _archive_path(filename: str, root: str) -> tuple[str, ...]:
    if not filename.startswith(root + "/"):
        return ()
    parts = tuple(filename[len(root) + 1 :].split("/"))
    if len(parts) > 5 or any(
        not _COMPONENT.fullmatch(part) or part in {".", ".."} or part.endswith(".")
        for part in parts
    ):
        return ()
    return parts


def _facts(z: ZipFile, root: str) -> list[Fact]:
    seen, result = set(), []
    infos = z.infolist()
    if len(infos) > MAX_ENTRIES:
        raise ValueError
    for info in infos:
        parts = _archive_path(info.filename, root)
        if not parts or info.is_dir():
            continue
        key = "/".join(parts).casefold()
        if key in seen:
            raise ValueError
        seen.add(key)
    for info in infos:
        parts = _archive_path(info.filename, root)
        if not parts or info.is_dir() or info.flag_bits & 1 or info.file_size == 0:
            continue
        if stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
            continue
        path = "/".join(parts)
        name = parts[-1]
        if len(result) == MAX_FACTS:
            break
        if len(parts) == 3 and parts[:2] == (".github", "workflows") and name.endswith((".yml", ".yaml")):
            result.append(Fact("ci_declaration", path))
            continue
        if any(p.casefold() in _HIDDEN_OR_NONPRODUCT or (
            p.startswith(".") and p != ".devcontainer"
        ) for p in parts):
            continue
        if path in _CONTAINERS or (len(parts) == 2 and name in _CONTAINERS and parts[0] in {"app", "server", "backend", "web"}):
            result.append(Fact("container_declaration", path))
            # Literal, digest-pinned image mention in Compose, not YAML semantics,
            # no source claim, authorization, readiness, or reference exported.
            if (
                name.endswith((".yml", ".yaml")) and info.file_size <= MAX_TEXT
                and info.file_size <= 128 * max(1, info.compress_size)
            ):
                with z.open(info) as entry:
                    body = entry.read(MAX_TEXT + 1)
                if len(body) <= MAX_TEXT:
                    text = body.decode("utf-8", errors="replace").replace("\r\n", "\n")
                    match = _IMAGE.search(text)
                    # Do not let YAML scalars masquerade as mappings.
                    if match and not re.search(r"(?m)[:\-][ ]+[|>]", text) and len(result) < MAX_FACTS:
                        result.append(Fact("pinned_runtime_image_hint", path, "sha256:" + match[2]))
        elif len(parts) <= 3 and name in _LOCKS:
            result.append(Fact("dependency_lock", path))
        elif len(parts) <= 3 and name in _MANIFESTS:
            result.append(Fact("manifest", path))
        elif path in {
            "dist/index.html", "build/index.html", "public/index.html",
            "frontend/dist/index.html", "frontend/build/index.html",
        }:
            result.append(Fact("committed_browser_output", path))
        elif path in {"index.html", "frontend/index.html", "web/index.html", "app/index.html"}:
            result.append(Fact("browser_entry", path))
    return sorted(result, key=lambda f: (f.kind, f.path, f.artifactDigest or ""))


def inspect_snapshot(archive_path, *, revision, archive_sha256, repo=None) -> Receipt:
    return _inspect_snapshot(lambda: Path(archive_path).open("rb"), revision, archive_sha256, repo)


def inspect_snapshot_bytes(body: bytes, *, revision, archive_sha256, repo=None) -> Receipt:
    """Inspect already path-verified bytes without reopening a filename."""
    if type(body) is not bytes or len(body) > MAX_ARCHIVE:
        return _receipt(reason="snapshot_size_limit", bad=True)
    return _inspect_snapshot(lambda: BytesIO(body), revision, archive_sha256, repo)


def _inspect_snapshot(open_source, revision, archive_sha256, repo) -> Receipt:
    """Validate digest and codeload root on one open handle. Never extract files.

    SHA identity proves only the inspected bytes. Facts are clues, not executable
    plans. A different trusted adapter must supply an independently verified
    isolated runtime/health receipt before any preview can be declared ready.
    """
    if not isinstance(revision, str) or not _SHA40.fullmatch(revision):
        return _receipt(reason="missing_immutable_revision", bad=True)
    if not isinstance(archive_sha256, str) or not _SHA256.fullmatch(archive_sha256):
        return _receipt(revision, reason="missing_snapshot_sha256", bad=True)
    if repo is not None and (not isinstance(repo, str) or not re.fullmatch(
        r"[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}", repo
    )):
        return _receipt(revision, reason="invalid_expected_repository", bad=True)
    try:
        with open_source() as file:
            h, total = sha256(), 0
            while chunk := file.read(256 * 1024):
                total += len(chunk)
                if total > MAX_ARCHIVE:
                    return _receipt(revision, reason="snapshot_size_limit", bad=True)
                h.update(chunk)
            if h.hexdigest() != archive_sha256:
                return _receipt(revision, reason="snapshot_sha256_mismatch", bad=True)
            file.seek(0)
            with ZipFile(file) as archive:
                items = archive.infolist()
                if not items or len(items) > MAX_ENTRIES:
                    raise ValueError
                roots = {info.filename.split("/", 1)[0] for info in items}
                if len(roots) != 1:
                    raise ValueError
                (root,) = roots
                if not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}-" + revision, root, re.ASCII):
                    raise ValueError
                if repo is not None and root.casefold() != (repo.split("/")[1] + "-" + revision).casefold():
                    raise ValueError
                facts = _facts(archive, root)
    except (ValueError, TypeError, OSError, RuntimeError, BadZipFile, NotImplementedError):
        return _receipt(revision, reason="snapshot_metadata_unavailable", bad=True)
    kinds = {fact.kind for fact in facts}
    if "committed_browser_output" in kinds:
        # Static output is a different lane, still subject to the existing
        # no-network browser verifier, not a verified runtime.
        candidate, reason = "existing_static_preflight", "committed_output_unverified"
    elif "pinned_runtime_image_hint" in kinds:
        candidate, reason = "pinned_runnable_artifact_hint", "verified_isolated_runner_unavailable"
    elif kinds & {"container_declaration", "ci_declaration"}:
        candidate, reason = "repository_declaration", "verified_isolated_runner_unavailable"
    elif kinds & {"manifest", "dependency_lock"}:
        candidate, reason = "generic_discovery", "verified_isolated_runner_unavailable"
    elif "browser_entry" in kinds:
        candidate, reason = "existing_static_preflight", "browser_entry_unverified"
    else:
        candidate, reason = None, "no_supported_runtime_metadata"
    return _receipt(revision, archive_sha256, facts=facts, candidate=candidate, reason=reason)
