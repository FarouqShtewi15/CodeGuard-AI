"""Import a review straight from Git: a local repository (two commits/branches, or a commit vs. uncommitted work),
or a remote repository / GitHub pull request given by URL.

Safety: every user-supplied reference is checked against a strict pattern and then resolved to a full commit
id with ``rev-parse --verify --end-of-options`` before it is used anywhere else, so a value can never be read
by Git as an option. URLs are checked against an allow-list of forms (https, ssh, ``user@host:path``); local
``file://`` and ``ext::`` transports are refused. Git is always called with an argument list (no shell), never
prompts for credentials, and remote clones are bare (no checkout, so no hooks or filters run).
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from ..config import Settings

WORKING = "WORKING"  # pseudo-reference: the files on disk, including uncommitted and untracked (not ignored) ones
GIT_TIMEOUT = 30
NETWORK_TIMEOUT = 300
REFRESH_AFTER = 60  # seconds before a cached remote is fetched again
_REF_RE = re.compile(r"^[A-Za-z0-9._/@{}~^:+-]{1,200}$")
_IGNORED_DIRS = {
    ".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache", ".pytest_cache", ".idea", ".vscode",
    "dist", "build", ".tox", ".eggs", "site-packages",
}
_MAX_CONTEXT_CANDIDATES = 3000

# Remote sources. ``user@host:path`` is Git's scp-like SSH form; a Windows path (``C:\...``) never matches it.
_HTTP_URL = re.compile(r"^https?://[A-Za-z0-9.-]+(:\d{1,5})?(/[A-Za-z0-9._~%+@-]+)+/?$")
_SSH_URL = re.compile(r"^ssh://([A-Za-z0-9._-]+@)?[A-Za-z0-9.-]+(:\d{1,5})?(/[A-Za-z0-9._~%+-]+)+/?$")
_SCP_URL = re.compile(r"^[A-Za-z0-9._-]+@[A-Za-z0-9.-]+:[A-Za-z0-9._~/+-]+$")
_GITHUB = re.compile(
    r"^https://github\.com/(?P<owner>[A-Za-z0-9._-]+)/(?P<repo>[A-Za-z0-9._-]+?)(?:\.git)?"
    r"(?:/(?:pull/(?P<pr>\d{1,9})(?:/.*)?|tree/(?P<branch>[A-Za-z0-9._/-]+)))?/?$"
)
ALLOW_FILE_URLS = False  # tests only: lets a local bare repository stand in for a server


class GitError(Exception):
    """A problem the user can fix. ``code`` + ``params`` let the UI show it in its own language."""

    def __init__(self, message: str, status: int = 400, code: str = "git_failed", **params: object):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.params = params


# --------------------------------------------------------------------------- plumbing


def _git_exe() -> str:
    exe = shutil.which("git")
    if not exe:
        raise GitError("Git is not installed (or not on PATH) on the machine running CodeGuard.", 400, "no_git")
    return exe


def _git(root: str, *args: str, stdin: bytes | None = None, timeout: float = GIT_TIMEOUT) -> bytes:
    env = {
        **os.environ,
        "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_ASKPASS": "", "SSH_ASKPASS": "",
        "GIT_OPTIONAL_LOCKS": "0", "LC_ALL": "C",
        # Partial clones: never download a missing object behind our back (one round trip per file);
        # ``_prefetch`` asks for everything a review needs in one go instead.
        "GIT_NO_LAZY_FETCH": "1",
    }
    transport = [] if ALLOW_FILE_URLS else ["-c", "protocol.file.allow=never"]
    try:
        proc = subprocess.run(
            [_git_exe(), "-C", root, "-c", "core.quotepath=off", "-c", "protocol.ext.allow=never", *transport, *args],
            input=stdin, capture_output=True, timeout=timeout, env=env, check=False,
        )
    except subprocess.TimeoutExpired as e:
        raise GitError("Git took too long to answer.", 400, "timeout") from e
    if proc.returncode != 0:
        msg = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise GitError(msg[-1] if msg else f"git {args[0]} failed", 400)
    return proc.stdout


def _ignored(path: str) -> bool:
    parts = PurePosixPath(path).parts
    return any(p in _IGNORED_DIRS or p.endswith(".egg-info") for p in parts[:-1])


def repo_root(path: str) -> str:
    raw = (path or "").strip().strip('"')
    if not raw:
        raise GitError("Enter the path of a project folder.", code="path_empty")
    p = Path(raw).expanduser()
    if not p.is_dir():
        raise GitError(f"Folder not found: {raw}", 400, "folder_missing", path=raw)
    try:
        top = _git(str(p), "rev-parse", "--show-toplevel").decode().strip()
    except GitError as e:
        if e.code == "no_git":
            raise
        raise GitError("This folder is not inside a Git repository.", code="not_repo") from e
    return str(Path(top))


def resolve(root: str, ref: str) -> str:
    """Full commit id for ``ref`` (or ``WORKING``)."""
    ref = (ref or "").strip()
    if ref == WORKING:
        return WORKING
    if not _REF_RE.fullmatch(ref) or ref.startswith("-"):
        raise GitError(f"'{ref}' is not a valid branch, tag or commit.", code="bad_ref", ref=ref)
    try:
        sha = _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}").decode().strip()
    except GitError as e:
        raise GitError(f"'{ref}' was not found in this repository.", code="ref_missing", ref=ref) from e
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
        raise GitError(f"'{ref}' was not found in this repository.", code="ref_missing", ref=ref)
    return sha


# ---------------------------------------------------------------------------- remotes


@dataclass
class Remote:
    url: str  # canonical form the UI sends back (also the cache key)
    clone_url: str
    name: str
    pr: int | None = None
    branch: str | None = None


def is_remote(source: str) -> bool:
    s = (source or "").strip()
    return bool(re.match(r"^(https?|ssh|git|file)://", s, re.I) or _SCP_URL.fullmatch(s))


def parse_remote(source: str) -> Remote:
    s = (source or "").strip()
    if s.startswith("-"):
        raise GitError("This doesn't look like a repository address.", code="bad_url")
    m = _GITHUB.fullmatch(s)
    if m:
        owner, repo = m["owner"], m["repo"]
        base = f"https://github.com/{owner}/{repo}"
        pr = int(m["pr"]) if m["pr"] else None
        branch = m["branch"]
        if branch and (".." in branch or branch.startswith(("/", "-"))):
            raise GitError("This doesn't look like a repository address.", code="bad_url")
        url = f"{base}/pull/{pr}" if pr else (f"{base}/tree/{branch}" if branch else base)
        return Remote(url=url, clone_url=f"{base}.git", name=repo, pr=pr, branch=branch)
    if ALLOW_FILE_URLS and s.startswith("file://"):
        return Remote(url=s, clone_url=s, name=PurePosixPath(s).name.removesuffix(".git") or "repo")
    if _HTTP_URL.fullmatch(s) or _SSH_URL.fullmatch(s) or _SCP_URL.fullmatch(s):
        clean = s.rstrip("/")
        name = re.split(r"[/:]", clean)[-1].removesuffix(".git") or "repo"
        return Remote(url=clean, clone_url=clean, name=name)
    raise GitError("This doesn't look like a repository address.", code="bad_url")


_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock(key: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(key, threading.Lock())


def _network_error(e: GitError, remote: Remote) -> GitError:
    text = e.message.lower()
    if e.code in ("timeout", "no_git"):
        return e
    if any(s in text for s in ("not found", "could not read username", "authentication", "403", "401", "denied")):
        return GitError(f"Couldn't open {remote.url} — check the address, or that the repository is public.",
                        code="remote_denied", url=remote.url)
    if any(s in text for s in ("could not resolve", "unable to access", "connection", "timed out", "network")):
        return GitError(f"Couldn't reach {remote.url}. Check your internet connection.", code="remote_offline",
                        url=remote.url)
    return GitError(f"Git couldn't download {remote.url}: {e.message}", code="remote_failed", url=remote.url,
                    detail=e.message)


def sync_remote(remote: Remote, settings: Settings, *, force: bool = False) -> str:
    """Bare, blob-less clone of ``remote`` in the cache (created or refreshed). Returns its directory."""
    cache = Path(settings.git_cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(remote.clone_url.encode()).hexdigest()[:24]
    repo = cache / key
    stamp = repo / "codeguard-fetched"
    with _lock(key):
        try:
            if not (repo / "HEAD").is_file():
                tmp = cache / f"{key}.tmp"
                shutil.rmtree(tmp, ignore_errors=True)
                _git(str(cache), "clone", "--bare", "--filter=blob:none", "--no-tags", "--quiet", "--",
                     remote.clone_url, tmp.name, timeout=NETWORK_TIMEOUT)
                tmp.rename(repo)
                stamp.write_text(str(time.time()))
            elif force or not stamp.is_file() or time.time() - stamp.stat().st_mtime > REFRESH_AFTER:
                _git(str(repo), "fetch", "--prune", "--no-tags", "--quiet", "origin",
                     "+refs/heads/*:refs/heads/*", timeout=NETWORK_TIMEOUT)
                stamp.write_text(str(time.time()))
            if remote.pr:
                n = remote.pr
                _git(str(repo), "fetch", "--no-tags", "--quiet", "origin",
                     f"+refs/pull/{n}/head:refs/pr/{n}/head", timeout=NETWORK_TIMEOUT)
                try:  # GitHub's test merge: its first parent is the target branch the PR was checked against
                    _git(str(repo), "fetch", "--no-tags", "--quiet", "origin",
                         f"+refs/pull/{n}/merge:refs/pr/{n}/merge", timeout=NETWORK_TIMEOUT)
                except GitError:
                    _git(str(repo), "update-ref", "-d", f"refs/pr/{n}/merge")
        except GitError as e:
            if remote.pr and "refs/pull" in e.message:
                raise GitError(f"Pull request #{remote.pr} was not found.", code="pr_missing", pr=remote.pr) from e
            raise _network_error(e, remote) from e
    return str(repo)


def _is_partial(root: str) -> bool:
    try:
        return _git(root, "config", "--get", "remote.origin.promisor").strip() == b"true"
    except GitError:
        return False


def _prefetch(root: str, rev: str, paths: list[str]) -> None:
    """Download, in one request, the file contents of ``paths`` at ``rev`` that a partial clone doesn't have."""
    if rev == WORKING or not paths or not _is_partial(root):
        return
    wanted = set(paths)
    listing = _git(root, "ls-tree", "-r", "-z", "--full-tree", rev).split(b"\0")
    oids = []
    for entry in listing:
        if not entry:
            continue
        meta, _, name = entry.partition(b"\t")
        bits = meta.split()
        if len(bits) == 3 and bits[1] == b"blob" and name.decode("utf-8", "replace") in wanted:
            oids.append(bits[2].decode())
    if not oids:
        return
    check = _git(root, "cat-file", "--batch-check", stdin=("\n".join(oids) + "\n").encode()).decode()
    missing = [line.split()[0] for line in check.splitlines() if line.endswith(" missing")]
    if missing:
        _git(root, "-c", "fetch.negotiationAlgorithm=noop", "fetch", "--no-tags", "--no-write-fetch-head",
             "--recurse-submodules=no", "--filter=blob:none", "--quiet", "--stdin", "origin",
             stdin=("\n".join(missing) + "\n").encode(), timeout=NETWORK_TIMEOUT)


