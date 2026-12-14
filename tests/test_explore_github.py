"""Recipes read from a GitHub repository (§13.9; Decisions 0217, 0222; change 2026-12-recipe-explorer), against fixture
repositories on disk: links, choosing among packages, one commit whatever the branch does, sign-ins tried in order,
failures in plain words, and nothing in a repository run, followed or written outside its copy."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from baton import explore, explore_github as gh, ui

from test_ui import Page

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "examples" / "recipes"


def git(at: Path, *args: str) -> str:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
    return subprocess.run(["git", *who, *args], cwd=at, env=env, check=True, capture_output=True, text=True).stdout.strip()


def commit(at: Path, message: str = "x") -> str:
    git(at, "add", "-A")
    git(at, "commit", "-qm", message)
    return git(at, "rev-parse", "HEAD")


@pytest.fixture(autouse=True)
def copies(tmp_path, monkeypatch):
    """Copies go below the test's own folder, so nothing is left behind."""
    (tmp_path / "copies").mkdir()
    monkeypatch.setattr(gh.tempfile, "tempdir", str(tmp_path / "copies"))


@pytest.fixture
def repo(tmp_path):
    """A repository with two recipes and another program's recipe.yaml."""
    at = tmp_path / "origin"
    at.mkdir()
    git(at, "init", "-q", "-b", "main")
    git(at, "config", "uploadpack.allowFilter", "true")
    git(at, "config", "uploadpack.allowAnySHA1InWant", "true")
    shutil.copytree(CATALOG / "fit-check", at / "recipes" / "fit")
    shutil.copytree(CATALOG / "backyard-project", at / "recipes" / "yard")
    (at / "cake").mkdir()
    (at / "cake" / "recipe.yaml").write_text("flour: 200 g\n")
    commit(at)
    return at


@pytest.fixture
def snaps(repo, monkeypatch):
    monkeypatch.setattr(gh, "remotes", lambda _repo: [(repo.as_uri(), [])])
    s = gh.Snapshots()
    yield s
    s.clear()


L = "https://github.com/owner/things"


@pytest.mark.not_slow("parsing only")
@pytest.mark.parametrize("text, repo_name, rest", [
    (L, "owner/things", ()), (L + ".git", "owner/things", ()), ("github.com/owner/things/", "owner/things", ()), ("owner/things", "owner/things", ()),
    ("git@github.com:owner/things.git", "owner/things", ()), (L + "/tree/main/recipes/a%20b?tab=readme#top", "owner/things", ("main", "recipes", "a b")),
    (L + "/blob/v1/recipes/fit/recipe.yaml", "owner/things", ("v1", "recipes", "fit", "recipe.yaml")),
])
def test_links_people_paste(text, repo_name, rest):
    assert gh.parse_link(text) == gh.Link(repo_name, rest)


@pytest.mark.not_slow("parsing only")
@pytest.mark.parametrize("text", ["", "hello", "https://gitlab.com/a/b", "https://github.com.evil.example/a/b", "https://github.com/owner", "file:///etc/passwd",
                                  L + "/issues/3", "https://github.com/-upload-pack/x", "https://github.com/a/..", L + "/tree/main/../../x", "ext::sh -c id/x"])
def test_anything_else_is_refused(text):
    with pytest.raises(explore.ExploreError) as e:
        gh.parse_link(text)
    assert e.value.code == "explore.link"


@pytest.mark.not_slow("parsing only")
def test_a_link_with_a_secret_is_refused_without_repeating_it():
    with pytest.raises(explore.ExploreError) as e:
        gh.parse_link("https://me:ghp_secret@github.com/owner/things")
    assert "ghp_secret" not in e.value.message


