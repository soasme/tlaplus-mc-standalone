import io
import json
import shutil
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import mc
import point

CHECKER = {
    "tag": "v*",
    "upstream": "https://u",
    "run": ["{module}"],
    "download": {"linux-x86_64": {"url": "x/c-{version}-linux.tar.gz", "program": "c"}},
}


def release(tag: str, *assets: str, draft: bool = False) -> dict:
    return {"tag_name": tag, "draft": draft, "assets": [{"name": a} for a in assets]}


def test_files() -> None:
    releases = [
        release("v2.0", "c-2.0-linux.tar.gz", "c-2.0-windows.zip"),
        release("v3.0", "c-3.0-linux.tar.gz", draft=True),
        release("rolling", "c-rolling-linux.tar.gz"),
        release("v1", "tpp-1.0-linux-x86_64.tar.gz"),
        release("v1.0", "tpp-1.0-linux-x86_64.tar.gz"),
    ]
    # Not a draft, a rolling tag or a tag with no second number.
    found = point.files("manyan", CHECKER, releases)
    assert [(f["version"], f["target"], f["program"]) for f in found] == [
        ("2.0", "linux-x86_64", "c"),
        ("1.0", "linux-x86_64", "tpp"),
    ]
    found = point.files("c", CHECKER, releases)
    assert [(f["version"], f["url"]) for f in found] == [
        ("2.0", "https://u/releases/download/v2.0/c-2.0-linux.tar.gz")
    ]


def test_missing() -> None:
    listed = {"checker": "c", "version": "1", "target": "t"}
    new = listed | {"version": "2", "url": "u2"}
    bad = listed | {"version": "3", "url": "u3"}
    assert point.missing([listed | {"url": "u1"}, new, bad], [listed], {"u3": "no"}) == [new]


def test_entry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    archive = tmp_path / "c.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.addfile(tarfile.TarInfo("c-1/c"), io.BytesIO())
    ran = []
    monkeypatch.setattr(mc, "glibc_floor", lambda program: "2.39")
    monkeypatch.setattr(mc, "smoke_program", lambda exe, checker, tmp: ran.append(exe.name))
    item = {"checker": "c", "version": "1", "target": "linux-x86_64", "commit": "f"}
    item |= {"url": "u", "program": "c"}
    entry = point.entry(item, CHECKER, archive)
    assert (entry["path"], entry["glibc"], entry["sha256"]) == ("c-1/c", "2.39", mc.sha256(archive))
    assert ran == ["c"]
    # A macOS file has no glibc; a tag that is gone leaves no commit.
    entry = point.entry(item | {"target": "macos-arm64", "commit": None}, CHECKER, archive)
    assert "glibc" not in entry and "commit" not in entry and ran == ["c", "c"]
    binary = tmp_path / "bin"
    shutil.copy(__file__, binary)
    entry = point.entry(item | {"program": "."}, CHECKER, binary)
    assert (entry["format"], entry["path"]) == ("binary", "")


def test_accept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mc, "manifest", lambda rev=None: {"tlx": CHECKER})
    good: dict = {"checker": "tlx", "version": "1", "target": "linux-x86_64"}
    good |= {"url": "https://u/releases/download/v1/c", "sha256": "a" * 64}
    good |= {"format": "binary", "path": "", "run": []}
    assert point.accept([good], []) == [good]
    assert point.accept([good], [good]) == []
    for wrong in [
        {"url": "https://elsewhere/c"},
        {"checker": "tlc"},
        {"target": "other"},
        {"sha256": "A"},
    ]:
        with pytest.raises(SystemExit):
            point.accept([good | wrong], [])


def test_rejected_files_stay_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mc, "ROOT", tmp_path)
    assert point.rejected() == {}
    (tmp_path / "rejected.json").write_text(json.dumps({"u": "why"}))
    assert point.rejected() == {"u": "why"}