# ---------------------------------------------------------------------------- inspect


def _history(root: str, tips: list[str], branch_pattern: str) -> tuple[list[dict], list[dict]]:
    branches = []
    out = _git(root, "for-each-ref", "--sort=-committerdate", "--count=40",
               "--format=%(refname:short)%00%(objectname)%00%(committerdate:iso-strict)%00%(subject)", branch_pattern)
    for line in out.decode("utf-8", "replace").splitlines():
        name, sha, date, subject = (line.split("\0") + ["", "", "", ""])[:4]
        if name:
            branches.append({"name": name, "sha": sha, "date": date, "subject": subject})
    commits = []
    out = _git(root, "log", "--date-order", "-n", "80", "--format=%H%x00%h%x00%an%x00%aI%x00%s", *tips, "--")
    for line in out.decode("utf-8", "replace").splitlines():
        sha, short, author, date, subject = (line.split("\0") + ["", "", "", "", ""])[:5]
        if sha:
            commits.append({"sha": sha, "short": short, "author": author, "date": date, "subject": subject})
    return branches, commits


def inspect(path: str, settings: Settings | None = None) -> dict:
    if is_remote(path):
        return inspect_remote(path, settings)
    root = repo_root(path)
    try:
        head = _git(root, "rev-parse", "--verify", "--quiet", "HEAD^{commit}").decode().strip()
    except GitError as e:
        raise GitError("This repository has no commits yet.", code="no_commits") from e
    try:
        branch = _git(root, "symbolic-ref", "--short", "-q", "HEAD").decode().strip() or None
    except GitError:
        branch = None  # detached HEAD
    status = _git(root, "status", "--porcelain", "-z", "--untracked-files=normal").split(b"\0")
    dirty = sum(1 for s in status if s.strip())
    branches, commits = _history(root, ["HEAD"], "refs/heads")
    return {
        "root": root, "name": Path(root).name, "kind": "local", "branch": branch, "head": head,
        "dirty_files": dirty, "branches": branches, "commits": commits, "pull": None, "suggested": None,
    }


