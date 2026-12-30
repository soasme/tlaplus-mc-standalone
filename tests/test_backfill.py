import json
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import backfill
import mc
import registry


def test_release_file() -> None:
    checker = {"tag": "v*", "upstream": "https://u", "targets": ["linux-x86_64", "macos-arm64"]}
    urls = backfill.release_file("apalache", checker, "v0.1.0", {"apalache-v0.1.0.tgz"})
    assert urls == dict.fromkeys(
        checker["targets"], "https://u/releases/download/v0.1.0/apalache-v0.1.0.tgz"
    )
    checker["download"] = {t: {"url": f"x/{{tag}}/{t}.tar.gz"} for t in checker["targets"]}
    urls = backfill.release_file("c", checker, "v1", {"macos-arm64.tar.gz"})
    assert urls == {"macos-arm64": "https://u/releases/download/v1/macos-arm64.tar.gz"}


def test_plan_and_apply(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checker = {"toolchain": "java", "held": "1.8.0-pre+a", "aliases": ["1.8.0"], "commit": "a"}
    (tmp_path / "manifest.json").write_text(json.dumps({"tlc": checker}))
    found = {"url": "https://u/v1.7.4/tla2tools.jar", "sha256": "f" * 64}
    pins = {"tlc": {"1.7.4": {"tag": "v1.7.4", "commit": "b", "download": {"linux-arm64": found}}}}
    (tmp_path / "backfill.json").write_text(json.dumps(pins))
    monkeypatch.setattr(mc, "ROOT", tmp_path)
    assert [(m["target"], m["versions"], m["part"]) for m in backfill.plan("tlc@1.7.4")] == [
        ("linux-arm64", "1.7.4", 1)
    ]
    with monkeypatch.context() as patch:
        patch.setattr(backfill, "CHUNK", 1)
        assert [m["part"] for m in backfill.plan("tlc@1.7.4 tlc@1.7.4")] == [1, 2]
    built = {"checker": "tlc", "version": "1.7.4", "target": "linux-arm64"}
    with monkeypatch.context() as patch:
        patch.setattr(registry, "load", lambda: [built])
        assert backfill.plan("tlc@1.7.4") == []
    with monkeypatch.context() as patch:
        newer = pins["tlc"]["1.7.4"] | {"java": "25"}
        patch.setattr(backfill, "load", lambda: {"tlc": pins["tlc"] | {"2.0": newer}})
        jobs = backfill.plan("tlc@1.7.4 tlc@2.0")
        assert [(m["java"], m["versions"]) for m in jobs] == [("21", "1.7.4"), ("25", "2.0")]
    with pytest.raises(SystemExit, match="no tlc@9"):
        backfill.plan("tlc@9")
    with monkeypatch.context() as patch:
        old = {"tlc": {"1.7.4": pins["tlc"]["1.7.4"] | {"violation_exit_code": 0}}}
        patch.setattr(backfill, "load", lambda: old)
        backfill.apply("tlc", "1.7.4")
        assert mc.manifest()["tlc"]["violation_exit_code"] == 0
    (tmp_path / "manifest.json").write_text(json.dumps({"tlc": checker}))
    backfill.apply("tlc", "1.7.4")
    assert mc.manifest()["tlc"] == {
        "toolchain": "java",
        "version": "v1.7.4",
        "commit": "b",
        "download": {"linux-arm64": found},
    }


def test_backfill_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    static = {"name": "TLC", "upstream": "u", "license": "MIT", "run": [], "aliases": ["1.8.0"]}
    monkeypatch.setattr(mc, "manifest", lambda rev=None: {"tlc": static})
    for version, commit in [("1.7.3", "a"), ("1.7.4", "b")]:
        info = {"checker": "tlc", "version": version, "target": "linux-x86_64", "commit": commit}
        (tmp_path / f"tlc-{version}.json").write_text(json.dumps(info))
        shutil.copy(__file__, tmp_path / f"tlc-{version}.tar.gz")
    mc.index("backfill-1", tmp_path, "o/r", backfill=True)
    index = json.loads((tmp_path / "index.json").read_text())
    assert "jar" not in index
    assert [(a["version"], a["commit"]) for a in index["artifacts"]] == [
        ("1.7.3", "a"),
        ("1.7.4", "b"),
    ]


def test_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    jar = tmp_path / "tla2tools.jar"
    with zipfile.ZipFile(jar, "w") as z:
        lines = f"Build-TimeStamp: 2026-12-27T01:43:09Z\r\nX-Git-Revision: {'5' * 40}\r\n"
        z.writestr("META-INF/MANIFEST.MF", lines)
    (tmp_path / "manifest.json").write_text(json.dumps({"tlc": {"targets": ["linux-x86_64"]}}))
    monkeypatch.setattr(mc, "ROOT", tmp_path)
    monkeypatch.setattr(mc, "download", lambda url, directory: jar)
    monkeypatch.setattr(mc, "remote_refs", lambda url: {})
    assert backfill.snapshot(backfill.ROLLING) == "tlc@1.8.0-g5555555"
    assert backfill.load()["tlc"]["1.8.0-g5555555"]["commit"] == "5" * 40
    # The rolling release is published once: by its tag, then by registry.json.
    monkeypatch.setattr(mc, "remote_refs", lambda url: {f"refs/tags/tlc-{'5' * 12}": ""})
    assert backfill.snapshot(backfill.ROLLING) == ""
    monkeypatch.setattr(mc, "remote_refs", lambda url: {})
    built = {"checker": "tlc", "version": "1.8.0-pre+5555555", "commit": "5" * 40}
    monkeypatch.setattr(registry, "load", lambda: [built])
    assert backfill.snapshot(backfill.ROLLING, tmp_path / "keep") != ""
    assert (tmp_path / "keep" / "tla2tools.jar").is_file()
    built["version"] = "1.8.0-g5555555"
    assert backfill.snapshot(backfill.ROLLING) == ""
