import hashlib
import io
import json
import shutil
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
    assert mc.changed_checkers(["recipes/tlx.sh", "README.md"], old, old) == ["tlx"]
    assert mc.changed_checkers(["recipes/tlc.sh"], old, old) == ["tlc"]
    assert mc.changed_checkers(["README.md"], old, old) == []
    assert mc.changed_checkers(["registry.json", "scripts/registry.py"], old, old) == []
    assert mc.changed_checkers(["scripts/mc.py"], old, old, shared=False) == []
    # A shared path builds a sample of the checkers, and what else changed.
    both = old | {"manyan": {}}
    assert mc.changed_checkers(["scripts/mc.py", "recipes/tlx.sh"], both, both) == ["tlx", "manyan"]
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
        downloads = checker.get("download", {})
        assert set(downloads) <= set(checker["targets"])
        assert all(len(d["sha256"]) == 64 for d in downloads.values())
        # A recipe builds or packs every target that names no program to take.
        needs_recipe = any("program" not in downloads.get(t, {}) for t in checker["targets"])
        assert (mc.ROOT / "recipes" / f"{checker_id}.sh").is_file() == needs_recipe, checker_id
        assert set(checker["targets"]) <= set(mc.RUNNERS)
        assert set(checker["smoke"]) == {"pass", "violation"}
        assert len(checker["commit"]) == 40, checker_id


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


def test_release_urls() -> None:
    url = "https://x/{tag}/tool-{version}.tar.gz"
    checker = {"tag": "v*", "download": {"linux-x86_64": {"url": url, "sha256": "a"}}}
    assert mc.release_urls(checker, "v1.2") == {"linux-x86_64": "https://x/v1.2/tool-1.2.tar.gz"}
    assert mc.release_urls({"tag": "v*"}, "v1.2") == {}


def test_take_program(tmp_path: Path) -> None:
    release = tmp_path / "release.tar.gz"
    with tarfile.open(release, "w:gz") as tar:
        for name in ("tool-1.2/tool", "tool-1.2/LICENSE", "tool-1.2/README.md"):
            member = tarfile.TarInfo(name)
            member.size = len(name)
            tar.addfile(member, io.BytesIO(name.encode()))
    pkg = tmp_path / "pkg"
    (pkg / "bin").mkdir(parents=True)
    mc.take_program(release, "tool", pkg, "checker")
    assert (pkg / "bin" / "checker").read_text() == "tool-1.2/tool"
    assert [f.name for f in (pkg / "licenses" / "upstream").iterdir()] == ["LICENSE"]
    # A release file can be the program itself.
    mc.take_program(release, ".", pkg, "raw")
    assert (pkg / "bin" / "raw").read_bytes() == release.read_bytes()


def test_newer_glibc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program = tmp_path / "program"
    program.write_bytes(b"\x7fELF")
    dump = "  0x0 0x00 05 GLIBC_2.2.5\n  0x0 0x00 04 GLIBC_2.34\n"
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: dump)
    assert mc.newer_glibc(program) == ""
    dump += "  0x0 0x00 03 GLIBC_2.39\n"
    assert mc.newer_glibc(program) == "2.39"


