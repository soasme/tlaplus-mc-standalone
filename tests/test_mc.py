import hashlib
import io
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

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
    old = {"tlc": {}, "tlx": {}}
    assert mc.changed_checkers(["upstream/tlx", "README.md"], old, old) == ["tlx"]
    assert mc.changed_checkers(["recipes/tlc.sh"], old, old) == ["tlc"]
    assert mc.changed_checkers(["README.md"], old, old) == []
    assert mc.changed_checkers([".gitmodules"], old, old) == []
    assert mc.changed_checkers([".gitmodules", "upstream/tlx"], old, old) == ["tlx"]
    assert mc.changed_checkers(["scripts/mc.py"], old, old) == ["tlc", "tlx"]
    new = old | {"tlx": {"version": "v2"}}
    assert mc.changed_checkers(["manifest.json"], old, new) == ["tlx"]


def refs(**tags: str) -> dict[str, str]:
    return {"HEAD": "head"} | {f"refs/tags/{t.replace('_', '.')}": sha for t, sha in tags.items()}


def test_latest_release() -> None:
    checker = {"tag": "v*"}
    found = refs(v1_9_0="a", v1_10_0="b", v1_11_0rc1="c", v1_4_3a="d", rolling="e")
    assert mc.latest(checker, found) == ("v1.10.0", "b")
    assert mc.latest(checker | {"prereleases": True}, found) == ("v1.11.0rc1", "c")
    # An annotated tag points to its peeled commit.
    assert mc.latest(checker, found | {"refs/tags/v1.10.0^{}": "p"}) == ("v1.10.0", "p")
    dates = refs(v2026_12_03_191547="a", v2026_12_16_021107="b")
    assert mc.latest(checker, dates) == ("v2026.12.16.021107", "b")
    scoped = {"refs/tags/tla@0.0.9": "a", "refs/tags/tla@0.0.10": "b"}
    assert mc.latest({"tag": "tla@*"}, scoped) == ("tla@0.0.10", "b")
    assert mc.latest(checker, refs()) == (None, "head")
    with pytest.raises(ValueError, match="older"):
        mc.latest(checker | {"version": "v2.0.0"}, found)
    with pytest.raises(ValueError, match="no release tag"):
        mc.latest(checker | {"version": "v2.0.0"}, refs())


def test_verify_pins(monkeypatch: pytest.MonkeyPatch) -> None:
    checkers = {"tlx": {"tag": "v*", "version": "v1", "upstream": "u"}}
    monkeypatch.setattr(mc, "manifest", lambda rev=None: checkers)
    monkeypatch.setattr(mc, "pin", lambda checker_id, rev="HEAD": "a")
    monkeypatch.setattr(mc, "remote_refs", lambda url: refs(v1="a"))
    mc.verify(None, "")
    # The upstream moved the tag, or the pin was moved by hand.
    monkeypatch.setattr(mc, "remote_refs", lambda url: refs(v1="b"))
    with pytest.raises(SystemExit, match="upstream moved the tag v1 to b, and the pin is a"):
        mc.verify(None, "")