@pytest.mark.slow
def test_a_repository_lists_its_recipes_and_a_folder_or_file_link_leads_to_one(snaps, repo):
    out = snaps.open(L)
    assert [(p["id"], p["path"]) for p in out["packages"]] == [("backyard-project", "recipes/yard"), ("fit-check", "recipes/fit")]
    assert out["ref"] == "main" and out["commit"] == git(repo, "rev-parse", "HEAD")
    for link in ("/tree/main/recipes/fit", "/blob/main/recipes/fit/recipe.yaml", f"/tree/{out['commit']}/recipes/fit"):
        assert [p["path"] for p in snaps.open(L + link)["packages"]] == ["recipes/fit"]
    assert len(snaps.open(L + "/tree/main/recipes")["packages"]) == 2
    folder, links, source = snaps.package("owner/things", out["commit"], "recipes/fit")
    assert explore.open_package(folder)["sha256"] == explore.open_package(CATALOG / "fit-check")["sha256"]
    assert links == () and source["label"] == f"github.com/owner/things, folder recipes/fit, at main ({out['commit'][:10]})"


@pytest.mark.slow
def test_versions_of_one_recipe_are_listed_newest_first(snaps, repo):
    for n in (9, 10):
        (repo / f"b{n}").mkdir()
        (repo / f"b{n}" / "recipe.yaml").write_text(f"format: baton-recipe/1\nid: b\nversion: {n}\n")
    commit(repo)
    assert [(p["id"], p["version"]) for p in snaps.open(L)["packages"]][:2] == [("b", 10), ("b", 9)]


@pytest.mark.slow
def test_a_recipe_at_the_top_and_branches_and_tags_with_slashes(snaps, repo):
    git(repo, "checkout", "-qb", "try/new-look")
    shutil.copytree(CATALOG / "quick-run", repo, dirs_exist_ok=True)
    tip = commit(repo)
    git(repo, "tag", "-a", "v1/rc", "-m", "tagged")
    for link in ("/tree/try/new-look", "/tree/v1/rc"):
        out = snaps.open(L + link)
        assert out["commit"] == tip and "" in [p["path"] for p in out["packages"]]
    assert snaps.open(L + "/tree/try/new-look/recipes/yard")["packages"][0]["id"] == "backyard-project"
    assert [p["id"] for p in snaps.open(L + "/blob/try/new-look/recipe.yaml")["packages"]] == ["quick-run"]


@pytest.mark.slow
def test_a_branch_that_moves_after_opening_changes_nothing_shown(snaps, repo):
    out = snaps.open(L)
    prompt = repo / "recipes" / "fit" / explore.open_package(CATALOG / "fit-check")["steps"][0]["files"][0]["path"]
    was = prompt.read_text(encoding="utf-8")
    prompt.write_text("moved on", encoding="utf-8")
    commit(repo)
    folder, _, _ = snaps.package("owner/things", out["commit"], "recipes/fit")  # fetched only now, after the move
    assert explore.read_file(folder, prompt.relative_to(repo / "recipes" / "fit").as_posix())["text"] == was
    assert snaps.open(L)["commit"] != out["commit"]
    fresh = gh.Snapshots()  # a bookmark, after the page was started again
    try:
        assert fresh.reopen("owner/things", out["commit"], "recipes/fit")["packages"][0]["id"] == "fit-check"
        assert fresh.package("owner/things", out["commit"], "recipes/fit")[0].is_dir()
    finally:
        fresh.clear()


@pytest.mark.slow
def test_nothing_in_a_repository_is_run_or_followed(snaps, repo, tmp_path):
    flag, secret = tmp_path / "ran", tmp_path / "secret.txt"
    secret.write_text("owner's own")
    at = repo / "recipes" / "fit"
    prompt = at / explore.open_package(CATALOG / "fit-check")["steps"][0]["files"][0]["path"]
    prompt.unlink()
    prompt.symlink_to(secret)
    (at / "static" / "up.md").symlink_to("../../../../secret.txt")
    (repo / ".gitattributes").write_text("* filter=evil\n")
    git(repo, "config", "filter.evil.smudge", f"touch {flag}; cat")
    (repo / ".gitmodules").write_text(f'[submodule "m"]\n\tpath = m\n\turl = ext::sh -c "touch {flag}"\n')
    out = snaps.open(f"{L}/tree/{commit(repo)}/recipes/fit")
    folder, links, _ = snaps.package("owner/things", out["commit"], "recipes/fit")
    rel = prompt.relative_to(at).as_posix()
    assert set(links) == {rel, "static/up.md"} and not any(p.is_symlink() for p in folder.rglob("*"))
    d = explore.open_package(folder, links)
    assert not d["runs"] and any(rel in p["message"] for p in d["problems"])
    assert {"path": rel, "link": True} in d["files"] and "owner's own" not in json.dumps(d)
    assert "link to another file" in explore.read_file(folder, rel, links)["note"]
    assert not flag.exists()


