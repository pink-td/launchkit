"""Conservative permission to leave explicitly optional display resources blocked."""
from __future__ import annotations

import hashlib
import json
import os
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess
from urllib.parse import urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]
PARSER = ROOT / "tools" / "optional_display_ast.cjs"
_RULES = {
    "highlight.js": ("hljs", re.compile(r"(?:highlight\.min\.js|languages/[a-z0-9_-]+\.min\.js|styles/(?:base16/)?[a-z0-9_-]+\.min\.css)")),
    "prism": ("Prism", re.compile(r"(?:prism\.min\.js|components/prism-[a-z0-9_-]+\.min\.js|themes/prism(?:-[a-z0-9_-]+)?\.min\.css)")),
}
_COMMENT = re.compile(r"\s*Optional syntax highlighting using (highlight\.js|Prism)(?: \(https://github\.com/(?:highlightjs|PrismJS)\))?\s*", re.I)
_CDN = re.compile(r"(?:(?:https:)?//)cdnjs\.cloudflare\.com/ajax/libs/([a-z.]+)/([0-9]+\.[0-9]+\.[0-9]+)/(.+)")
_LOCAL = re.compile(r"[A-Za-z0-9_./-]+\.js")


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.group = None
        self.rule = None
        self.links = []
        self.sources = []
        self.inline = None
        self.external_script = False
        self.rejected = False

    def handle_comment(self, data):
        self.group = None
        m = _COMMENT.fullmatch(data)
        if m:
            if self.rule is not None or self.inline is not None:
                self.rejected = True
            self.rule = self.group = m[1].lower()

    def handle_data(self, data):
        if self.inline is not None:
            self.inline.append(data)
        elif data.strip():
            self.group = None

    def handle_endtag(self, tag):
        if tag == "script":
            if self.inline is not None:
                self.sources.append(("code", "".join(self.inline)))
                self.inline = None
            self.external_script = False
        else:
            self.group = None

    def handle_startendtag(self, tag, attrs):
        if tag in {"script", "link"}:
            self.rejected = True
        else:
            self.handle_starttag(tag, attrs)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if len(a) != len(attrs) or tag in {"base", "iframe", "object", "embed"}:
            self.rejected = True
        for name, value in attrs:
            if name.startswith("on") and value:
                self.sources.append(("code", value))
        ref = a.get("src") if tag == "script" else a.get("href") if tag == "link" else None
        candidate = _CDN.fullmatch(ref or "")
        if self.group and candidate and candidate[1] == self.group:
            name, version, asset = candidate.groups()
            expected = (tag == "script" and set(a) == {"src"} and asset.endswith(".js")) or (
                tag == "link" and a.get("rel") == "stylesheet" and set(a) == {"rel", "href"} and asset.endswith(".css"))
            if not expected or not _RULES[name][1].fullmatch(asset):
                self.rejected = True
            self.links.append((ref, version, asset))
            self.external_script = tag == "script"
            return
        self.group = None
        if tag=="link" and a.get("rel")=="stylesheet" and urlsplit(ref or "").netloc:
            self.rejected = True
        if tag != "script":
            return
        if ref is not None:
            if set(a) != {"src"} or not _LOCAL.fullmatch(ref) or ".." in ref.split("/") or ref.startswith("//"):
                self.rejected = True
            self.sources.append(("file", ref))
            self.external_script = True
        elif not a:
            self.inline = []
        else:
            self.rejected = True


def qualify(html: bytes, entry: str, archive_files: dict[str, bytes], *, node: str) -> dict | None:
    """Return the exact optional URLs; caller must keep original bytes and deny all external requests."""
    if not isinstance(html, bytes) or len(html) > 180_000 or not node or not Path(node).is_absolute():
        return None
    try:
        parsed = _Page()
        parsed.feed(html.decode("utf-8", errors="strict"))
        parsed.close()
        if parsed.rejected or parsed.inline is not None or parsed.external_script or not parsed.rule or not parsed.links:
            return None
        urls, versions, paths = zip(*parsed.links)
        main = "highlight.min.js" if parsed.rule == "highlight.js" else "prism.min.js"
        if len(set(versions)) != 1 or len(set(paths)) != len(paths) or paths.count(main) != 1 or not 1 <= len(urls) <= 8:
            return None
        sources, bound = [], {}
        for kind, text in parsed.sources:
            if kind == "file":
                resolved = urlsplit(urljoin("https://preview.invalid/" + entry, text))
                if resolved.netloc != "preview.invalid":
                    return None
                key = resolved.path.lstrip("/")
                raw = archive_files[key]
                if len(raw) > 160_000:
                    return None
                text = raw.decode("utf-8", errors="strict")
                bound[key] = hashlib.sha256(raw).hexdigest()
            sources.append(text)
        if not sources or sum(map(len, sources)) > 480_000:
            return None
        run = subprocess.run(
            [node, str(PARSER)], input=json.dumps({"global": _RULES[parsed.rule][0], "sources": sources}).encode("utf-8"),
            capture_output=True, check=True, timeout=6, env={k: os.environ[k] for k in ('SystemRoot', 'WINDIR') if k in os.environ}, cwd=ROOT,
        )
        checks = json.loads(run.stdout)
        return {"kind": "optional-display-denied-v1", "library": parsed.rule, "version": versions[0],
                "blockedUrls": ["https:" + u if u.startswith("//") else u for u in urls],
                "originalHtmlSha256": hashlib.sha256(html).hexdigest(), "originalScriptSha256": bound,
                "guardedCalls": checks["calls"]}
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        return None
