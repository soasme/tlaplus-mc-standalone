#!/usr/bin/env python3
"""Publish upstream versions beside the current pins: older releases, which
backfill.json pins, and each build of TLC's rolling release.

backfill.py pin CHECKER TAG...
backfill.py plan "CHECKER@VERSION..."
backfill.py apply CHECKER VERSION
backfill.py snapshot [URL] [--keep DIR]
"""

import argparse
import collections
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import mc
import registry

# Upstream replaces the jar of this release with each new build.
ROLLING = "https://github.com/tlaplus/tlaplus/releases/download/v1.8.0/tla2tools.jar"

# Upstream's names for the release file, where the manifest's one does not serve
# every version.
NAMES = {
    "tlc": ["tla2tools.jar"],
    "apalache": ["apalache-{version}.tgz", "apalache-{tag}.tgz", "apalache.tgz"],
}


def load() -> dict:
    """checker -> version -> the tag, its commit and the release file of each target.
    "java" names the runtime of a version that does not run on JAVA, and
    "violation_exit_code" is 0 for one that exits 0 on a violation."""
    path = mc.ROOT / "backfill.json"
    return json.loads(path.read_text()) if path.exists() else {}


def release_file(checker_id: str, checker: dict, tag: str, assets: set[str]) -> dict[str, str]:
    """The URL of the release file of each target that has one."""
    version = tag.removeprefix(checker["tag"].rstrip("*"))
    base = f"{checker['upstream']}/releases/download/{tag}"
    found = {}
    # Statehound has a release file for one target only, and builds the others.
    for target in [
        t for t in checker["targets"] if checker_id in NAMES or t in checker["download"]
    ]:
        names = NAMES.get(checker_id) or [checker["download"][target]["url"].rsplit("/", 1)[1]]
        for name in (n.format(tag=tag, version=version) for n in names):
            if name in assets:
                found[target] = f"{base}/{name}"
                break
    return found


def pin(checker_id: str, tags: list[str]) -> None:
    """Adds each tag to backfill.json, with the SHA-256 of its release files."""
    checker = mc.manifest()[checker_id]
    refs = mc.remote_refs(checker["upstream"])
    repository = checker["upstream"].removeprefix("https://github.com/")
    pins = load()
    for tag in tags:
        commit = mc.tag_commit(refs, tag)
        if not commit:
            raise SystemExit(f"{checker_id}: upstream has no tag {tag}")
        release = json.loads(mc.gh("api", f"repos/{repository}/releases/tags/{tag}"))
        urls = release_file(checker_id, checker, tag, {a["name"] for a in release["assets"]})
        if not urls:
            raise SystemExit(f"{checker_id}: {tag} has no release file")
        with tempfile.TemporaryDirectory() as tmp:
            digests = {url: mc.sha256(mc.download(url, Path(tmp))) for url in set(urls.values())}
        version = tag.removeprefix(checker["tag"].rstrip("*"))
        entry = {
            "tag": tag,
            "commit": commit,
            "download": {t: {"url": url, "sha256": digests[url]} for t, url in urls.items()},
        }
        found = pins.setdefault(checker_id, {})
        old = found.setdefault(version, entry)
        if {k: v for k, v in old.items() if k not in ("java", mc.QUIRK)} != entry:
            raise SystemExit(f"{checker_id} {version}: upstream no longer matches backfill.json")
        print(checker_id, version, *urls)
    (mc.ROOT / "backfill.json").write_text(json.dumps(pins, indent=2) + "\n")


def jar_commit(jar: Path) -> str:
    """The commit that a tla2tools.jar was built from."""
    with zipfile.ZipFile(jar) as z:
        lines = z.read("META-INF/MANIFEST.MF").decode().splitlines()
    attributes = dict(line.split(": ", 1) for line in lines if ": " in line)
    return attributes["X-Git-Revision"]


