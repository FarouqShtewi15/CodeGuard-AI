"""Git import against real temporary repositories."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from app.config import Settings, get_settings
from app.services import git_import as gi

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")

LIB_V1 = "def charge(user, amount):\n    return amount\n\n\ndef old_helper():\n    return 1\n"
LIB_V2 = "def charge(user, amount, currency):\n    return amount\n"
USE = "from pkg.lib import charge\n\n\ndef checkout(user):\n    return charge(user, 10)\n"
OTHER = "def unrelated():\n    return 42\n"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false", *args],
        check=True, capture_output=True, text=True,
    ).stdout


def write(repo: Path, rel: str, content: str | bytes) -> None:
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        p.write_bytes(content)
    else:
        p.write_text(content, encoding="utf-8")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "shop"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    write(r, "pkg/__init__.py", "")
    write(r, "pkg/lib.py", LIB_V1)
    write(r, "pkg/use.py", USE)
    write(r, "pkg/other.py", OTHER)
    write(r, "pkg/old.py", "X = 1\n")
    write(r, "logo.png", b"\x89PNG\r\n\x1a\n\x00\x00binary")
    write(r, "node_modules/dep/index.py", "print('vendored')\n")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "initial")
    # feature branch: breaking signature change, a new file, a deleted file, a changed binary
    git(r, "checkout", "-q", "-b", "feature")
    write(r, "pkg/lib.py", LIB_V2)
    write(r, "pkg/new.py", "def fresh():\n    return 'new'\n")
    (r / "pkg/old.py").unlink()
    write(r, "logo.png", b"\x89PNG\r\n\x1a\n\x00\x00changed")
    write(r, "node_modules/dep/index.py", "print('vendored v2')\n")
    git(r, "add", "-A")
    git(r, "commit", "-q", "-m", "multi-currency")
    git(r, "checkout", "-q", "main")
    return r


def settings(**kw) -> Settings:
    return Settings(_env_file=None, **kw)


# ----------------------------------------------------------------------------- service


def test_inspect_reports_branch_history_and_dirty_state(repo: Path):
    write(repo, "pkg/lib.py", LIB_V1 + "\nx = eval(input())\n")
    write(repo, "pkg/draft.py", "def draft():\n    pass\n")
    info = gi.inspect(str(repo / "pkg"))  # any folder inside the repository works
    assert Path(info["root"]) == repo and info["name"] == "shop" and info["branch"] == "main"
    assert {b["name"] for b in info["branches"]} == {"main", "feature"}
    assert [c["subject"] for c in info["commits"]] == ["initial"]
    assert info["dirty_files"] == 2


def test_branch_comparison_collects_changes_and_callers(repo: Path):
    col = gi.collect(str(repo), "main", "feature", settings())
    by = {f["path"]: f for f in col.files}
    assert by["pkg/lib.py"]["role"] == "changed" and by["pkg/lib.py"]["after"] == LIB_V2
    assert by["pkg/new.py"]["before"] is None and by["pkg/old.py"]["after"] is None
    assert by["pkg/use.py"]["role"] == "context" and by["pkg/use.py"]["before"] == by["pkg/use.py"]["after"] == USE
    assert "pkg/other.py" not in by  # doesn't mention a changed module
    assert not any(p.startswith("node_modules/") for p in by)
    assert col.skipped == [{"path": "logo.png", "reason": "binary"}]
    assert col.title == "shop: main → feature"


def test_uncommitted_and_untracked_work_can_be_reviewed(repo: Path):
    write(repo, "pkg/lib.py", LIB_V1 + "\nx = eval(input())\n")
    write(repo, "pkg/draft.py", "def draft():\n    pass\n")
    col = gi.collect(str(repo), "HEAD", gi.WORKING, settings())
    by = {f["path"]: f for f in col.files if f["role"] == "changed"}
    assert set(by) == {"pkg/lib.py", "pkg/draft.py"}
    assert "eval(input())" in by["pkg/lib.py"]["after"] and by["pkg/draft.py"]["before"] is None
    assert col.title == "shop: HEAD → uncommitted changes"


def test_commit_ids_and_relative_refs_work(repo: Path):
    sha = git(repo, "rev-parse", "feature").strip()
    col = gi.collect(str(repo), "feature~1", sha, settings())
    assert {f["path"] for f in col.files if f["role"] == "changed"} == {"pkg/lib.py", "pkg/new.py", "pkg/old.py"}
    assert col.head_label == sha[:8]


@pytest.mark.parametrize("ref", ["--output=/tmp/pwned", "-p", "main;rm -rf /", "$(whoami)", "a b", "x" * 300])
def test_hostile_or_malformed_refs_are_rejected(repo: Path, ref: str):
    with pytest.raises(gi.GitError) as e:
        gi.collect(str(repo), ref, "feature", settings())
    assert e.value.status == 400


def test_clear_errors_for_common_mistakes(repo: Path, tmp_path: Path):
    cases = [
        (lambda: gi.collect(str(repo), "nope", "feature", settings()), "was not found"),
        (lambda: gi.collect(str(repo), gi.WORKING, "main", settings()), "'Before' must be"),
        (lambda: gi.collect(str(repo), "main", "main", settings()), "same commit"),
        (lambda: gi.collect(str(repo), "HEAD", gi.WORKING, settings()), "no differences"),
        (lambda: gi.inspect(str(tmp_path / "missing")), "Folder not found"),
        (lambda: gi.inspect(str(tmp_path)), "not inside a Git repository"),
        (lambda: gi.inspect(""), "Enter the path"),
    ]
    for fn, needle in cases:
        with pytest.raises(gi.GitError, match=needle):
            fn()


def test_too_many_changed_files_is_refused_with_advice(repo: Path):
    with pytest.raises(gi.GitError, match="at most 2 per review") as e:
        gi.collect(str(repo), "main", "feature", settings(max_files=2))
    assert e.value.status == 413


def test_context_files_respect_the_file_budget(repo: Path):
    col = gi.collect(str(repo), "main", "feature", settings(max_files=3))
    assert len(col.files) == 3 and all(f["role"] == "changed" for f in col.files)


# --------------------------------------------------------------------------------- API


def test_api_flow_inspect_preview_review(client, repo: Path):
    info = client.post("/api/git/inspect", json={"path": str(repo)}).json()
    assert info["branch"] == "main"
    prev = client.post("/api/git/preview", json={"path": str(repo), "base": "main", "head": "feature"}).json()
    assert prev["counts"] == {"changed": 3, "context": 1, "skipped": 1} and prev["title"] == "shop: main → feature"
    r = client.post("/api/git/review", json={"path": str(repo), "base": "main", "head": "feature"})
    assert r.status_code == 201, r.text
    review = r.json()
    assert review["title"] == "shop: main → feature"
    broken = review["impact"]["broken"]
    assert any(b["caller"] == "pkg.use.checkout" and "currency" in b["detail"] for b in broken)
    assert review["risk_level"] in {"high", "critical"}


def test_api_errors_are_readable(client, repo: Path):
    r = client.post("/api/git/preview", json={"path": str(repo), "base": "--output=x", "head": "feature"})
    body = r.json()
    assert r.status_code == 400 and "not a valid" in body["detail"]
    assert body["code"] == "bad_ref" and body["params"] == {"ref": "--output=x"}
    r = client.post("/api/git/inspect", json={"path": str(repo / "nowhere")})
    body = r.json()
    assert r.status_code == 400 and body["code"] == "folder_missing" and body["params"]["path"].endswith("nowhere")
    r = client.post("/api/git/preview", json={"path": str(repo), "base": "HEAD", "head": "HEAD"})
    assert r.json()["code"] == "same_commit"


def test_git_import_can_be_switched_off(client, app, repo: Path):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, git_import_enabled=False)
    try:
        assert client.post("/api/git/inspect", json={"path": str(repo)}).status_code == 403
        assert client.get("/api/config").json()["git_import"] is False
    finally:
        app.dependency_overrides.clear()
    assert client.get("/api/config").json()["git_import"] is True


# ------------------------------------------------------------------------------ remote


@pytest.fixture
def server(repo: Path, tmp_path: Path, monkeypatch) -> str:
    """A bare copy of ``repo`` served over file:// (with a GitHub-style pull request ref) standing in for a host."""
    bare = tmp_path / "server" / "shop.git"
    bare.parent.mkdir()
    subprocess.run(["git", "clone", "-q", "--bare", str(repo), str(bare)], check=True)
    git(bare, "config", "uploadpack.allowFilter", "true")
    git(bare, "config", "uploadpack.allowAnySHA1InWant", "true")
    git(bare, "update-ref", "refs/pull/7/head", "refs/heads/feature")
    monkeypatch.setattr(gi, "ALLOW_FILE_URLS", True)
    return bare.as_uri()


