import hashlib
import pathlib

import pytest

from publish.files import File, Patch, PatchError, files_txt
from publish.versions import HEADER, Version, parse_versions, plan_patch


def patch_of(files: dict[str, bytes], games: str = "th06 th07") -> Patch:
    entries = [File(hashlib.sha256(data).hexdigest(), len(data), path) for path, data in sorted(files.items())]
    return Patch("en", pathlib.Path("en"), {"title": "T", "games": games}, b"", entries)


def summary(versions: list[Version]) -> list[tuple[str, int, int, int, int]]:
    return [(v.game, v.n, v.added, v.changed, v.removed) for v in versions]


def test_a_new_patch_gets_version_one_per_game() -> None:
    plan = plan_patch(patch_of({"th06/a": b"a", "th07/b": b"b", "c": b"c"}), "", [], "2026-12-27", "src1")
    assert summary(plan.new) == [("th06", 1, 2, 0, 0), ("th07", 1, 2, 0, 0)]
    text = plan.versions_txt.decode()
    assert text.startswith(HEADER)
    assert parse_versions(text) == plan.new
    assert plan.new[0].files_hash == hashlib.sha256(files_txt(plan.patch.files)).hexdigest()
    assert text.splitlines()[1].startswith("th06 1 2026-12-27 ")
    assert text.splitlines()[1].endswith(" +2 ~0 -0 src1")


def test_an_unchanged_patch_gets_no_version() -> None:
    patch = patch_of({"th06/a": b"a", "th07/b": b"b"})
    first = plan_patch(patch, "", [], "2026-12-27", "src1")
    again = plan_patch(patch, first.versions_txt.decode(), patch.files, "2026-12-28", "src2")
    assert again.new == []
    assert again.versions_txt == first.versions_txt


def test_a_changed_game_gets_the_next_version() -> None:
    old = patch_of({"th06/a": b"a", "th06/gone": b"g", "th07/b": b"b"})
    first = plan_patch(old, "", [], "2026-12-27", "src1")
    new = patch_of({"th06/a": b"A", "th06/new": b"n", "th07/b": b"b"})
    plan = plan_patch(new, first.versions_txt.decode(), old.files, "2026-12-28", "src2")
    assert summary(plan.new) == [("th06", 2, 1, 1, 1)]
    assert plan.old_n == {"th06": 1, "th07": 1}
    assert plan.versions_txt.startswith(first.versions_txt)
    assert len(plan.versions_txt.decode().splitlines()) == 4


def test_a_shared_file_changes_every_game() -> None:
    old = patch_of({"th06/a": b"a", "th07/b": b"b", "credits.txt": b"1"})
    first = plan_patch(old, "", [], "2026-12-27", "src1")
    new = patch_of({"th06/a": b"a", "th07/b": b"b", "credits.txt": b"2"})
    plan = plan_patch(new, first.versions_txt.decode(), old.files, "2026-12-28", "src2")
    assert summary(plan.new) == [("th06", 2, 0, 1, 0), ("th07", 2, 0, 1, 0)]


def test_a_new_game_starts_at_one() -> None:
    old = patch_of({"th06/a": b"a"}, "th06")
    first = plan_patch(old, "", [], "2026-12-27", "src1")
    new = patch_of({"th06/a": b"a", "th08/c": b"c"}, "th06 th08")
    plan = plan_patch(new, first.versions_txt.decode(), old.files, "2026-12-28", "src2")
    assert summary(plan.new) == [("th08", 1, 1, 0, 0)]


def test_a_source_with_a_space_fails() -> None:
    with pytest.raises(PatchError, match="source"):
        plan_patch(patch_of({}), "", [], "2026-12-27", "a b")