def _merged_pr_base(repo: str, pr_head: str, target: str) -> str:
    """For a PR already merged into ``target``: the target as it was just before the merge (first parent of the
    oldest merge commit on the path from the PR to the target), else the commit before the PR's tip."""
    try:
        merges = _git(repo, "rev-list", "--ancestry-path", "--merges", "--reverse", f"{pr_head}..{target}").split()
        if merges:
            return resolve(repo, f"{merges[0].decode()}^1")
    except GitError:
        pass
    try:
        return resolve(repo, f"{pr_head}^1")
    except GitError:
        return pr_head


def inspect_remote(source: str, settings: Settings | None) -> dict:
    if settings is None or not settings.git_remote_enabled:
        raise GitError("Reviewing repositories by URL is turned off on this server.", 403, "remote_disabled")
    remote = parse_remote(source)
    repo = sync_remote(remote, settings, force=True)
    try:
        head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD^{commit}").decode().strip()
    except GitError as e:
        raise GitError("This repository has no commits yet.", code="no_commits") from e
    try:
        default = _git(repo, "symbolic-ref", "--short", "-q", "HEAD").decode().strip() or None
    except GitError:
        default = None
    tips = ["HEAD"]
    pull = suggested = None
    if remote.pr:
        n = remote.pr
        pr_head = resolve(repo, f"pr/{n}/head")
        try:
            target = resolve(repo, f"pr/{n}/merge^1")
        except GitError:
            target = head
        try:
            base = _git(repo, "merge-base", target, pr_head).decode().strip()
        except GitError:
            base = target
        if base == pr_head:
            base = _merged_pr_base(repo, pr_head, target)
        tips = [f"pr/{n}/head", "HEAD"]
        pull = {"number": n, "head": f"pr/{n}/head", "base": base}
        suggested = {"base": base, "head": f"pr/{n}/head"}
    elif remote.branch:
        tip = resolve(repo, remote.branch)
        tips = [remote.branch, "HEAD"]
        base = _git(repo, "merge-base", head, tip).decode().strip() if tip != head else ""
        if base and base != tip:
            suggested = {"base": base, "head": remote.branch}
    branches, commits = _history(repo, tips, "refs/heads")
    if not suggested and len(commits) > 1:
        suggested = {"base": commits[1]["sha"], "head": "HEAD"}
    return {
        "root": remote.url, "name": remote.name, "kind": "remote", "branch": default, "head": head,
        "dirty_files": 0, "branches": branches, "commits": commits, "pull": pull, "suggested": suggested,
    }


