"""Updates a mirror of thpatch's lang_* patches for the games of GAMES.

    fetch-thpatch MIRROR [--lang CODE ...]

Downloads thpatch/lang_<code> for every language that thpatch lists, or
for the --lang codes, and the patches that they depend on, into MIRROR in
the layout of a thcrap server: <repo>/repo.js, <repo>/<patch>/patch.js,
files.js and the files, kept as served. Of a patch's game folders, only
those of the games that import-thpatch knows are kept. A repository is
found by its id through the neighbors of the repositories already found.

Files whose local CRC-32 matches files.js are not downloaded again. Files
that files.js marks as deleted, or no longer lists, are deleted, and so
are the patches and repositories that are no longer needed. Requests go
one at a time, and failed ones are retried with backoff.

MIRROR/source.txt holds the UTC date of the last run that changed the
mirror, the source that import-thpatch and publish name.
"""

import argparse
import datetime
import http.client
import json
import re
import sys
import time
import zlib
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urljoin, urlsplit

from import_thpatch.games import GAMES

ROOT_SERVER = "https://srv.thpatch.net/"
USER_AGENT = "opentouhou-patches (https://github.com/Cirno-Labs/opentouhou-patches)"
META = {"patch.js", "files.js"}
RETRIES = 6
SOURCE = "source.txt"
GAME_FOLDER = re.compile(r"th\d+$")

# A repository's server, its repo.js as served, and the parsed repo.js.
Repo = tuple[str, bytes, dict]


class Missing(RuntimeError):
    """What was asked for is not upstream: an HTTP 404, or a repository
    that none of thpatch's neighbors has."""


class Fetcher:
    """Sends GET requests one at a time over one kept-alive connection."""

    def __init__(self) -> None:
        self.conn: http.client.HTTPSConnection | None = None
        self.host = ""
        self.requests = 0
        self.bytes = 0

    def _connect(self, host: str) -> http.client.HTTPSConnection:
        if self.conn is None or self.host != host:
            if self.conn is not None:
                self.conn.close()
            self.conn = http.client.HTTPSConnection(host, timeout=60)
            self.host = host
        return self.conn

    def _reset(self) -> None:
        if self.conn is not None:
            self.conn.close()
        self.conn = None

    def get(self, url: str) -> bytes:
        for _ in range(5):
            status, location, body = self._get_once(url)
            if status in (301, 302, 303, 307, 308) and location:
                url = urljoin(url, location)
                continue
            if status == 404:
                raise Missing(f"{url}: HTTP 404")
            if status != 200:
                raise RuntimeError(f"{url}: HTTP {status}")
            return body
        raise RuntimeError(f"{url}: too many redirects")

    def _get_once(self, url: str) -> tuple[int, str, bytes]:
        parts = urlsplit(url)
        if parts.scheme != "https":
            raise RuntimeError(f"{url}: not an https URL")
        target = parts.path + (f"?{parts.query}" if parts.query else "")
        error = ""
        for attempt in range(RETRIES):
            delay = 2.0**attempt
            try:
                conn = self._connect(parts.netloc)
                conn.request("GET", target, headers={"User-Agent": USER_AGENT})
                response = conn.getresponse()
                body = response.read()
                self.requests += 1
                closing = response.getheader("Connection", "").lower() == "close"
                if response.status == 429 or response.status >= 500:
                    retry_after = response.getheader("Retry-After", "")
                    if retry_after.isdigit():
                        delay = max(delay, float(retry_after))
                    error = f"HTTP {response.status}"
                    if closing:
                        self._reset()
                else:
                    self.bytes += len(body)
                    if closing:
                        self._reset()
                    return response.status, response.getheader("Location", ""), body
            except (OSError, http.client.HTTPException) as exc:
                self._reset()
                error = str(exc) or type(exc).__name__
            if attempt + 1 < RETRIES:
                print(f"retrying {url} in {delay:.0f} s: {error}", file=sys.stderr)
                time.sleep(delay)
        raise RuntimeError(f"{url}: {error}")