def test_outdated_waits_for_files(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    """A tag without its release files is an error, and the other checkers still move."""
    fetched = {"download": {"linux-x86_64": {"url": "https://x/{tag}", "sha256": "a"}}}
    checker = {"tag": "v*", "version": "v1", "upstream": "u"}
    checkers = {"early": checker | fetched, "built": checker}
    monkeypatch.setattr(mc, "manifest", lambda rev=None: checkers)
    monkeypatch.setattr(mc, "pin", lambda checker_id, rev="HEAD": "a")
    monkeypatch.setattr(mc, "remote_refs", lambda url: refs(v1="a", v2="b"))

    def curl(*args: str) -> None:
        raise subprocess.CalledProcessError(22, "curl")

    monkeypatch.setattr(mc, "curl", curl)
    with pytest.raises(SystemExit, match="early: v2 has no https://x/v2 yet"):
        mc.outdated([])
    assert capsys.readouterr().out == "built b v2\n"


def test_bump_may_change_hashes() -> None:
    old = {"tlx": {"version": "v1", "download": {"l": {"url": "u", "sha256": "a"}}}}
    new = {"tlx": {"version": "v2", "download": {"l": {"url": "u", "sha256": "b"}}}}
    assert mc.without_version(old, "tlx") == mc.without_version(new, "tlx")
    new["tlx"]["download"]["l"]["url"] = "elsewhere"
    assert mc.without_version(old, "tlx") != mc.without_version(new, "tlx")


def test_crate_licenses_lock_only_a_committed_lock_file(tmp_path, monkeypatch):
    commands = []

    def check_output(command, **kwargs):
        commands.append(command)
        if command[0] == "rustc":
            return "host: x86_64-unknown-linux-gnu\n"
        return json.dumps({"resolve": {"nodes": []}, "packages": []})

    monkeypatch.setattr(mc.subprocess, "check_output", check_output)
    mc.copy_crate_licenses(tmp_path, tmp_path / "licenses")
    assert "--locked" not in commands[-1]
    (tmp_path / "Cargo.lock").touch()
    mc.copy_crate_licenses(tmp_path, tmp_path / "licenses")
    assert "--locked" in commands[-1]


def test_since(monkeypatch: pytest.MonkeyPatch) -> None:
    old = {"a": {"commit": "1"}, "b": {"commit": "1"}, "c": {"commit": "1"}}
    new = old | {"a": {"commit": "2"}}
    monkeypatch.setattr(mc, "manifest", lambda rev=None: old if rev else new)
    monkeypatch.setattr(mc, "git", lambda repo, *args: "manifest.json\nrecipes/b.sh\nscripts/mc.py")
    assert mc.since("20260101", "") == "a b"
    assert mc.since("20260101", "c a") == "a b c"
    assert mc.since("20260101", "all") == "a b c"


def test_reuse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    published = tmp_path / "published"
    published.mkdir()
    out = tmp_path / "dist"
    out.mkdir()
    info = json.dumps({"checker": "c", "target": "linux-x86_64", "commit": "1"}).encode()
    archive = published / "c-1-linux-x86_64.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        member = tarfile.TarInfo("c/checker.json")
        member.size = len(info)
        tar.addfile(member, io.BytesIO(info))
    (published / "c-1-source.tar.gz").write_bytes(b"source")
    artifact = {"checker": "c", "version": "1", "target": "linux-x86_64"}
    artifact |= {"url": archive.name, "sha256": mc.sha256(archive)}
    assets = [{"name": p.name, "url": p.name} for p in published.iterdir()]
    found = {"index.json": {"artifacts": [artifact]}, "manifest.json": {"c": {"commit": "1"}}}
    checkers: dict[str, dict] = {"c": {"commit": "1", "targets": ["linux-x86_64"]}}
    monkeypatch.setattr(mc, "manifest", lambda rev=None: checkers)
    asked = []
    monkeypatch.setattr(mc, "asset", lambda tag, name: asked.append(tag) or found[name])
    monkeypatch.setattr(mc, "gh", lambda *args: json.dumps({"assets": assets}))
    monkeypatch.setattr(mc, "download", lambda url, d: Path(shutil.copy(published / url, d / url)))
    mc.reuse("20260101", out)
    assert (out / "c-1-linux-x86_64.json").read_bytes() == info
    assert (out / "c-1-source.tar.gz").read_bytes() == b"source"
    monkeypatch.setattr(mc, "KEPT", {"c": "20251231"})
    mc.reuse("20260101", tmp_path / "kept")
    assert asked[-1] == "20251231"
    checkers["c"]["commit"] = "2"
    with pytest.raises(SystemExit, match="not built"):
        mc.reuse("20260101", tmp_path / "published")
    # A pointed target keeps the archive it has until the pin moves, then has none.
    checkers["c"]["download"] = {"linux-x86_64": {"point": True}}
    mc.reuse("20260101", tmp_path / "moved")
    assert not list((tmp_path / "moved").iterdir())
    checkers["c"]["commit"] = "1"
    mc.reuse("20260101", tmp_path / "same")
    assert (tmp_path / "same" / "c-1-linux-x86_64.json").is_file()


def test_pointed_target_is_not_built(monkeypatch: pytest.MonkeyPatch) -> None:
    pointer = {"url": "u/{tag}", "sha256": "a", "point": True}
    checker = {"toolchain": "rust", "targets": ["linux-x86_64", "macos-arm64"]}
    old = {"c": checker}
    new = {"c": checker | {"download": {"linux-x86_64": pointer}}}
    monkeypatch.setattr(mc, "manifest", lambda rev=None: old if rev else new)
    assert [m["target"] for m in mc.plan(None, "", "")] == ["macos-arm64"]
    # Pointing a target, or a new hash of its file, rebuilds nothing.
    assert mc.changed_checkers(["manifest.json"], old, new) == []
    pinned = {"c": new["c"] | {"commit": "1"}}
    moved = {"c": new["c"] | {"commit": "2"}}
    assert mc.changed_checkers(["manifest.json"], pinned, moved) == ["c"]


def test_unlisted_registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    entry = {"checker": "c", "version": "1", "target": "t", "sha256": "a"}
    (tmp_path / "registry.json").write_text(json.dumps({"artifacts": [entry]}))
    served = {"versions.json": {}, "registry.json": {"artifacts": [entry]}}
    listed = [
        {"tagName": "1", "isLatest": True, "isPrerelease": False},
        {"tagName": "jar", "isLatest": False, "isPrerelease": True},
    ]
    monkeypatch.setattr(mc, "ROOT", tmp_path)
    monkeypatch.setattr(mc, "gh", lambda *args: json.dumps(listed))
    monkeypatch.setattr(mc, "asset", lambda tag, name: served[name])
    monkeypatch.setattr(mc, "listed_releases", lambda versions: {"1"})
    assert mc.unlisted() == []
    served["registry.json"] = {"artifacts": []}
    assert mc.unlisted() == ["registry.json"]
    skip = {"checker": "c", "version": "0", "reason": "r"}
    (tmp_path / "registry.json").write_text(json.dumps({"artifacts": [entry], "skipped": [skip]}))
    served["registry.json"] = {"artifacts": [entry]}
    assert mc.unlisted() == ["registry.json"]
    served["registry.json"]["skipped"] = [skip]
    assert mc.unlisted() == []


def test_shared_change_builds_a_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    new = {c: {"commit": "2"} for c in ["apalache", "manyan", "tla-mc", "tlx"]}
    old: dict[str, dict] = {c: {} for c in new}  # from before the manifest held commits
    paths = ["manifest.json", "scripts/mc.py"]
    assert mc.changed_checkers(paths, old, new) == ["apalache", "manyan", "tla-mc"]
    assert mc.changed_checkers(paths, old, new, shared=False) == []


@pytest.mark.parametrize(("quirk", "passes"), [({}, False), ({"violation_exit_code": 0}, True)])
def test_smoke_violation_exit_zero(tmp_path: Path, quirk: dict, passes: bool) -> None:
    exe = tmp_path / "checker"
    exe.write_text('#!/bin/sh\necho "found $1"\n')
    exe.chmod(0o755)
    smoke = {"pass": "found pass.cfg", "violation": "found violation.cfg"}
    checker = {"run": ["{config}"], "smoke": smoke} | quirk
    if passes:
        mc.smoke_program(exe, checker, tmp_path)
    else:
        with pytest.raises(SystemExit, match="smoke violation: exit 0"):
            mc.smoke_program(exe, checker, tmp_path)
