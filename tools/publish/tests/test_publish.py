"""Publishes into a data dir through the real receiver, which lives in the
infra repository and which PATCHES_RECEIVE names."""

import hashlib
import io
import os
import pathlib
import subprocess
import sys
import tarfile
from unittest import mock

import pytest

from publish.__main__ import main, publish, write_bundle
from publish.files import PatchError, read_patches
from publish.target import ReceiverError, Target, default_receiver
from publish.versions import plan_patch

if not os.environ.get("PATCHES_RECEIVE"):
    pytest.skip("PATCHES_RECEIVE names no receiver", allow_module_level=True)
RECEIVE = default_receiver()


def write_tree(root: pathlib.Path, files: dict[str, str]) -> None:
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)


@pytest.fixture
def src(tmp_path: pathlib.Path) -> pathlib.Path:
    root = tmp_path / "src"
    write_tree(
        root,
        {
            "en/patch.ini": "title = English\nversion = 1\nlanguage = en\nneeds = latin\ngames = th06 th07\n",
            "en/credits.txt": "credits",
            "en/th06/strings.toml": "six",
            "en/th07/strings.toml": "seven",
            "latin/patch.ini": "title = Latin\ngames = th07\n",
            "latin/th07/layout.toml": "latin = true",
        },
    )
    return root


def run(
    src: pathlib.Path, data: pathlib.Path, source: str, date: str = "2026-12-27", remove: tuple[str, ...] = ()
) -> list[str]:
    return publish(src, source, Target(str(data)), date, list(remove), dry_run=False)


def store_lines(data: pathlib.Path, name: str) -> list[str]:
    return (data / "store" / name).read_text().splitlines()


def test_a_second_publish_sends_only_what_changed(src: pathlib.Path, tmp_path: pathlib.Path) -> None:
    data = tmp_path / "data"
    first = run(src, data, "src1")
    assert first == [
        "en th06 0 -> 1 +2 ~0 -0",
        "en th07 0 -> 1 +2 ~0 -0",
        "latin th07 0 -> 1 +1 ~0 -0",
        "published src1: 4 new objects, 0 already stored, 3 new versions",
    ]
    (src / "en/th06/strings.toml").write_text("six, fixed")
    second = run(src, data, "src2", "2026-12-28")
    assert second == [
        "en th06 1 -> 2 +0 ~1 -0",
        "published src2: 1 new objects, 0 already stored, 1 new versions",
    ]
    versions = store_lines(data, "en/versions.txt")
    assert len(versions) == 4 and versions[0].startswith("# ")
    assert versions[3].startswith("th06 2 2026-12-28 ") and versions[3].endswith(" +0 ~1 -0 src2")
    files_txt = (data / "store/en/files.txt").read_bytes()
    assert {path.name for path in (data / "store/en/v").iterdir()} == {
        line.split(" ")[4] + ".txt" for line in versions[1:]
    }
    for line in files_txt.decode().splitlines():
        sha256, size, _ = line.split(" ", 2)
        assert (data / "store/objects" / sha256[:2] / sha256).stat().st_size == int(size)
    assert store_lines(data, "patches.ini")[0] == "[en]"
    assert (data / "store/en/patch.ini").read_text().startswith("title = English\n")
    assert run(src, data, "src3") == ["nothing changed"]
    assert not list((data / "tmp").iterdir())


def test_a_publish_keeps_the_other_patches(src: pathlib.Path, tmp_path: pathlib.Path) -> None:
    data = tmp_path / "data"
    run(src, data, "src1")
    (src / "latin/patch.ini").unlink()
    (src / "en/credits.txt").write_text("more credits")
    assert run(src, data, "src2") == [
        "en th06 1 -> 2 +0 ~1 -0",
        "en th07 1 -> 2 +0 ~1 -0",
        "published src2: 1 new objects, 0 already stored, 2 new versions",
    ]
    assert store_lines(data, "patches.ini")[-3:] == ["[latin]", "title = Latin", "games = th07"]


def test_an_unlisted_patch_is_stored_but_not_named(src: pathlib.Path, tmp_path: pathlib.Path) -> None:
    data = tmp_path / "data"
    name = "thcrap.thpatch.lang_en"
    write_tree(src, {f"{name}/patch.ini": "title = lang_en\ngames = th06\nlisted = no\n", f"{name}/patch.js": "{}"})
    run(src, data, "src1")
    assert f"[{name}]" not in store_lines(data, "patches.ini")
    files_txt = (data / "store" / name / "files.txt").read_bytes()
    assert (data / "store" / name / "v" / f"{hashlib.sha256(files_txt).hexdigest()}.txt").read_bytes() == files_txt