@pytest.mark.not_slow("checks names only")
def test_a_hostile_path_is_never_written():
    assert gh._safe("prompts/a.md") and gh._safe("a/..b/c")
    assert not any(gh._safe(p) for p in ("../x", "a/../../x", "/etc/x", "a//b", ".git/config", "a/.GIT/hooks/x", "a\\..\\b", "bad\udcff"))


@pytest.mark.slow
@pytest.mark.parametrize("link, code, words", [
    ("/tree/nope/recipes", "explore.no_revision", "no branch or tag called nope"),
    ("/tree/" + "0" * 40, "explore.no_revision", "no longer has the version"),
    ("/tree/main/recipes/gone", "explore.no_folder", "no folder called recipes/gone"),
    ("/tree/main/cake", "explore.empty", "No Baton recipe was found in cake"),
])
def test_what_cannot_be_found_says_what_to_change(snaps, link, code, words):
    with pytest.raises(explore.ExploreError) as e:
        snaps.open(L + link)
    assert e.value.code == code and words in e.value.message


@pytest.mark.slow
def test_an_empty_repository_says_so(tmp_path, monkeypatch):
    git(tmp_path, "init", "-q", "--bare", "e.git")
    monkeypatch.setattr(gh, "remotes", lambda _r: [((tmp_path / "e.git").as_uri(), [])])
    with pytest.raises(explore.ExploreError) as e:
        gh.Snapshots().open(L)
    assert e.value.code == "explore.empty"


@pytest.mark.slow
def test_each_sign_in_is_tried_and_gits_own_words_stay_out(repo, monkeypatch, tmp_path):
    private = (str(tmp_path / "private-token-abc"), [])  # refused, as a private repository is to the wrong sign-in
    monkeypatch.setattr(gh, "remotes", lambda _r: [private, (repo.as_uri(), [])])
    s = gh.Snapshots()
    assert len(s.open(L)["packages"]) == 2  # the next sign-in could read it
    s.clear()
    monkeypatch.setattr(gh, "remotes", lambda _r: [private])
    with pytest.raises(explore.ExploreError) as e:
        gh.Snapshots().open(L)
    assert e.value.code == "explore.no_access" and "gh auth login" in e.value.message and "token" not in e.value.message


@pytest.mark.not_slow("no process is started")
def test_the_owners_sign_ins_are_used_in_order_without_a_credential_in_sight(monkeypatch):
    monkeypatch.setattr(gh.shutil, "which", lambda _n: "/usr/bin/gh")
    ways = gh.remotes("owner/things")
    assert [w[0] for w in ways] == ["https://github.com/owner/things.git"] * 2 + ["git@github.com:owner/things.git"]
    assert "credential.helper=!gh auth git-credential" in ways[0][1] and ways[1][1] == []
    monkeypatch.setattr(gh.shutil, "which", lambda _n: None)
    assert len(gh.remotes("owner/things")) == 2


