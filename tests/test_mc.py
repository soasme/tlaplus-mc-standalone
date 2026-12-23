import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mc


def commit(repo: Path, message: str) -> None:
    mc.git(
        repo,
        "-c",
        "user.name=t",
        "-c",
        "user.email=t@t",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        message,
    )


def test_version(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", tmp_path], check=True)
    commit(tmp_path, "one")
    assert mc.version(tmp_path, "v*").split("-g")[0].isdigit()
    mc.git(tmp_path, "tag", "v1.2.3")
    mc.git(tmp_path, "tag", "rolling")
    assert mc.version(tmp_path, "v*") == "1.2.3"
    commit(tmp_path, "two")
    assert mc.version(tmp_path, "v*").startswith("1.2.3-1-g")


def test_changed_checkers() -> None:
    known = ["tlc", "tlx"]
    assert mc.changed_checkers(["upstream/tlx", "README.md"], known) == ["tlx"]
    assert mc.changed_checkers(["recipes/tlc.sh"], known) == ["tlc"]
    assert mc.changed_checkers(["README.md"], known) == []
    assert mc.changed_checkers(["scripts/mc.py"], known) == known


def test_manifest() -> None:
    for checker_id, checker in mc.manifest().items():
        assert (mc.ROOT / "recipes" / f"{checker_id}.sh").is_file()
        assert set(checker["targets"]) <= set(mc.RUNNERS)
        assert set(checker["smoke"]) == {"pass", "violation"}
    gitmodules = (mc.ROOT / ".gitmodules").read_text()
    assert gitmodules.count("[submodule ") == len(mc.manifest())


def test_index(tmp_path: Path) -> None:
    info = {"checker": "manyan", "version": "0.34.0", "target": "linux-x86_64", "commit": "abc"}
    (tmp_path / "manyan-0.34.0-linux-x86_64.json").write_text(json.dumps(info))
    (tmp_path / "manyan-0.34.0-linux-x86_64.tar.gz").write_bytes(b"x")
    mc.index("20260101", tmp_path, "o/r")
    artifact = json.loads((tmp_path / "index.json").read_text())["artifacts"][0]
    assert artifact["url"] == (
        "https://github.com/o/r/releases/download/20260101/manyan-0.34.0-linux-x86_64.tar.gz"
    )
    assert artifact["sha256"] in (tmp_path / "SHA256SUMS").read_text()
    assert json.loads((tmp_path / "manifest.json").read_text())["manyan"]["version"] == "0.34.0"
    assert not (tmp_path / "manyan-0.34.0-linux-x86_64.json").exists()


def test_foreign_libraries(tmp_path: Path) -> None:
    script = tmp_path / "launcher"
    script.write_text("#!/bin/sh\n")
    assert mc.foreign_libraries(script) == []
    assert mc.foreign_libraries(Path("/bin/sh")) == []
    assert mc.LINUX_LIBRARIES.match("libstdc++.so.6")
    assert not mc.LINUX_LIBRARIES.match("libssl.so.3")
    assert not mc.LINUX_LIBRARIES.match("libcrypto.so.3")


def test_checker_table_is_current() -> None:
    page = (mc.ROOT / "docs" / "checkers.md").read_text()
    assert mc.table(page) == page, "run: uv run scripts/mc.py table"