# --------------------------------------------------------------------------- browsing


def browse(path: str | None) -> dict:
    """Folders under ``path`` (default: the home folder), marking the ones that are Git repositories."""
    raw = (path or "").strip().strip('"')
    target = Path(raw).expanduser() if raw else Path.home()
    if not target.is_dir():
        raise GitError(f"Folder not found: {raw}", 400, "folder_missing", path=raw)
    target = target.resolve()
    entries = []
    try:
        children = sorted(target.iterdir(), key=lambda c: c.name.lower())
    except OSError as e:
        raise GitError(f"Can't open {target}.", code="folder_denied", path=str(target)) from e
    for child in children:
        try:
            if not child.is_dir() or child.name in _IGNORED_DIRS or child.name.startswith(("$", ".")):
                continue
            entries.append({"name": child.name, "path": str(child), "repo": (child / ".git").exists()})
        except OSError:
            continue
        if len(entries) >= 500:
            break
    places = [{"name": "~", "path": str(Path.home())}]
    if os.name == "nt":
        drives = os.listdrives() if hasattr(os, "listdrives") else [f"{c}:\\" for c in "CDEFGHIJKLMNOPQRSTUVWXYZ"
                                                                     if Path(f"{c}:\\").exists()]
        places += [{"name": d.rstrip("\\"), "path": d} for d in drives]
    else:
        places.append({"name": "/", "path": "/"})
    parent = str(target.parent) if target.parent != target else None
    return {
        "path": str(target), "parent": parent, "repo": (target / ".git").exists(),
        "entries": entries, "places": places,
    }


