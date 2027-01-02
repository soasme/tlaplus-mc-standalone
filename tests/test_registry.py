import io
import json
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


def test_add_points_at_upstream() -> None:
    mine = registry.OURS + "releases/download/1/"
    artifacts = [build("https://u/c", "a")]
    # A build of ours for a version and system that upstream lists adds nothing;
    # another system or version, and another upstream file, do.
    found = [
        build(mine + "c", "b"),
        build(mine + "c", "b") | {"target": "t2"},
        build(mine + "c", "b", "2"),
        build("https://u/c2", "c"),
    ]
    registry.add(artifacts, found)
    assert artifacts == [build("https://u/c", "a"), *found[1:]]


def test_update_keeps_upstream(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    mine = registry.OURS + "releases/download/r/"
    upstream = build("https://u/c", "a") | {"sha256": "a" * 64}
    index = {"artifacts": [build(mine + "c", "b") | {"sha256": "b" * 64}]}
    monkeypatch.setattr(mc, "ROOT", tmp_path)
    monkeypatch.setattr(mc, "manifest", lambda: {"c": {}})
    monkeypatch.setattr(mc, "gh", lambda *args: '{"tagName": "r"}')
    monkeypatch.setattr(mc, "asset", lambda tag, name: index | {"c": {"commit": "f", "run": []}})
    monkeypatch.setattr(registry, "releases", lambda: ["r"])
    monkeypatch.setattr(registry, "upstream", lambda *args: [upstream])
    registry.update(None)
    assert [
        a["url"] for a in json.loads((tmp_path / "registry.json").read_text())["artifacts"]
    ] == ["https://u/c"]


def test_changes() -> None:
    mine = registry.OURS + "releases/download/1/c"
    old = [build("r1", "a")]
    assert registry.changes(old, [*old, build("r3", "b")], lambda url: True) == []
    assert registry.changes(old, [], lambda url: True) == ["changed or removed: r1"]
    assert registry.changes(old, [build("r1", "b")], lambda url: True) == ["changed or removed: r1"]
    assert registry.changes(old, [*old, build("r1", "b", "2")], lambda url: True) == [
        "two SHA-256 for r1"
    ]
    # A file of ours for a version and system that upstream lists fails, unless the
    # upstream file is gone. Dropping ours for upstream's is allowed.
    upstream = [build("https://u/c", "a")]
    replaced = registry.changes(upstream, [*upstream, build(mine, "b")], lambda url: True)
    assert replaced == [f"{mine} replaces https://u/c, which downloads"]
    assert registry.changes(upstream, [*upstream, build(mine, "b")], lambda url: False) == []
    assert registry.changes(upstream, [*upstream, build(mine, "b", "2")], lambda url: True) == []
    both = [*upstream, build(mine, "b")]
    assert registry.changes(both, upstream, lambda url: True) == []
    assert registry.changes(both, [build(mine, "b")], lambda url: True) == [
        "changed or removed: https://u/c"
    ]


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


# What each TLC name installs: the archives of release 20261229, and of the one
# release of a121004. Projects pin these, so a change here breaks them.
TLC_NAMES = {
    "1.8.0": {
        "linux-arm64": "35c530ec3076aeed986e3481cb855bc5d221de44fa735fae7e0f80daea59a01b",
        "linux-x86_64": "fa0ade45bdd7ed2f03b18ccefc4eaa6dea24e31ce02434610b1b6f189ebc63ff",
        "macos-arm64": "ffc29a4d238ef67da5200d15ac86e95f9aedb66098cd0f7163bf3aad67cc89b1",
        "macos-x86_64": "a984b732bb507fb06216c4d48d28e5ec2901ed9bfe709dca07ffe18aec88c348",
    },
    "1.8.0-ga121004": {
        "linux-arm64": "075e394778557b41ad7e99b484caf9b9672b13aeefe6bf2ba159d167bf46ca8e",
        "linux-x86_64": "7acfbfc86da6d97ad4138a6ee32fd6ed88e75c19382f27ca6e6b6265d520e3d9",
        "macos-arm64": "4cda449f8529be3a315f3f5845f5c4eebc081a59930ecd014d1916141800f135",
        "macos-x86_64": "2855b3641fde7d8077f8b63daf0547364f0a3fc50c4c8a5a621b845347b45706",
    },
    "1.8.0-pre+26dcc43": {
        "linux-arm64": "35c530ec3076aeed986e3481cb855bc5d221de44fa735fae7e0f80daea59a01b",
        "linux-x86_64": "fa0ade45bdd7ed2f03b18ccefc4eaa6dea24e31ce02434610b1b6f189ebc63ff",
        "macos-arm64": "ffc29a4d238ef67da5200d15ac86e95f9aedb66098cd0f7163bf3aad67cc89b1",
        "macos-x86_64": "a984b732bb507fb06216c4d48d28e5ec2901ed9bfe709dca07ffe18aec88c348",
    },
}


def test_old_names_keep_their_archives() -> None:
    for release in ("20261229", "tlc-a121004b223a"):
        served: dict[str, dict[str, str]] = {}
        for a in registry.load():
            if a["checker"] == "tlc" and f"/download/{release}/" in a["url"]:
                served.setdefault(a["version"], {})[a["target"]] = a["sha256"]
        assert served == {name: TLC_NAMES[name] for name in served}
    assert mc.KEPT["tlc"] == "20261229"


def test_recommend() -> None:
    def entry(version: str, sha: str, url: str) -> dict:
        return {"checker": "c", "version": version, "target": "t", "sha256": sha, "url": url}

    ours = registry.OURS + "releases/download/"
    served = entry("2", "a", ours + "1/c")
    rebuilt = entry("2", "b", ours + "2/c")
    pointer = entry("2", "c", "https://upstream/c")
    older = entry("1", "d", ours + "backfill-1/c")
    index = {"artifacts": [served, served | {"version": "two", "alias_of": "2"}]}
    latest, order = registry.recommend([served, rebuilt, pointer, older], index)
    assert latest == {"c": "2"}
    assert order == [pointer, rebuilt, older, served]


def test_write_skipped(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    gone = {"checker": "c", "version": "0", "reason": "upstream attaches no release file"}
    came = {"checker": "c", "version": "1", "reason": "upstream attaches no release file"}
    (tmp_path / "skipped.json").write_text(json.dumps([gone, came]))
    monkeypatch.setattr(mc, "ROOT", tmp_path)
    listed = {"checker": "c", "version": "1", "target": "t", "sha256": "a", "url": "https://u/c"}
    registry.write([listed], {"artifacts": []}, tmp_path / "registry.json")
    assert json.loads((tmp_path / "registry.json").read_text())["skipped"] == [gone]


def test_skipped_names_no_listed_version() -> None:
    found = json.loads((mc.ROOT / "skipped.json").read_text())
    assert all(s.keys() == {"checker", "version", "reason"} and s["reason"] for s in found)
    listed = {(a["checker"], a["version"]) for a in registry.load()}
    assert not [s for s in found if (s["checker"], s["version"]) in listed]


def test_schema() -> None:
    good = {"checker": "c", "version": "1", "target": "linux-x86_64", "url": "https://u/c"}
    entry: dict = good | {
        "sha256": "a" * 64,
        "format": "tar.gz",
        "path": "c/c",
        "run": ["{module}"],
    }
    assert registry.schema(entry | {"glibc": "2.39"}) == []
    assert registry.schema({k: v for k, v in entry.items() if k != "url"}) != []
    wrong = [{"format": "zip"}, {"path": ""}, {"path": "../c"}, {"glibc": "2"}, {"commit": None}]
    wrong += [{"target": "macos-arm64", "glibc": "2.39"}, {"url": "http://u/c"}]
    for change in wrong:
        assert registry.schema(entry | change), change


def test_registry_follows_the_schema() -> None:
    assert [e for a in registry.load() for e in registry.schema(a)] == []