def snapshot(url: str, keep: Path | None = None) -> str:
    """Pins TLC's jar at url in backfill.json and returns its "tlc@VERSION". For
    the rolling release, "" if this repository already has a snapshot of its commit.
    Copies the jar into keep, as upstream may replace it before it is built."""
    with tempfile.TemporaryDirectory() as tmp:
        jar = mc.download(url, Path(tmp))
        commit = jar_commit(jar)
        digest = mc.sha256(jar)
        if keep:
            keep.mkdir(exist_ok=True)
            shutil.copy(jar, keep / "tla2tools.jar")
    checker = mc.manifest()["tlc"]
    version = f"1.8.0-g{commit[:7]}"
    if url == ROLLING:
        cached = any(a["checker"] == "tlc" and a["version"] == version for a in registry.load())
        # registry.json follows a release by up to a day: its tag is there at once.
        if cached or f"refs/tags/tlc-{commit[:12]}" in mc.remote_refs(registry.OURS):
            return ""
    pins = load()
    pins.setdefault("tlc", {})[version] = {
        "tag": "v1.8.0",
        "commit": commit,
        "snapshot": True,
        "download": {t: {"url": url, "sha256": digest} for t in checker["targets"]},
    }
    (mc.ROOT / "backfill.json").write_text(json.dumps(pins, indent=2) + "\n")
    return f"tlc@{version}"


# The versions that one job packages: each takes about a minute.
CHUNK = 20
# The runtime that goes into a Java archive, unless the pin names another.
JAVA = "21"
# The most Apalache versions in one release: an archive is 245 MB, and the release
# job holds them all, on a runner's disk.
MOST = {"apalache": 10}


def plan(wanted: str) -> list[dict]:
    """The jobs that package each CHECKER@VERSION, less what is published: a name
    keeps the archive it has. A job takes CHUNK versions of a checker for a target,
    which share a Java runtime."""
    checkers, pins = mc.manifest(), load()
    published = {(a["checker"], a["version"], a["target"]) for a in registry.load()}
    grouped: dict[tuple[str, str, str], list[str]] = {}
    total: collections.Counter[tuple[str, str]] = collections.Counter()
    for item in wanted.split():
        checker_id, _, version = item.partition("@")
        entry = pins.get(checker_id, {}).get(version)
        if not entry:
            raise SystemExit(f"backfill.json has no {item}")
        for target in entry["download"]:
            if (checker_id, version, target) not in published:
                grouped.setdefault((checker_id, target, entry.get("java", JAVA)), []).append(
                    version
                )
                total[checker_id, target] += 1
    for (checker_id, _), count in total.items():
        if count > MOST.get(checker_id, count):
            raise SystemExit(f"at most {MOST[checker_id]} versions of {checker_id} at once")
    return [
        {
            "checker": checker_id,
            "versions": " ".join(versions[i : i + CHUNK]),
            "part": i // CHUNK + 1,
            "target": target,
            "runner": mc.RUNNERS[target],
            "toolchain": checkers[checker_id]["toolchain"],
            "java": java,
        }
        for (checker_id, target, java), versions in grouped.items()
        for i in range(0, len(versions), CHUNK)
    ]


def apply(checker_id: str, version: str) -> None:
    """Pins the checker to the version in the manifest.json of this checkout, so
    that mc.py builds it as it builds any pin."""
    checkers, entry = mc.manifest(), load()[checker_id][version]
    checker = checkers[checker_id]
    # A hold and another name belong to the current pin.
    checker.pop("held", None)
    checker.pop("aliases", None)
    old = checker.get("download", {})
    checker |= {
        "version": entry["tag"],
        "commit": entry["commit"],
        "download": {t: old.get(t, {}) | found for t, found in entry["download"].items()},
    }
    checker |= {k: entry[k] for k in (mc.QUIRK,) if k in entry}
    if entry.get("snapshot"):  # its version is not a tag of upstream
        checker["snapshot"] = version
    (mc.ROOT / "manifest.json").write_text(json.dumps(checkers, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("pin")
    p.add_argument("checker")
    p.add_argument("tags", nargs="+")
    commands.add_parser("plan").add_argument("wanted")
    p = commands.add_parser("apply")
    p.add_argument("checker")
    p.add_argument("version")
    p = commands.add_parser("snapshot")
    p.add_argument("url", nargs="?", default=ROLLING)
    p.add_argument("--keep", type=Path)
    args = parser.parse_args()
    if args.command == "pin":
        pin(args.checker, args.tags)
    elif args.command == "plan":
        print(json.dumps(plan(args.wanted)))
    elif args.command == "apply":
        apply(args.checker, args.version)
    else:
        print(snapshot(args.url, args.keep))


if __name__ == "__main__":
    main()