def safe_path(path: str) -> str:
    parts = PurePosixPath(path).parts
    if not parts or path.startswith("/") or any(p in ("", ".", "..") for p in parts):
        raise RuntimeError(f"unsafe path in files.js: {path!r}")
    return path


def with_slash(url: str) -> str:
    return url if url.endswith("/") else url + "/"


def wanted(path: str) -> bool:
    """Tells whether a patch's file is kept: a root file, one outside any
    game folder, or one of a game that import-thpatch knows."""
    first = path.split("/", 1)[0]
    return "/" not in path or not GAME_FOLDER.match(first) or first in GAMES


class Mirror:
    def __init__(self, out: Path, fetcher: Fetcher, langs: list[str] | None) -> None:
        self.out = out
        self.fetcher = fetcher
        self.langs = langs
        self.repos: dict[str, Repo] = {}
        self.pending: list[str] = [ROOT_SERVER]
        self.seen_servers: set[str] = set()
        # Whether a neighbor failed to answer, so that a repository may
        # exist that the mirror has not seen.
        self.unreached = False
        # The patches by "<repo>/<patch>": patch.js as served, and the
        # files of files.js that are kept, with their CRC-32s.
        self.patches: dict[str, tuple[bytes, dict[str, int | None]]] = {}
        self.added = self.changed = self.deleted = 0
        # The files kept as they were, which thpatch served unlike files.js.
        self.stale = 0
        self.skipped: set[str] = set()

    def _fetch_repo(self, server: str) -> None:
        server = with_slash(server)
        if server in self.seen_servers:
            return
        self.seen_servers.add(server)
        try:
            raw = self.fetcher.get(server + "repo.js")
            data = json.loads(raw)
        except (RuntimeError, ValueError) as exc:
            print(f"skipping neighbor {server}: {exc}", file=sys.stderr)
            self.unreached = True
            return
        repo_id = data.get("id")
        if not isinstance(repo_id, str) or repo_id in self.repos:
            return
        servers = [with_slash(s) for s in data.get("servers") or [server]]
        self.seen_servers.update(servers)
        self.repos[repo_id] = (servers[0], raw, data)
        self.pending.extend(data.get("neighbors") or [])

    def repo(self, repo_id: str) -> Repo:
        """Finds a repository by id, fetching neighbors in order until found."""
        while repo_id not in self.repos:
            if not self.pending:
                if self.unreached:
                    raise RuntimeError(f"repository {repo_id} not found, and a neighbor did not answer")
                raise Missing(f"repository {repo_id} not found")
            self._fetch_repo(self.pending.pop(0))
        return self.repos[repo_id]

    def roots(self) -> list[str]:
        """Returns the lang_* patches to mirror."""
        if self.langs is not None:
            return [f"thpatch/lang_{code}" for code in self.langs]
        listed = self.repo("thpatch")[2].get("patches") or {}
        return [f"thpatch/{p}" for p in sorted(listed) if p.startswith("lang_")]

    def collect(self) -> None:
        queue = self.roots()
        roots = set(queue)
        while queue:
            name = queue.pop(0)
            if name in self.patches:
                continue
            repo_id, patch = name.split("/", 1)
            try:
                base = f"{self.repo(repo_id)[0]}{quote(patch)}/"
                patch_raw = self.fetcher.get(base + "patch.js")
                files_raw = self.fetcher.get(base + "files.js")
                files = json.loads(files_raw)
                expected = files.get("patch.js")
                if expected is not None and zlib.crc32(patch_raw) != expected:
                    # As with the files below: past the cache, or as served.
                    patch_raw = self.fetcher.get(f"{base}patch.js?crc={expected}")
                    if zlib.crc32(patch_raw) != expected:
                        print(f"{name}/patch.js: thpatch serves it unlike files.js", file=sys.stderr)
                patch_data = json.loads(patch_raw)
            except Missing as exc:
                # Some patches name a dependency that is not upstream,
                # which thcrap skips too; the importer leaves it out. Only
                # a language asked for by name must be there.
                if self.langs is None or name not in roots:
                    if name not in self.skipped:
                        self.skipped.add(name)
                        print(f"skipping {name}: {exc}", file=sys.stderr)
                    continue
                raise
            except (RuntimeError, ValueError) as exc:
                # A listed language may be broken upstream; a root that
                # was asked for by name, or a dependency, may not.
                if self.langs is None and name in roots:
                    print(f"skipping {name}: {exc}", file=sys.stderr)
                    continue
                raise
            kept = {path: crc for path, crc in files.items() if wanted(path)}
            self.patches[name] = (patch_raw, kept)
            self.store(f"{name}/patch.js", patch_raw)
            self.store(f"{name}/files.js", files_raw)
            for dep in patch_data.get("dependencies") or []:
                queue.append(dep if "/" in dep else f"{repo_id}/{dep}")

    def store(self, rel: str, data: bytes) -> None:
        target = self.out / rel
        if target.is_file():
            if target.read_bytes() == data:
                return
            self.changed += 1
        else:
            self.added += 1
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def download(self) -> None:
        for name, (patch_raw, files) in self.patches.items():
            repo_id, patch = name.split("/", 1)
            base = f"{self.repo(repo_id)[0]}{quote(patch)}/"
            for path, crc in sorted(files.items()):
                path = safe_path(path)
                if path in META or crc is None:
                    continue
                target = self.out / name / path
                if target.is_file() and zlib.crc32(target.read_bytes()) == crc:
                    continue
                url = base + quote(path)
                data = self.fetcher.get(url)
                if zlib.crc32(data) != crc:
                    # thpatch's cache may hold a file and files.js from
                    # different times; the query asks past it.
                    data = self.fetcher.get(f"{url}?crc={crc}")
                if zlib.crc32(data) != crc:
                    # A later run takes it, once thpatch serves it as listed.
                    print(f"keeping {name}/{path}: thpatch serves it unlike files.js", file=sys.stderr)
                    self.stale += 1
                    continue
                self.store(f"{name}/{path}", data)

    def prune(self) -> None:
        """Deletes what files.js no longer lists, and unneeded patches and repos."""
        keep = {f"{repo_id}/repo.js" for repo_id in self.wanted_repos()}
        for name, (_, files) in self.patches.items():
            keep.update(f"{name}/{p}" for p, crc in files.items() if crc is not None)
            keep.update(f"{name}/{p}" for p in META)
        for repo_dir in sorted(p.parent for p in self.out.glob("*/repo.js")):
            for target in sorted(repo_dir.rglob("*"), reverse=True):
                rel = target.relative_to(self.out).as_posix()
                if target.is_dir():
                    if not any(target.iterdir()):
                        target.rmdir()
                elif rel not in keep:
                    target.unlink()
                    self.deleted += 1
            if repo_dir.is_dir() and not any(repo_dir.iterdir()):
                repo_dir.rmdir()

    def wanted_repos(self) -> list[str]:
        return sorted(dict.fromkeys(name.split("/", 1)[0] for name in self.patches))

    def run(self) -> None:
        self.collect()
        for repo_id in self.wanted_repos():
            self.store(f"{repo_id}/repo.js", self.repo(repo_id)[1])
        self.download()
        self.prune()
        stamp = self.out / SOURCE
        if self.added + self.changed + self.deleted > 0 or not stamp.is_file():
            stamp.write_text(datetime.datetime.now(datetime.UTC).date().isoformat() + "\n")

    def summary(self) -> str:
        return (
            f"{len(self.patches)} patches. Files: {self.added} added, {self.changed} changed, "
            f"{self.deleted} deleted, {self.stale} kept as they were. Downloaded {self.fetcher.bytes} bytes in {self.fetcher.requests} requests."
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mirror", type=Path)
    parser.add_argument("--lang", action="append", help="a thpatch language code, such as en; every one by default")
    args = parser.parse_args(argv)
    mirror = Mirror(args.mirror, Fetcher(), args.lang)
    try:
        mirror.run()
    except RuntimeError as exc:
        sys.exit(f"fetch-thpatch: {exc}")
    print(mirror.summary())


if __name__ == "__main__":
    main()
