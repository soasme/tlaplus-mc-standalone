import io
import shutil
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mc
import registry


def build(url: str, digest: str, version: str = "1") -> dict:
    return {"checker": "c", "version": version, "target": "t", "url": url, "sha256": digest}


def test_add_keeps_every_build() -> None:
    artifacts = [build("r1", "a")]
    # The same bytes in a later release, then other bytes of the same version.
    registry.add(artifacts, [build("r2", "a"), build("r3", "b")])
    assert artifacts == [build("r1", "a"), build("r3", "b")]


def test_changes() -> None:
    old = [build("r1", "a")]
    assert registry.changes(old, [*old, build("r3", "b")]) == []
    assert registry.changes(old, []) == ["changed or removed: r1"]
    assert registry.changes(old, [build("r1", "b")]) == ["changed or removed: r1"]
    assert registry.changes(old, [*old, build("r1", "b", "2")]) == ["two SHA-256 for r1"]


def test_hosted() -> None:
    index = {"artifacts": [build("u", "a") | {"alias_of": "0"}]}
    (entry,) = registry.hosted(index, {"c": {"commit": "f", "run": ["{module}"]}})
    assert entry == build("u", "a") | {
        "commit": "f",
        "format": "tar.gz",
        "path": "c/bin/c",
        "run": ["{module}"],
    }


def archive(path: Path, *names: str) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for name in names:
            tar.addfile(tarfile.TarInfo(name), io.BytesIO())
    return path


def test_member(tmp_path: Path) -> None:
    found = archive(tmp_path / "a.tar.gz", "c-1/c", "c-1/lib/c", "c-1/README")
    assert registry.member(found, "c") == "c-1/c"
    assert registry.member(archive(tmp_path / "b.tar.gz", "./c"), "c") == "c"
    with pytest.raises(SystemExit, match="no single d"):
        registry.member(found, "d")


def test_upstream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    binary = tmp_path / "c-linux"
    binary.write_bytes(b"program")
    monkeypatch.setattr(mc, "pin", lambda checker_id: "f")
    monkeypatch.setattr(mc, "download", lambda url, directory: Path(shutil.copy(binary, directory)))
    fetched = {"url": "https://u/{tag}", "sha256": mc.sha256(binary), "program": "."}
    checker = {
        "tag": "v*",
        "version": "v2",
        "run": [],
        # A target with no program needs a recipe: it is only hosted.
        "download": {"linux-x86_64": fetched, "macos-arm64": fetched | {"program": ""}},
    }
    (entry,) = registry.upstream("c", checker, set())
    assert (entry["version"], entry["format"], entry["path"]) == ("2", "binary", "")
    assert registry.upstream("c", checker, {"https://u/v2"}) == []
    fetched["sha256"] = "0" * 64
    with pytest.raises(SystemExit, match="not 000"):
        registry.upstream("c", checker, set())
