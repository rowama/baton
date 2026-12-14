"""Recipe packages read from a GitHub repository, for the recipe explorer (§13.9; Decisions 0217, 0222).

A link becomes one commit, and everything shown comes from that commit, whatever happens to the branch afterwards. Git
fetches it into an empty bare repository: first the list of files, then the contents of each ``recipe.yaml``, then those
of the one package opened. Nothing is checked out, so no hook, filter, submodule or link in the repository takes effect,
and a symbolic link is listed, never written or followed.

Access is the owner's own: the GitHub command line's sign-in, git's, or an SSH key. Git asks them itself. Baton never
reads, stores or shows a credential, and git's own messages are translated, never passed on. Copies live in a private
temporary folder until the page closes.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlsplit

from . import data
from .explore import ExploreError, forget
from .recipe import RECIPE_FILE

LIST_TIMEOUT_S = 30.0
FETCH_TIMEOUT_S = 120.0
MAX_PACKAGES = 200  # recipe.yaml files looked at in one repository
MAX_FILES = 2000  # files in one package
MAX_BYTES = 50 * 1024 * 1024
MAX_REPOS = 10  # repositories kept at once; the oldest goes first

_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
_REPO = re.compile(r"[A-Za-z0-9._-]{1,100}")
_COMMIT = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True)
class Link:
    repo: str  # owner/name
    rest: tuple[str, ...] = ()  # what follows /tree/ or /blob/: a branch, tag or commit, then a path


def parse_link(text: str) -> Link:
    """A pasted GitHub address. Refused unless it names a repository on github.com; what was pasted is never repeated."""
    raw = text.strip()
    ssh = re.fullmatch(r"(?:ssh://)?git@github\.com[:/](.+)", raw)
    if ssh:
        raw = "https://github.com/" + ssh.group(1)
    elif re.fullmatch(r"[\w.-]+/[\w.-]+", raw) and not raw.lower().startswith("github.com/"):
        raw = "https://github.com/" + raw
    elif "://" not in raw:
        raw = "https://" + raw
    try:
        url = urlsplit(raw)
        host, secret = (url.hostname or "").lower(), url.username or url.password
    except ValueError:  # expected: not an address at all; refused below
        host, secret, url = "", None, urlsplit("")
    if secret:
        raise ExploreError("explore.link", "That link has a user name or password in it. Paste the plain link from your browser; "
                           "Baton uses the sign-in this computer already has.")
    if host not in ("github.com", "www.github.com") or url.scheme not in ("https", "http"):
        raise ExploreError("explore.link", "That is not a GitHub link. It should look like https://github.com/owner/repository.")
    parts = [unquote(p) for p in url.path.split("/") if p]
    if len(parts) < 2:
        raise ExploreError("explore.link", "That link does not name a repository. It should look like https://github.com/owner/repository.")
    owner, name, rest = parts[0], parts[1].removesuffix(".git"), parts[2:]
    if not _OWNER.fullmatch(owner) or not _REPO.fullmatch(name) or name in (".", ".."):
        raise ExploreError("explore.link", "That link does not name a repository. It should look like https://github.com/owner/repository.")
    if rest and rest[0] not in ("tree", "blob", "commit"):
        raise ExploreError("explore.link", "That link is to another part of GitHub. Paste a link to the repository, or to a recipe's folder or recipe.yaml.")
    if any(p in (".", "..") or "\0" in p for p in rest):
        raise ExploreError("explore.link", "That link does not name a folder in the repository.")
    return Link(f"{owner}/{name}", tuple(rest[1:]))


def remotes(repo: str) -> list[tuple[str, list[str]]]:
    """How to reach a repository with the sign-ins this computer already has: (address, git options), in order."""
    https, ssh = f"https://github.com/{repo}.git", f"git@github.com:{repo}.git"
    gh = [(https, ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"])] if shutil.which("gh") else []
    return [*gh, (https, []), (ssh, [])]


class _GitFailed(Exception):
    """Git refused: ``kind`` is ``access``, ``network`` or ``other``. Its own words stay here."""

    def __init__(self, kind: str) -> None:
        super().__init__(kind)
        self.kind = kind


def _git(args: list[str], *, cwd: Path, timeout: float, stdin: bytes | None = None) -> bytes:
    env = {k: v for k, v in os.environ.items() if k not in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_ASKPASS", "SSH_ASKPASS")}
    # Never prompt: a page cannot answer, and a prompt would hang.
    env |= {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "LC_ALL": "C", "GIT_NO_LAZY_FETCH": "1",
            "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=10"}
    base = ["git", "-c", "core.askPass=", "-c", "gc.auto=0", "-c", "maintenance.auto=false", "-c", "core.hooksPath=/dev/null", "-c", "protocol.ext.allow=never"]
    try:
        p = subprocess.run([*base, *args], cwd=cwd, env=env, input=stdin if stdin is not None else b"", capture_output=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise _GitFailed("network") from None
    except FileNotFoundError:
        raise ExploreError("explore.no_git", "Opening from GitHub needs git, which is not installed on this computer.") from None
    if p.returncode == 0:
        return p.stdout
    err = p.stderr.decode("utf-8", "replace").lower()
    if any(s in err for s in ("could not resolve host", "couldn't connect", "failed to connect", "connection timed out", "connection refused",
                              "network is unreachable", "temporary failure in name resolution", "could not resolve hostname")):
        raise _GitFailed("network")
    if any(s in err for s in ("could not read username", "could not read password", "authentication failed", "not found", "permission denied", "access denied",
                              "403", "401", "host key verification failed", "could not read from remote repository", "does not appear to be a git repository")):
        raise _GitFailed("access")
    raise _GitFailed("other")


def _no_access(repo: str) -> ExploreError:
    return ExploreError("explore.no_access", f"GitHub does not show {repo} to this computer. Either there is no repository of that name, or it is private and "
                        "this computer is not signed in to an account that can read it. Check the link. For a private repository, sign in with "
                        "the command gh auth login in a terminal, then try again.")


def _unreachable() -> ExploreError:
    return ExploreError("explore.no_network", "GitHub could not be reached, or took too long to answer. Check the connection and try again. "
                        "The recipes on this computer still open without a network.")


@dataclass
class _Repo:
    """One commit of one repository, as fetched."""

    repo: str
    commit: str
    folder: Path
    remote: tuple[str, list[str]]
    ref: str | None = None
    files: list[tuple[str, str, str]] = field(default_factory=list)  # (mode, blob, path)
    packages: dict[str, tuple[Path, tuple[str, ...]]] = field(default_factory=dict)  # path in the repository -> (copy, links)


class Snapshots:
    """What the page has fetched from GitHub, by repository and commit; removed when the page closes."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._root: Path | None = None
        self._repos: dict[tuple[str, str], _Repo] = {}

    # -- opening a link ----------------------------------------------------

    def open(self, link: str) -> dict[str, Any]:
        """The recipe packages a pasted link leads to, at one commit."""
        at = parse_link(link)
        with self._lock:
            remote, refs, default = self._refs(at.repo)
            commit, ref, path = self._resolve(at, refs, default)
            return self._listing(self._fetch(at.repo, commit, remote, ref), path)

    def reopen(self, repo: str, commit: str, path: str) -> dict[str, Any]:
        """The same commit again, from a bookmark."""
        at = parse_link(f"https://github.com/{repo}")
        if not _COMMIT.fullmatch(commit):
            raise ExploreError("explore.no_revision", "That address does not name a version of the repository.")
        with self._lock:
            got = self._repos.get((at.repo, commit))
            if got is None:
                remote, _, _ = self._refs(at.repo)
                got = self._fetch(at.repo, commit, remote, None)
            return self._listing(got, path)

    def _refs(self, repo: str) -> tuple[tuple[str, list[str]], dict[str, str], str | None]:
        """The way in that works, the repository's branches and tags, and its default branch."""
        for url, options in remotes(repo):
            try:
                out = _git([*options, "ls-remote", "--symref", "--", url, "HEAD", "refs/heads/*", "refs/tags/*"], cwd=self._folder(), timeout=LIST_TIMEOUT_S).decode("utf-8", "replace")
            except _GitFailed as e:
                if e.kind == "network":
                    raise _unreachable() from None
                continue  # expected: this sign-in cannot read it; the next may
            found: dict[str, str] = {}
            default = None
            for line in out.splitlines():
                value, _, name = line.partition("\t")
                if value.startswith("ref: "):
                    default = value[len("ref: refs/heads/"):]
                elif name.endswith("^{}"):  # an annotated tag: the commit it stands for
                    found[name[:-3]] = value
                else:
                    found.setdefault(name, value)
            return (url, options), found, default
        raise _no_access(repo)

    @staticmethod
    def _resolve(at: Link, refs: dict[str, str], default: str | None) -> tuple[str, str | None, str]:
        """(commit, branch or tag name, path). A branch name may hold slashes, so the longest real name wins."""
        if not at.rest:
            if "HEAD" not in refs:
                raise ExploreError("explore.empty", f"{at.repo} has nothing in it yet.")
            return refs["HEAD"], default, ""
        for n in range(len(at.rest), 0, -1):
            name = "/".join(at.rest[:n])
            for kind in ("refs/heads/", "refs/tags/"):
                if kind + name in refs:
                    return refs[kind + name], name, "/".join(at.rest[n:])
        if _COMMIT.fullmatch(at.rest[0]):
            return at.rest[0], None, "/".join(at.rest[1:])
        raise ExploreError("explore.no_revision", f"{at.repo} has no branch or tag called {at.rest[0]}. It may have been renamed or removed. "
                           "To name a commit, use its full 40-character id.")

    # -- fetching ----------------------------------------------------------

    def _folder(self) -> Path:
        if self._root is None or not self._root.is_dir():
            self._root = Path(tempfile.mkdtemp(prefix="baton-ui-recipes-"))  # 0700
        return self._root

    def _fetch(self, repo: str, commit: str, remote: tuple[str, list[str]], ref: str | None) -> _Repo:
        key = (repo, commit)
        if key in self._repos:
            got = self._repos.pop(key)
            self._repos[key] = got  # most recently used last
            got.ref = ref or got.ref
            return got
        folder = Path(tempfile.mkdtemp(prefix="repo-", dir=self._folder()))
        got = _Repo(repo, commit, folder, remote, ref)
        try:
            _git(["init", "-q", "--bare", "--template=", "git"], cwd=folder, timeout=LIST_TIMEOUT_S)
            self._wants(got, [commit])
            listing = _git(["ls-tree", "-r", "-z", "--full-tree", commit], cwd=folder / "git", timeout=LIST_TIMEOUT_S)
        except _GitFailed as e:
            shutil.rmtree(folder, ignore_errors=True)
            if e.kind == "network":
                raise _unreachable() from None
            raise ExploreError("explore.no_revision", f"{repo} no longer has the version that link names ({commit[:10]}).") from None
        for row in listing.split(b"\0"):
            if row:
                meta, _, path = row.partition(b"\t")
                mode, _, blob = meta.decode("ascii").split(" ")
                got.files.append((mode, blob, path.decode("utf-8", "surrogateescape")))
        self._repos[key] = got
        while len(self._repos) > MAX_REPOS:
            old = self._repos.pop(next(iter(self._repos)))
            shutil.rmtree(old.folder, ignore_errors=True)
            forget(old.folder)
        return got

    @staticmethod
    def _wants(r: _Repo, objects: list[str]) -> None:
        url, options = r.remote
        _git([*options, "fetch", "-q", "--depth", "1", "--no-tags", "--no-recurse-submodules", "--filter=blob:none", "--stdin", "--", url],
             cwd=r.folder / "git", timeout=FETCH_TIMEOUT_S, stdin="\n".join(objects).encode("ascii") + b"\n")

    def _contents(self, r: _Repo, blobs: list[str]) -> dict[str, bytes]:
        """The contents of these files, fetched in one go."""
        todo = list(dict.fromkeys(blobs))
        if not todo:
            return {}
        at, ids = r.folder / "git", ("\n".join(todo) + "\n").encode("ascii")
        try:
            have = _git(["cat-file", "--batch-check"], cwd=at, timeout=LIST_TIMEOUT_S, stdin=ids).decode("ascii", "replace")
            absent = [line.split()[0] for line in have.splitlines() if line.endswith(" missing")]
            if absent:
                self._wants(r, absent)
            sizes = _git(["cat-file", "--batch-check=%(objectsize)"], cwd=at, timeout=LIST_TIMEOUT_S, stdin=ids).split()
            if sum(int(s) for s in sizes if s.isdigit()) > MAX_BYTES:
                raise ExploreError("explore.too_large", f"That recipe is larger than the explorer opens ({MAX_BYTES >> 20} MB).")
            raw = _git(["cat-file", "--batch"], cwd=at, timeout=FETCH_TIMEOUT_S, stdin=ids)
        except _GitFailed:
            raise _unreachable() from None
        out: dict[str, bytes] = {}
        pos = 0
        for _ in todo:
            end = raw.index(b"\n", pos)
            head = raw[pos:end].split()
            pos = end + 1
            if head[-1] == b"missing":
                continue
            size = int(head[2])
            out[head[0].decode("ascii")] = raw[pos:pos + size]
            pos += size + 1
        return out

    # -- packages ----------------------------------------------------------

    def _listing(self, r: _Repo, path: str) -> dict[str, Any]:
        """The packages at ``path``: that one, or every one below it."""
        path = path.strip("/")
        named = path == RECIPE_FILE  # the top folder's own recipe.yaml, which alone may be one of several
        if path == RECIPE_FILE or path.endswith("/" + RECIPE_FILE):
            path = path[: -len(RECIPE_FILE)].rstrip("/")
        under = path + "/" if path else ""
        found = [(blob, p) for mode, blob, p in r.files if mode.startswith("100") and PurePosixPath(p).name == RECIPE_FILE and p.startswith(under)]
        exact = [(b, p) for b, p in found if p == under + RECIPE_FILE]
        found = (exact or found) if path or named else found
        if path and not any(p == path or p.startswith(under) for _, _, p in r.files):
            raise ExploreError("explore.no_folder", f"{r.repo} has no folder called {path} at {r.ref or r.commit[:10]}.")
        texts = self._contents(r, [b for b, _ in found[:MAX_PACKAGES]])
        rows = []
        for blob, p in found[:MAX_PACKAGES]:
            row = self._row(p, texts.get(blob))
            if row is not None:
                rows.append(row)
        rows.sort(key=lambda row: (row["id"], -row["version"] if isinstance(row["version"], int) else 0, row["path"]))
        if not rows:
            raise ExploreError("explore.empty", f"No Baton recipe was found in {path or r.repo}. A recipe is a folder with a recipe.yaml in it.")
        return {"repo": r.repo, "ref": r.ref, "commit": r.commit, "packages": rows, "more": max(0, len(found) - MAX_PACKAGES)}

    @staticmethod
    def _row(p: str, text: bytes | None) -> dict[str, Any] | None:
        """One package's line in the picker; None when the file is some other program's ``recipe.yaml``."""
        path = p[: -len(RECIPE_FILE)].rstrip("/")
        row: dict[str, Any] = {"path": path, "id": PurePosixPath(path).name or "recipe", "version": None, "description": ""}
        try:
            raw = data.parse_yaml((text or b"").decode("utf-8"))
        except (data.YamlError, UnicodeDecodeError):  # expected: the row says it cannot be read
            return {**row, "problem": "Its recipe.yaml cannot be read."}
        if not isinstance(raw, dict) or not str(raw.get("format", "")).startswith("baton-recipe/"):
            return None
        return {**row, "id": str(raw.get("id") or row["id"]), "version": raw.get("version"), "description": str(raw.get("description") or "")}

    def package(self, repo: str, commit: str, path: str) -> tuple[Path, tuple[str, ...], dict[str, Any]]:
        """The local copy of one package, the links left out of it, and how to name where it came from."""
        with self._lock:
            r = self._repos.get((repo, commit))
            if r is None:
                raise ExploreError("explore.not_open", "That version has not been fetched from GitHub since the page started.")
            if path not in r.packages:
                r.packages[path] = self._copy(r, path)
            root, links = r.packages[path]
            at = f"{r.ref} ({commit[:10]})" if r.ref else commit[:10]
            return root, links, {"kind": "github", "repo": repo, "path": path, "commit": commit, "ref": r.ref,
                                 "label": f"github.com/{repo}" + (f", folder {path}" if path else "") + f", at {at}"}

    def _copy(self, r: _Repo, path: str) -> tuple[Path, tuple[str, ...]]:
        under = path + "/" if path else ""
        mine = [(mode, blob, p[len(under):]) for mode, blob, p in r.files if p.startswith(under)]
        if not any(p == RECIPE_FILE and mode.startswith("100") for mode, _, p in mine):
            raise ExploreError("explore.no_recipe", f"{r.repo} has no recipe in {path or 'its top folder'}.")
        if len(mine) > MAX_FILES:
            raise ExploreError("explore.too_large", f"That recipe's folder holds {len(mine):,} files, more than the explorer opens ({MAX_FILES:,}).")
        plain = [(blob, p) for mode, blob, p in mine if mode.startswith("100") and _safe(p)]
        links = tuple(sorted(p.encode("utf-8", "replace").decode() for mode, _, p in mine if not mode.startswith("100")))
        contents = self._contents(r, [b for b, _ in plain])
        root = Path(tempfile.mkdtemp(prefix="package-", dir=r.folder))
        for blob, p in plain:
            if blob not in contents:
                continue
            to = root / p
            to.parent.mkdir(parents=True, exist_ok=True)
            try:
                with open(to, "xb") as f:
                    f.write(contents[blob])
            except FileExistsError:  # expected: two names this computer's disk cannot tell apart: the first is kept
                continue
        return root, links

    def clear(self) -> None:
        with self._lock:
            root, self._root, self._repos = self._root, None, {}
        if root is not None:
            shutil.rmtree(root, ignore_errors=True)
            forget(root)


def _safe(p: str) -> bool:
    """A path that stays inside the package. Git refuses to make any other, but a hostile repository need not use git."""
    try:
        p.encode("utf-8")
    except UnicodeEncodeError:  # expected: a name that is not text is left out
        return False
    return "\\" not in p and all(part not in ("", ".", "..") and part.lower() != ".git" for part in p.split("/"))
