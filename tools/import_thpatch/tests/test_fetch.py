import json
import pathlib
import zlib
from unittest.mock import patch

import pytest

from import_thpatch.fetch import ROOT_SERVER, Fetcher, Mirror, Missing, wanted


class FakeFetcher(Fetcher):
    """Serves the files of a dict by URL and counts the requests."""

    def __init__(self, files: dict[str, bytes]) -> None:
        super().__init__()
        self.files = files
        self.urls: list[str] = []

    def get(self, url: str) -> bytes:
        self.urls.append(url)
        if url not in self.files:
            raise Missing(f"{url}: HTTP 404")
        return self.files[url]


def serve(patches: dict[str, dict[str, bytes]], dependencies: dict[str, list[str]]) -> dict[str, bytes]:
    """Returns thpatch's server files for patches, each a dict of its files."""
    repo = {"id": "thpatch", "servers": [ROOT_SERVER], "patches": {name: name for name in patches}}
    files = {ROOT_SERVER + "repo.js": json.dumps(repo).encode()}
    for name, contents in patches.items():
        patch_js = json.dumps({"id": name, "dependencies": dependencies.get(name, [])}).encode()
        listed = {"patch.js": zlib.crc32(patch_js), **{path: zlib.crc32(data) for path, data in contents.items()}}
        base = f"{ROOT_SERVER}{name}/"
        files[base + "patch.js"] = patch_js
        files[base + "files.js"] = json.dumps(listed).encode()
        files.update({base + path: data for path, data in contents.items()})
    return files


def test_only_the_known_games_folders_are_kept() -> None:
    assert wanted("patch.js")
    assert wanted("fonts/a.ttf")
    assert wanted("th06/msg1.dat.jdiff")
    assert not wanted("th11/msg1.dat.jdiff")
    assert not wanted("th175/a.png")


def test_a_fetch_mirrors_every_language_and_its_dependencies(tmp_path: pathlib.Path) -> None:
    fetcher = FakeFetcher(
        serve(
            {
                "lang_en": {"th06/a.png": b"en a", "th11/b.png": b"en b"},
                "lang_de": {"th10/c.png": b"de c"},
                "base_tsa": {"th07/d.js": b"d"},
                "other": {"e.js": b"e"},
            },
            {"lang_en": ["base_tsa"], "lang_de": ["lang_en"]},
        )
    )
    mirror = Mirror(tmp_path, fetcher, None)
    with patch("import_thpatch.fetch.datetime") as clock:
        clock.datetime.now.return_value.date.return_value.isoformat.return_value = "2026-12-27"
        mirror.run()
    held = sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file())
    assert held == [
        "source.txt",
        "thpatch/base_tsa/files.js",
        "thpatch/base_tsa/patch.js",
        "thpatch/base_tsa/th07/d.js",
        "thpatch/lang_de/files.js",
        "thpatch/lang_de/patch.js",
        "thpatch/lang_de/th10/c.png",
        "thpatch/lang_en/files.js",
        "thpatch/lang_en/patch.js",
        "thpatch/lang_en/th06/a.png",
        "thpatch/repo.js",
    ]
    assert (tmp_path / "source.txt").read_text() == "2026-12-27\n"


def test_a_fetch_without_changes_downloads_no_file_and_keeps_the_date(tmp_path: pathlib.Path) -> None:
    files = serve({"lang_en": {"th06/a.png": b"en a"}}, {})
    Mirror(tmp_path, FakeFetcher(files), None).run()
    (tmp_path / "source.txt").write_text("2026-01-01\n")
    fetcher = FakeFetcher(files)
    mirror = Mirror(tmp_path, fetcher, None)
    mirror.run()
    assert not [url for url in fetcher.urls if url.endswith(".png")]
    assert mirror.added + mirror.changed + mirror.deleted == 0
    assert (tmp_path / "source.txt").read_text() == "2026-01-01\n"


def test_a_fetch_deletes_what_files_js_no_longer_lists(tmp_path: pathlib.Path) -> None:
    Mirror(tmp_path, FakeFetcher(serve({"lang_en": {"th06/a.png": b"a", "th06/b.png": b"b"}}, {})), None).run()
    mirror = Mirror(tmp_path, FakeFetcher(serve({"lang_en": {"th06/a.png": b"a"}}, {})), None)
    mirror.run()
    assert mirror.deleted == 1
    assert not (tmp_path / "thpatch/lang_en/th06/b.png").exists()
    assert (tmp_path / "thpatch/lang_en/th06/a.png").read_bytes() == b"a"