def test_the_receiver_refuses_a_listed_patch_left_out(
    src: pathlib.Path, tmp_path: pathlib.Path, capfd: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    with mock.patch("publish.__main__.index_ini", return_value=b"[latin]\ntitle = Latin\n"):
        with pytest.raises(ReceiverError):
            run(src, data, "src1")
    assert "leaves out en, whose patch.ini does not say listed = no" in capfd.readouterr().err
    assert not (data / "store" / "patches.ini").exists()


def test_a_removed_patch_keeps_its_history(src: pathlib.Path, tmp_path: pathlib.Path) -> None:
    data = tmp_path / "data"
    run(src, data, "src1")
    (src / "latin/patch.ini").unlink()
    assert run(src, data, "src2", remove=("latin",)) == [
        "latin leaves patches.ini",
        "published src2: 0 new objects, 0 already stored, 0 new versions",
    ]
    assert "[latin]" not in store_lines(data, "patches.ini")
    assert len(store_lines(data, "latin/versions.txt")) == 2
    with pytest.raises(PatchError, match="not in the server"):
        run(src, data, "src3", remove=("latin",))


def test_a_dry_run_sends_nothing(src: pathlib.Path, tmp_path: pathlib.Path, capsys: pytest.CaptureFixture[str]) -> None:
    data = tmp_path / "data"
    main([str(src), "--source", "src1", "--to", str(data), "--dry-run", "--date", "2026-12-27"])
    assert capsys.readouterr().out.splitlines()[0] == "en th06 0 -> 1 +2 ~0 -0"
    assert not (data / "store").exists()


def test_the_receiver_refuses_a_wrong_hash(src: pathlib.Path, tmp_path: pathlib.Path) -> None:
    data = tmp_path / "data"
    patches = read_patches(src)
    plans = [plan_patch(patch, "", [], "2026-12-27", "src1") for patch in patches]
    wrong = {patches[0].files[0].sha256: src / "en/th07/strings.toml"}
    with pytest.raises(ReceiverError):
        Target(str(data)).publish("src1", lambda out: write_bundle(out, wrong, plans, b"[en]\n[latin]\n"))
    assert not (data / "store").exists()


def test_the_receiver_refuses_a_rewritten_history(src: pathlib.Path, tmp_path: pathlib.Path) -> None:
    data = tmp_path / "data"
    run(src, data, "src1")
    patches = read_patches(src)
    plans = [plan_patch(patch, "", [], "2026-12-28", "src2") for patch in patches]
    with pytest.raises(ReceiverError):
        Target(str(data)).publish("src2", lambda out: write_bundle(out, {}, plans, b"[en]\n[latin]\n"))
    assert len(store_lines(data, "en/versions.txt")) == 3


def legacy(data: pathlib.Path, tree: pathlib.Path, commit: str) -> subprocess.CompletedProcess[bytes]:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        tar.add(tree, arcname=".")
    env = {**os.environ, "PATCHES_DATA": str(data), "SSH_ORIGINAL_COMMAND": f"legacy {commit}"}
    return subprocess.run(
        [sys.executable, "-I", str(RECEIVE)], input=buffer.getvalue(), env=env, capture_output=True, check=False
    )


def test_legacy_swaps_the_tree(tmp_path: pathlib.Path) -> None:
    data = tmp_path / "data"
    write_tree(tmp_path / "build", {"repo.js": "{}", "lang_en/files.js": "1"})
    assert legacy(data, tmp_path / "build", "abc1234").returncode == 0
    first = (data / "legacy").resolve()
    (tmp_path / "build/lang_en/files.js").write_text("2")
    assert legacy(data, tmp_path / "build", "def5678").returncode == 0
    assert (data / "legacy/lang_en/files.js").read_text() == "2"
    assert not first.exists()
    assert legacy(data, tmp_path / "build", "not a commit").returncode != 0


def test_a_key_runs_only_its_commands(tmp_path: pathlib.Path) -> None:
    env = {**os.environ, "PATCHES_DATA": str(tmp_path), "SSH_ORIGINAL_COMMAND": "get"}
    result = subprocess.run([sys.executable, "-I", str(RECEIVE), "legacy"], env=env, capture_output=True, check=False)
    assert result.returncode != 0 and b"the commands are legacy" in result.stderr