# -------------------------------------------------------------------------- reading


def _changed(root: str, base: str, head: str) -> list[tuple[str, str]]:
    if head == WORKING:
        out = _git(root, "diff", "--name-status", "-z", "--no-renames", base, "--")
        untracked = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
        extra = [("A", p) for p in untracked.decode("utf-8", "replace").split("\0") if p]
    else:
        out = _git(root, "diff", "--name-status", "-z", "--no-renames", base, head, "--")
        extra = []
    parts = out.decode("utf-8", "replace").split("\0")
    pairs: list[tuple[str, str]] = []
    for i in range(0, len(parts) - 1, 2):
        status, path = parts[i], parts[i + 1]
        if status and path:
            pairs.append((status[0], path))
    seen = {p for _, p in pairs}
    return pairs + [e for e in extra if e[1] not in seen]


def _read_commit(root: str, sha: str, paths: list[str]) -> dict[str, bytes | None]:
    """Contents of many paths at one commit with a single ``git cat-file --batch``."""
    paths = [p for p in paths if "\n" not in p]
    if not paths:
        return {}
    data = _git(root, "cat-file", "--batch", stdin="".join(f"{sha}:{p}\n" for p in paths).encode("utf-8"))
    out: dict[str, bytes | None] = {}
    pos = 0
    for p in paths:
        nl = data.index(b"\n", pos)
        header = data[pos:nl].decode("utf-8", "replace")
        pos = nl + 1
        bits = header.split()
        if len(bits) == 3 and bits[1] == "blob":
            size = int(bits[2])
            out[p] = data[pos : pos + size]
            pos += size + 1
        else:  # "missing" or not a blob (e.g. a submodule)
            out[p] = None
    return out


def _read(root: str, rev: str, paths: list[str]) -> dict[str, bytes | None]:
    if rev != WORKING:
        _prefetch(root, rev, paths)
        return _read_commit(root, rev, paths)
    out: dict[str, bytes | None] = {}
    base = Path(root)
    for p in paths:
        f = base / p
        try:
            out[p] = f.read_bytes() if f.is_file() and not f.is_symlink() else None
        except OSError:
            out[p] = None
    return out


def _python_files(root: str, rev: str) -> list[str]:
    if rev == WORKING:
        out = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        files = [p for p in out.decode("utf-8", "replace").split("\0") if p and (Path(root) / p).is_file()]
    else:
        out = _git(root, "ls-tree", "-r", "-z", "--name-only", rev)
        files = [p for p in out.decode("utf-8", "replace").split("\0") if p]
    return [p for p in files if p.endswith((".py", ".pyi")) and not _ignored(p)]


def _text(blob: bytes | None, limit: int) -> tuple[str | None, str | None]:
    """(text, reason-skipped)."""
    if blob is None:
        return None, None
    if len(blob) > limit:
        return None, "too_large"
    if b"\0" in blob[:8192]:
        return None, "binary"
    try:
        return blob.decode("utf-8"), None
    except UnicodeDecodeError:
        return blob.decode("latin-1"), None


# ---------------------------------------------------------------------------- collect


@dataclass
class Collected:
    root: str
    name: str
    base_label: str
    head_label: str
    files: list[dict] = field(default_factory=list)  # {path, before, after, role: changed|context, status}
    skipped: list[dict] = field(default_factory=list)  # {path, reason}

    @property
    def title(self) -> str:
        return f"{self.name}: {self.base_label} → {self.head_label}"[:200]


def _label(ref: str, sha: str) -> str:
    if sha == WORKING:
        return "uncommitted changes"
    m = re.fullmatch(r"pr/(\d+)/head", ref)
    if m:
        return f"#{m[1]}"
    return ref if not re.fullmatch(r"[0-9a-f]{7,64}", ref) else sha[:8]