def test_parse_remote_accepts_hosts_and_refuses_the_rest():
    pr = gi.parse_remote("https://github.com/acme/shop/pull/12/files")
    assert (pr.url, pr.clone_url, pr.name, pr.pr) == ("https://github.com/acme/shop/pull/12", "https://github.com/acme/shop.git", "shop", 12)
    tree = gi.parse_remote("https://github.com/acme/shop/tree/feature/x")
    assert tree.branch == "feature/x" and tree.pr is None
    assert gi.parse_remote("git@gitlab.com:acme/shop.git").name == "shop"
    assert gi.parse_remote("https://gitlab.com/acme/shop.git/").url == "https://gitlab.com/acme/shop.git"
    for bad in ["file:///etc", "ext::sh -c id", "-uhttps://x", "https://github.com/acme/shop/tree/../x", r"C:\repo"]:
        with pytest.raises(gi.GitError) as e:
            gi.parse_remote(bad)
        assert e.value.code == "bad_url"
    assert gi.is_remote("git@github.com:acme/shop.git") and not gi.is_remote(r"C:\Users\me\shop")


def test_remote_repository_is_cloned_without_contents_and_reviewed(server: str, tmp_path: Path):
    s = settings(git_cache_dir=str(tmp_path / "cache"))
    info = gi.inspect(server, s)
    assert info["kind"] == "remote" and info["name"] == "shop" and info["dirty_files"] == 0
    assert {b["name"] for b in info["branches"]} == {"main", "feature"}
    col = gi.collect(server, "main", "feature", s)
    changed = {f["path"]: f for f in col.files if f["role"] == "changed"}
    assert changed["pkg/lib.py"]["before"] == LIB_V1 and changed["pkg/lib.py"]["after"] == LIB_V2
    assert [f["path"] for f in col.files if f["role"] == "context"] == ["pkg/use.py"]
    # Only what the review needed was downloaded: an unrelated file's contents are still missing.
    cache = next(p for p in (tmp_path / "cache").iterdir() if p.is_dir())
    oid = git(cache, "rev-parse", "main:node_modules/dep/index.py").strip()  # ignored folder: never read
    check = subprocess.run(["git", "-C", str(cache), "cat-file", "-e", oid], env={**__import__("os").environ, "GIT_NO_LAZY_FETCH": "1"})
    assert check.returncode != 0
    with pytest.raises(gi.GitError) as e:
        gi.collect(server, "main", gi.WORKING, s)
    assert e.value.code == "remote_working"