def test_a_broken_language_is_skipped_unless_named(tmp_path: pathlib.Path) -> None:
    files = serve({"lang_en": {"th06/a.png": b"a"}, "lang_xx": {}}, {})
    del files[f"{ROOT_SERVER}lang_xx/files.js"]
    mirror = Mirror(tmp_path, FakeFetcher(files), None)
    mirror.run()
    assert sorted(mirror.patches) == ["thpatch/lang_en"]
    named = Mirror(tmp_path / "named", FakeFetcher(files), ["xx"])
    with pytest.raises(RuntimeError, match="lang_xx/files.js"):
        named.run()


def test_a_dependency_in_no_repository_is_skipped(tmp_path: pathlib.Path) -> None:
    files = serve({"lang_sr": {"th06/a.png": b"a"}}, {"lang_sr": ["nmglc/twenty_four_hour_clock"]})
    mirror = Mirror(tmp_path, FakeFetcher(files), None)
    mirror.run()
    assert sorted(mirror.patches) == ["thpatch/lang_sr"]


def test_a_dependency_is_not_skipped_while_a_neighbor_is_unreached(tmp_path: pathlib.Path) -> None:
    files = serve({"lang_en": {"th06/a.png": b"a"}}, {"lang_en": ["nmlgc/base_tsa"]})
    repo = json.loads(files[ROOT_SERVER + "repo.js"])
    files[ROOT_SERVER + "repo.js"] = json.dumps({**repo, "neighbors": ["https://nmlgc.example/"]}).encode()
    with pytest.raises(RuntimeError, match="a neighbor did not answer"):
        Mirror(tmp_path, FakeFetcher(files), None).run()


def test_a_dependency_that_is_gone_upstream_is_skipped(tmp_path: pathlib.Path) -> None:
    files = serve({"lang_zh-hans": {"th06/a.png": b"a"}}, {"lang_zh-hans": ["base_gone"]})
    mirror = Mirror(tmp_path, FakeFetcher(files), None)
    mirror.run()
    assert sorted(mirror.patches) == ["thpatch/lang_zh-hans"]


def test_a_file_served_unlike_files_js_is_asked_for_past_the_cache(tmp_path: pathlib.Path) -> None:
    files = serve({"lang_en": {"th07/msg7.dat.jdiff": b"new"}}, {})
    url = f"{ROOT_SERVER}lang_en/th07/msg7.dat.jdiff"
    files[f"{url}?crc={zlib.crc32(b'new')}"] = b"new"
    files[url] = b"old"
    Mirror(tmp_path, FakeFetcher(files), None).run()
    assert (tmp_path / "thpatch/lang_en/th07/msg7.dat.jdiff").read_bytes() == b"new"


def test_a_file_thpatch_keeps_serving_unlike_files_js_is_kept_as_it_was(tmp_path: pathlib.Path) -> None:
    Mirror(tmp_path, FakeFetcher(serve({"lang_en": {"th07/msg7.dat.jdiff": b"old"}}, {})), None).run()
    files = serve({"lang_en": {"th07/msg7.dat.jdiff": b"new"}}, {})
    url = f"{ROOT_SERVER}lang_en/th07/msg7.dat.jdiff"
    files[url] = files[f"{url}?crc={zlib.crc32(b'new')}"] = b"old"
    mirror = Mirror(tmp_path, FakeFetcher(files), None)
    mirror.run()
    assert mirror.stale == 1
    assert (tmp_path / "thpatch/lang_en/th07/msg7.dat.jdiff").read_bytes() == b"old"


def test_a_patch_js_served_unlike_files_js_is_asked_for_past_the_cache(tmp_path: pathlib.Path) -> None:
    files = serve({"lang_uk": {"th06/a.png": b"a"}}, {})
    url = f"{ROOT_SERVER}lang_uk/patch.js"
    expected = json.loads(files[f"{ROOT_SERVER}lang_uk/files.js"])["patch.js"]
    files[f"{url}?crc={expected}"] = files[url]
    files[url] = json.dumps({"id": "lang_uk", "dependencies": ["older"]}).encode()
    mirror = Mirror(tmp_path, FakeFetcher(files), None)
    mirror.run()
    assert sorted(mirror.patches) == ["thpatch/lang_uk"]