def collect(path: str, base_ref: str, head_ref: str, settings: Settings) -> Collected:
    if is_remote(path):
        if not settings.git_remote_enabled:
            raise GitError("Reviewing repositories by URL is turned off on this server.", 403, "remote_disabled")
        remote = parse_remote(path)
        root, name = sync_remote(remote, settings), remote.name
        if (head_ref or "").strip() == WORKING:
            raise GitError("A remote repository has no uncommitted changes — pick a commit or branch.",
                           code="remote_working")
    else:
        root = repo_root(path)
        name = Path(root).name
    if (base_ref or "").strip() == WORKING:
        raise GitError("'Before' must be a commit, branch or tag; 'uncommitted changes' can only be the 'after' side.",
                       code="base_working")
    base = resolve(root, base_ref)
    head = resolve(root, head_ref)
    if base == head:
        raise GitError("Both sides point to the same commit — pick two different points in the history.",
                       code="same_commit")

    col = Collected(root=path.strip() if is_remote(path) else root, name=name,
                    base_label=_label(base_ref.strip(), base), head_label=_label(head_ref.strip(), head))
    changed = [(s, p) for s, p in _changed(root, base, head) if not _ignored(p)]
    if not changed:
        raise GitError("There are no differences between these two points.", code="no_diff")
    too_many = "{n} files changed between these two points — at most {m} per review. Pick two closer commits."
    # Cheap early stop for huge ranges; the exact check (binary / oversized files excluded) follows the read.
    if len(changed) > 5 * settings.max_files:
        raise GitError(too_many.format(n=len(changed), m=settings.max_files), 413, "too_many",
                       n=len(changed), m=settings.max_files)

    paths = [p for _, p in changed]
    before = _read(root, base, [p for s, p in changed if s != "A"])
    after = _read(root, head, [p for s, p in changed if s != "D"])
    total = 0
    for status, p in changed:
        b_txt, b_skip = _text(before.get(p), settings.max_file_bytes)
        a_txt, a_skip = _text(after.get(p), settings.max_file_bytes)
        reason = b_skip or a_skip
        if reason:
            col.skipped.append({"path": p, "reason": reason})
            continue
        if b_txt is None and a_txt is None:
            continue
        total += len((b_txt or "").encode()) + len((a_txt or "").encode())
        col.files.append({"path": p, "before": b_txt, "after": a_txt, "role": "changed", "status": status})
    if not col.files:
        raise GitError("Every changed file is binary or too large to analyse.", code="all_skipped")
    if len(col.files) > settings.max_files:
        raise GitError(too_many.format(n=len(col.files), m=settings.max_files), 413, "too_many",
                       n=len(col.files), m=settings.max_files)
    if total > settings.max_total_bytes:
        mb = settings.max_total_bytes // 1_000_000
        raise GitError(f"The changed files are larger than {mb} MB in total.", 413, "too_large", mb=mb)

    # -- context: unchanged Python files that mention a changed module, so callers show up in the impact map
    room = settings.max_files - len(col.files)
    changed_py = [f["path"] for f in col.files if f["path"].endswith((".py", ".pyi"))]
    if room > 0 and changed_py:
        names = set()
        for p in changed_py:
            pp = PurePosixPath(p)
            names.add(pp.parent.name if pp.stem == "__init__" else pp.stem)
        names.discard("")
        if names:
            word = re.compile(r"\b(" + "|".join(re.escape(n) for n in sorted(names)) + r")\b")
            in_change = set(paths)
            candidates = [p for p in _python_files(root, head) if p not in in_change][:_MAX_CONTEXT_CANDIDATES]
            blobs = _read(root, head, candidates)
            scored: list[tuple[int, str, str]] = []
            for p in candidates:
                txt, skip = _text(blobs.get(p), settings.max_file_bytes)
                if txt is None or skip:
                    continue
                hits = len(word.findall(txt))
                if hits and re.search(r"^\s*(from|import)\s", txt, re.M):
                    scored.append((hits, p, txt))
            scored.sort(key=lambda x: (-x[0], x[1]))
            budget = settings.max_total_bytes - total
            for _, p, txt in scored:
                size = 2 * len(txt.encode())
                if room <= 0 or size > budget:
                    break
                col.files.append({"path": p, "before": txt, "after": txt, "role": "context", "status": "U"})
                room -= 1
                budget -= size
    return col
