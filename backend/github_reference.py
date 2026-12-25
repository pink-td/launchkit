"""Parse public GitHub source selections and resolve exact branch refs to commits."""
from __future__ import annotations

from dataclasses import dataclass
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit


SHA = re.compile(r"[0-9a-fA-F]{40}")
OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
REPO = re.compile(r"[A-Za-z0-9._-]{1,100}")
BRANCH = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,119}")
ROOT = "https://api.github.com/repos/"


class Refused(ValueError):
    pass


@dataclass(frozen=True)
class Selection:
    repo: str
    revision: str | None = None
    branch: str | None = None
    kind: str = "default"
    reference_transport: str | None = None


def valid_repo_name(value):
    # GitHub allows ASCII letters/digits and -_. anywhere in a repository
    # name. Keep the URL canonical: no dot segments or ambiguous dot suffix.
    return (isinstance(value,str) and bool(REPO.fullmatch(value)) and
            not value.endswith(".") and not value.casefold().endswith(".git") and ".." not in value)


def valid_repo_slug(value):
    if not isinstance(value,str):
        return False
    owner,slash,name=value.partition("/")
    return slash=="/" and bool(OWNER.fullmatch(owner)) and valid_repo_name(name)


def valid_branch(value):
    if not isinstance(value, str) or not BRANCH.fullmatch(value) or ".." in value:
        return False
    parts = value.split("/")
    return (len(parts) <= 5 and not value.startswith("refs/") and value != "HEAD" and
            all(p and not p.startswith(".") and not p.endswith((".", ".lock")) for p in parts))


def parse(raw, branch=""):
    if not isinstance(raw, str) or not 3 <= len(raw.strip()) <= 230:
        raise Refused("expected_public_github_repository")
    s = raw.strip()
    if any(c in s for c in ("%","\\","?","#","@")) or any(ord(c) <= 32 or ord(c) >= 127 for c in s):
        raise Refused("expected_canonical_public_github_url")
    if s.startswith("https://"):
        u = urlsplit(s)
        if u.netloc != "github.com":
            raise Refused("only_github_com_is_accepted")
        s = u.path[1:]
    if s.endswith("/"):
        s = s[:-1]
    path = s.split("/")
    if len(path)==2 and path[1].casefold().endswith(".git"):
        # GitHub's Code > HTTPS button copies a root clone URL with this
        # suffix. The public source identity remains owner/repository.
        path[1]=path[1][:-4]
    if len(path) < 2 or not valid_repo_slug("/".join(path[:2])):
        raise Refused("invalid_repository_name")
    repo = "/".join(path[:2])
    if not isinstance(branch, str) or len(branch) > 120 or any(ord(c) < 32 for c in branch):
        raise Refused("invalid_public_branch_name")
    branch = branch.strip(" ")
    if branch and not valid_branch(branch):
        raise Refused("invalid_public_branch_name")
    if len(path) == 2:
        return Selection(repo, branch=branch, kind="branch") if branch else Selection(repo)
    if branch:
        raise Refused("branch_field_requires_repository_root")
    if path[2] == "commit":
        if len(path) != 4 or not SHA.fullmatch(path[3]):
            raise Refused("revision_must_be_full_40_hex")
        return Selection(repo, revision=path[3].lower(), kind="commit")
    if path[2] != "tree" or len(path) < 4:
        raise Refused("expected_repo_or_full_commit_link")
    if SHA.fullmatch(path[3]):
        if len(path) != 4:
            raise Refused("tree_branch_ambiguous_or_subpath")
        return Selection(repo, revision=path[3].lower(), kind="commit")
    name = "/".join(path[3:])
    if not valid_branch(name):
        raise Refused("invalid_public_branch_name")
    return Selection(repo, branch=name, kind="tree-branch")


def _json(url, open_url):
    with open_url(url) as f:
        packet = f.read(180001)
    if len(packet) > 180000:
        raise Refused("commit_metadata_over_budget")
    try:
        data = json.loads(packet)
    except (ValueError, UnicodeError):
        raise Refused("invalid_github_reference_response") from None
    if not isinstance(data, dict):
        raise Refused("invalid_github_reference_response")
    return data


def _exact_ref(api, namespace, name, open_url):
    # The syntax gate makes each segment URL-safe without rewriting slash names.
    try:
        value = _json(f"{api}/git/ref/{namespace}/{name}", open_url)
    except HTTPError as exc:
        if exc.code == 404:
            exc.close()
            return None
        raise
    ref, obj = value.get("ref"), value.get("object")
    kinds = ("commit",) if namespace == "heads" else ("commit", "tag", "tree", "blob")
    sha = obj.get("sha") if isinstance(obj, dict) else None
    if (ref != f"refs/{namespace}/{name}" or not isinstance(sha, str) or not SHA.fullmatch(sha)
            or obj.get("type") not in kinds):
        raise Refused("invalid_github_reference_response")
    return sha.lower()


def resolve(selection, open_url):
    """Return a pinned Selection, never guessing a tag or a tree subpath."""
    if not isinstance(selection, Selection) or parse(selection.repo) != Selection(selection.repo):
        raise Refused("invalid_repository_name")
    if selection.kind == "commit" and isinstance(selection.revision, str) and SHA.fullmatch(selection.revision) and selection.branch is None:
        return Selection(selection.repo, selection.revision.lower(), kind="commit")
    if selection.revision is not None or selection.kind not in ("default", "branch", "tree-branch"):
        raise Refused("invalid_public_branch_name")
    api = ROOT + selection.repo
    name = selection.branch
    if selection.kind == "default" and selection.branch is None:
        repo = _json(api, open_url)
        fullname, name = repo.get("full_name"), repo.get("default_branch")
        if (repo.get("private") is not False or not isinstance(fullname, str) or
                fullname.casefold() != selection.repo.casefold()):
            raise Refused("invalid_github_reference_response")
        if not valid_branch(name):
            raise Refused("github_default_branch_not_supported")
    elif selection.kind == "default":
        raise Refused("invalid_public_branch_name")
    if not valid_branch(name):
        raise Refused("invalid_public_branch_name")
    sha = _exact_ref(api, "heads", name, open_url)
    if sha is None:
        raise Refused("public_tree_branch_not_found" if selection.kind == "tree-branch" else "public_branch_not_found")
    if selection.kind == "tree-branch":
        # A tree URL can be a branch, tag, or directory under a shorter ref.
        # Accept only a unique exact heads interpretation; with ambiguity the
        # caller can still select the branch using the separate input.
        parts = name.split("/")
        for n in range(1, len(parts) + 1):
            prefix = "/".join(parts[:n])
            if (_exact_ref(api, "tags", prefix, open_url) is not None or
                    n < len(parts) and _exact_ref(api, "heads", prefix, open_url) is not None):
                raise Refused("tree_branch_ambiguous_or_subpath")
    return Selection(selection.repo, sha, name, selection.kind)