def test_pull_request_url_suggests_its_own_range(server: str, tmp_path: Path, monkeypatch):
    s = settings(git_cache_dir=str(tmp_path / "cache"))
    pr = gi.Remote(url=server + "#pr7", clone_url=server, name="shop", pr=7)
    monkeypatch.setattr(gi, "parse_remote", lambda _src: pr)
    info = gi.inspect(server, s)
    main = git(Path(server.removeprefix("file:///")), "rev-parse", "main").strip()
    assert info["pull"] == {"number": 7, "head": "pr/7/head", "base": main}
    assert info["suggested"] == {"base": main, "head": "pr/7/head"}
    assert info["commits"][0]["subject"] == "multi-currency"  # the PR's own commits are listed
    col = gi.collect(server, main, "pr/7/head", s)
    assert col.head_label == "#7" and any(f["path"] == "pkg/lib.py" for f in col.files)
    missing = gi.Remote(url=server, clone_url=server, name="shop", pr=99)
    with pytest.raises(gi.GitError) as e:
        gi.sync_remote(missing, s)
    assert e.value.code == "pr_missing"


def test_remote_errors_are_coded(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(gi, "ALLOW_FILE_URLS", True)
    s = settings(git_cache_dir=str(tmp_path / "cache"))
    with pytest.raises(gi.GitError) as e:
        gi.inspect((tmp_path / "nope.git").as_uri(), s)
    assert e.value.code in {"remote_denied", "remote_failed", "remote_offline"}
    with pytest.raises(gi.GitError) as e:
        gi.inspect("https://github.com/acme/shop", settings(git_remote_enabled=False))
    assert e.value.code == "remote_disabled" and e.value.status == 403


def test_browse_lists_folders_and_marks_repositories(repo: Path):
    out = gi.browse(str(repo.parent))
    shop = next(e for e in out["entries"] if e["name"] == "shop")
    assert shop["repo"] is True and Path(out["path"]) == repo.parent.resolve()
    inside = gi.browse(str(repo))
    assert inside["repo"] is True and "node_modules" not in {e["name"] for e in inside["entries"]}
    assert inside["parent"] and inside["places"]
    with pytest.raises(gi.GitError) as e:
        gi.browse(str(repo / "missing"))
    assert e.value.code == "folder_missing"


def test_api_browse_and_config(client, repo: Path):
    r = client.post("/api/git/browse", json={"path": str(repo)})
    assert r.status_code == 200 and r.json()["repo"] is True
    assert client.get("/api/config").json()["git_remote"] is True


# ------------------------------------------------------------------------------ re-runs


def test_rerun_reads_the_working_tree_again_and_compares(client, repo: Path):
    write(repo, "pkg/lib.py", LIB_V1 + "\n\ndef run(cmd):\n    return eval(cmd)\n\n\ndef load(s):\n    import pickle\n    return pickle.loads(s)\n")
    r = client.post("/api/git/review", json={"path": str(repo), "base": "HEAD", "head": gi.WORKING})
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["source"] == {"kind": "git", "path": str(repo), "base": "HEAD", "head": gi.WORKING}
    assert first["comparison"] is None and first["findings_introduced"] >= 2
    # dismiss one finding, then fix the other in the working tree and re-run
    findings = client.get(f"/api/reviews/{first['id']}/findings").json()["items"]
    pickle_f = next(f for f in findings if "pickle" in (f["snippet"] or "") and f["lifecycle"] == "introduced")
    assert client.patch(f"/api/reviews/{first['id']}/findings/{pickle_f['id']}", json={"triage": "dismissed", "triage_note": "trusted input"}).status_code == 200
    write(repo, "pkg/lib.py", LIB_V1 + "\n\ndef load(s):\n    import pickle\n    return pickle.loads(s)\n")
    r = client.post(f"/api/git/rerun/{first['id']}")
    assert r.status_code == 201, r.text
    second = r.json()
    assert second["previous_id"] == first["id"] and second["title"] == first["title"]
    cmp = second["comparison"]
    assert cmp["previous_id"] == first["id"] and cmp["fixed"] >= 1 and cmp["new"] == 0 and cmp["still"] >= 1
    assert any("eval" in i["title"].lower() or i["rule_id"] for i in cmp["fixed_items"])
    again = client.get(f"/api/reviews/{second['id']}/findings").json()["items"]
    carried = next(f for f in again if "pickle" in (f["snippet"] or "") and f["lifecycle"] == "introduced")
    assert carried["triage"] == "dismissed" and carried["triage_note"] == "trusted input"
    # deleting the earlier run leaves the later one intact (link cleared)
    assert client.delete(f"/api/reviews/{first['id']}").status_code == 204
    assert client.get(f"/api/reviews/{second['id']}").json()["comparison"] is None


def test_rerun_of_pasted_code_is_refused_and_inputs_are_returned(client):
    r = client.post("/api/reviews", json={"files": [{"path": "a.py", "before": "x = 1\n", "after": "x = 2\n"}]})
    rid = r.json()["id"]
    assert r.json()["source"] is None
    r = client.post(f"/api/git/rerun/{rid}")
    assert r.status_code == 400 and r.json()["code"] == "rerun_manual"
    inputs = client.get(f"/api/reviews/{rid}/inputs").json()
    assert inputs["files"] == [{"path": "a.py", "before": "x = 1\n", "after": "x = 2\n"}]
    r = client.post("/api/reviews", json={"previous_id": rid, "files": [{"path": "a.py", "before": "x = 1\n", "after": "x = 3\n"}]})
    assert r.json()["previous_id"] == rid and r.json()["comparison"]["previous_id"] == rid


def test_merged_pull_request_compares_against_the_target_before_the_merge(repo: Path, tmp_path: Path, monkeypatch):
    before_merge = git(repo, "rev-parse", "main").strip()
    git(repo, "merge", "-q", "--no-ff", "-m", "Merge feature", "feature")
    bare = tmp_path / "server2" / "shop.git"
    bare.parent.mkdir()
    subprocess.run(["git", "clone", "-q", "--bare", str(repo), str(bare)], check=True)
    git(bare, "config", "uploadpack.allowFilter", "true")
    git(bare, "config", "uploadpack.allowAnySHA1InWant", "true")
    git(bare, "update-ref", "refs/pull/3/head", "refs/heads/feature")
    monkeypatch.setattr(gi, "ALLOW_FILE_URLS", True)
    pr = gi.Remote(url=bare.as_uri(), clone_url=bare.as_uri(), name="shop", pr=3)
    monkeypatch.setattr(gi, "parse_remote", lambda _src: pr)
    info = gi.inspect(bare.as_uri(), settings(git_cache_dir=str(tmp_path / "cache")))
    assert info["suggested"] == {"base": before_merge, "head": "pr/3/head"}