def test_held_pin(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    """A held pin follows no tag: bump leaves it, and verify reads its commit."""
    checkers = {"tlc": {"tag": "v*", "held": "1.8.0-pre+26dcc43", "upstream": "u"}}
    monkeypatch.setattr(mc, "manifest", lambda rev=None: checkers)
    monkeypatch.setattr(mc, "remote_refs", lambda url: pytest.fail("asked upstream"))
    monkeypatch.setattr(mc, "pin", lambda checker_id, rev="HEAD": "26dcc43cbc")
    mc.outdated([])
    assert capsys.readouterr().out == ""
    mc.verify(None, "")
    monkeypatch.setattr(mc, "pin", lambda checker_id, rev="HEAD": "cc8aa015fe")
    with pytest.raises(SystemExit, match="is not the pin cc8aa015fe"):
        mc.verify(None, "")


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


def test_index_jar(tmp_path: Path) -> None:
    commit = "a121004b223af0c589db5ec0b128e7dc05811c10"
    info = {"checker": "tlc", "version": "1.8.0", "target": "linux-x86_64", "commit": commit}
    (tmp_path / "tlc-1.8.0-linux-x86_64.json").write_text(json.dumps(info))
    with tarfile.open(tmp_path / "tlc-1.8.0-linux-x86_64.tar.gz", "w:gz") as tar:
        for name, data in (("lib/tla2tools.jar", b"jar"), ("licenses/LICENSE", b"MIT")):
            member = tarfile.TarInfo(f"tlc/{name}")
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    mc.index("20260101", tmp_path, "o/r")
    jar = json.loads((tmp_path / "index.json").read_text())["jar"]
    name = "tla2tools-a121004b223a.jar"
    assert jar == {
        "commit": commit,
        "url": f"https://github.com/o/r/releases/download/20260101/{name}",
        "sha256": hashlib.sha256(b"jar").hexdigest(),
    }
    assert (tmp_path / name).read_bytes() == b"jar"
    assert (tmp_path / f"{name}.sha256").read_text() == f"{jar['sha256']}  {name}\n"
    assert (tmp_path / "tla2tools-a121004b223a-LICENSE").read_bytes() == b"MIT"


def release_index(release: str, **sha256: str) -> dict:
    """The index.json of a release with one tlc version, one artifact per target."""
    artifacts = [
        {"checker": "tlc", "version": "1.8.0", "target": t, "sha256": s} for t, s in sha256.items()
    ]
    return {"release": release, "artifacts": artifacts}


def test_versions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Published in this order, which is not the order of the names. A release of
    # TLC alone is never latest, and 20260103 rebuilds 1.8.0 with other bytes.
    published = {
        "20260102": release_index("20260102", linux="a", macos="b"),
        "tlc-abc": release_index("tlc-abc", linux="c"),
    }
    files: dict[str, dict] = {}
    downloads = []

    def gh(*args: str) -> str:
        if args[1] == "list":
            latest = [t for t in published if not t.startswith("tlc")][-1]
            return json.dumps(
                [
                    {"tagName": t, "publishedAt": str(n), "isLatest": t == latest}
                    for n, t in reversed(list(enumerate(published)))
                ]
            )
        if args[1] == "view":
            return json.dumps({"assets": [{"name": name} for name in files]})
        tag, name = args[2], args[4]
        downloads.append((tag, name))
        return json.dumps(published[tag] if name == "index.json" else files[name])

    def release(index: dict) -> dict:
        (tmp_path / "index.json").write_text(json.dumps(index))
        mc.versions(tmp_path)
        return json.loads((tmp_path / "versions.json").read_text())

    monkeypatch.setattr(mc, "gh", gh)
    # No release has a versions.json yet: every index.json is read.
    first = release(release_index("20260103", linux="d", macos="b"))
    assert first == {
        "format": 1,
        "release": "20260103",
        "checkers": {
            "tlc": {
                "1.8.0": [
                    {"release": "20260103", "sha256": {"linux": "d", "macos": "b"}},
                    {"release": "tlc-abc", "sha256": {"linux": "c"}},
                    {"release": "20260102", "sha256": {"linux": "a", "macos": "b"}},
                ]
            }
        },
    }
    # The next one reads only the previous file, and drops a withdrawn release.
    published = {"20260102": published["20260102"], "20260103": {}}
    files["versions.json"] = first
    downloads.clear()
    second = release(release_index("20260104", linux="e"))
    assert [b["release"] for b in second["checkers"]["tlc"]["1.8.0"]] == [
        "20260104",
        "20260103",
        "20260102",
    ]
    assert downloads == [("20260103", "versions.json")]


def test_index_alias(tmp_path: Path) -> None:
    """A bare 1.8.0 pin still finds TLC: the same archive, listed after its own name."""
    version = mc.manifest()["tlc"]["held"]
    info = {"checker": "tlc", "version": version, "target": "macos-arm64", "commit": "abc"}
    (tmp_path / f"tlc-{version}-macos-arm64.json").write_text(json.dumps(info))
    (tmp_path / f"tlc-{version}-macos-arm64.tar.gz").write_bytes(b"x")
    mc.index("20260101", tmp_path, "o/r")
    built, alias = json.loads((tmp_path / "index.json").read_text())["artifacts"]
    assert alias == built | {"version": "1.8.0", "alias_of": version}
    assert built["version"] == version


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