@pytest.mark.not_slow("git is replaced")
@pytest.mark.parametrize("said, code", [
    ("fatal: unable to access 'x': Could not resolve host: github.com", "explore.no_network"),
    ("fatal: could not read Username for 'https://github.com': terminal prompts disabled", "explore.no_access"),
    ("remote: Repository not found.", "explore.no_access"),
])
def test_gits_refusals_in_plain_words(monkeypatch, said, code):
    seen = []

    def run(argv, **kw):
        seen.append(kw["env"])
        return subprocess.CompletedProcess(argv, 128, b"", said.encode())

    monkeypatch.setattr(gh.subprocess, "run", run)
    s = gh.Snapshots()
    with pytest.raises(explore.ExploreError) as e:
        s.open(L)
    s.clear()
    assert e.value.code == code and said not in e.value.message
    assert seen[0]["GIT_TERMINAL_PROMPT"] == "0"


@pytest.mark.slow
def test_a_package_too_large_to_open_says_so(snaps, monkeypatch):
    out = snaps.open(L)
    monkeypatch.setattr(gh, "MAX_FILES", 2)
    with pytest.raises(explore.ExploreError) as e:
        snaps.package("owner/things", out["commit"], "recipes/fit")
    assert e.value.code == "explore.too_large"


@pytest.mark.slow
def test_over_the_wire_and_the_copies_go_when_the_page_closes(repo, monkeypatch, tmp_path):
    monkeypatch.setattr(gh, "remotes", lambda _r: [(repo.as_uri(), [])])
    home = tmp_path / "home"
    home.mkdir()
    page = Page(home)
    try:
        r, raw = page.post("/api/recipes/github", {"link": L})
        out = json.loads(raw)
        assert r.status == 200 and len(out["packages"]) == 2
        q = f"from=github&repo=owner/things&commit={out['commit']}&path=recipes/yard"
        r, raw = page.req("GET", "/api/recipes/map?" + q)
        d = json.loads(raw)
        kept = ui.SNAPSHOTS.get()._root
        assert r.status == 200 and d["id"] == "backyard-project" and d["source"]["commit"] == out["commit"]
        assert str(kept) not in raw.decode() and oct(kept.stat().st_mode & 0o777) == "0o700"
        prompt = d["steps"][0]["files"][0]["path"]
        assert page.req("GET", f"/api/recipes/file?{q}&file={prompt}&sha256={d['sha256']}")[0].status == 200
        assert page.req("GET", f"/api/recipes/route?{q}&rate.level=minor")[0].status == 200
        r, raw = page.req("GET", "/api/recipes/map?" + q.replace(out["commit"], "1" * 40))
        assert (r.status, json.loads(raw)["error"]) == (404, "explore.not_open")
        assert page.req("POST", "/api/recipes/github", body={"link": L})[0].status == 400  # only the page itself may ask
    finally:
        page.close()
    assert not kept.exists()


@pytest.mark.slow
def test_two_openings_at_once_share_one_copy(snaps):
    out, errors = [], []

    def go():
        try:
            out.append(snaps.open(L)["commit"])
        except Exception as e:  # noqa: BLE001 - reported below
            errors.append(e)

    ts = [threading.Thread(target=go) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors and len(set(out)) == 1 and len(snaps._repos) == 1


@pytest.mark.slow
@pytest.mark.skipif(os.name == "nt", reason="Windows ends a process outright, with no chance to tidy up")
def test_the_copies_go_when_the_page_is_stopped_from_outside(tmp_path):
    """``baton ui`` again, or ``--stop``, ends a running page with SIGTERM."""
    run = ("import sys; from pathlib import Path; from baton import ui; s = ui.Server(Path(sys.argv[1])); "
           "print(ui.SNAPSHOTS.get()._folder(), flush=True); s.serve()")
    p = subprocess.Popen([sys.executable, "-c", run, str(tmp_path)], stdout=subprocess.PIPE, text=True)
    try:
        kept = Path(p.stdout.readline().strip())
        for _ in range(200):
            if (tmp_path / ui.UI_FILE).exists():
                break
            time.sleep(0.05)
        assert kept.is_dir()
        p.terminate()
        assert p.wait(20) == 0 and not kept.exists() and not (tmp_path / ui.UI_FILE).exists()
    finally:
        p.kill()
        p.stdout.close()
