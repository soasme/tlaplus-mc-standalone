#!/usr/bin/env python3
"""Keep registry.json: every build of every checker, at a URL that serves it.

registry.py update [DIR]
registry.py check BASE
registry.py verify [BASE]
"""

import argparse
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Callable
from pathlib import Path

import mc

# A build under this URL is our own release asset, which cannot change.
OURS = "https://github.com/soasme/tlaplus-mc-standalone/"


def ours(a: dict) -> bool:
    return a["url"].startswith(OURS)


def slot(a: dict) -> tuple[str, str, str]:
    """What a build is for: one checker version on one system."""
    return a["checker"], a["version"], a["target"]


def load(rev: str | None = None) -> list[dict]:
    """The artifacts of the working tree's registry, or of a commit's."""
    if not rev:
        path = mc.ROOT / "registry.json"
        return json.loads(path.read_text())["artifacts"] if path.exists() else []
    if not mc.git(mc.ROOT, "ls-tree", rev, "registry.json"):
        return []
    return json.loads(mc.git(mc.ROOT, "show", f"{rev}:registry.json"))["artifacts"]


def hosted(index: dict, resolved: dict) -> list[dict]:
    """The entries of one of our releases, from its index.json and manifest.json."""
    return [
        {k: a[k] for k in ("checker", "version", "target")}
        # A backfill holds versions of several commits, which its index names.
        | {
            "commit": a.get("commit") or resolved[a["checker"]]["commit"],
            "url": a["url"],
            "sha256": a["sha256"],
        }
        | {"format": "tar.gz", "path": f"{a['checker']}/bin/{a['checker']}"}
        | {"run": resolved[a["checker"]]["run"]}
        | {k: a[k] for k in (mc.QUIRK,) if k in a}
        for a in index["artifacts"]
    ]


def add(artifacts: list[dict], found: list[dict]) -> None:
    """Appends each build that is not listed. A later release that holds the same
    bytes again adds nothing, and nor does a build of ours for a version and system
    that upstream lists: the registry points at upstream's file."""
    keys = ("checker", "version", "target", "sha256")
    known = {tuple(a[k] for k in keys) for a in artifacts}
    pointed = {slot(a) for a in artifacts if not ours(a)}
    for a in found:
        if ours(a) and slot(a) in pointed:
            continue
        if (key := tuple(a[k] for k in keys)) not in known:
            known.add(key)
            artifacts.append(a)


def recommend(artifacts: list[dict], index: dict) -> tuple[dict, list[dict]]:
    """What a client with no pin takes: the version of each checker that the latest
    release's index.json serves, and the artifacts ordered so that the last entry of
    a checker, version and target is that release's build, else one of ours."""
    keys = ("checker", "version", "target", "sha256")
    served = {tuple(a[k] for k in keys) for a in index["artifacts"]}
    latest = {a["checker"]: a["version"] for a in index["artifacts"] if "alias_of" not in a}
    order = sorted(
        artifacts, key=lambda a: (tuple(a[k] for k in keys) in served, a["url"].startswith(OURS))
    )
    return dict(sorted(latest.items())), order


def member(archive: Path, program: str) -> str:
    """The program's path in the archive, which may hold one directory."""
    with tarfile.open(archive) as tar:
        names = [m.name.removeprefix("./") for m in tar if m.isfile()]
    found = [n for n in names if n == program or n.split("/", 1)[1:] == [program]]
    if len(found) != 1:
        raise SystemExit(f"{archive.name} has no single {program}")
    return found[0]


def upstream(checker_id: str, checker: dict, listed: set[str]) -> list[dict]:
    """The entries of the pin's upstream release files that run as they are. A
    target that needs more, such as a Java runtime, is only hosted."""
    if (mc.ROOT / "wrappers" / f"{checker_id}.sh").is_file():
        return []
    found = []
    urls = mc.release_urls(checker, checker["version"]) if "download" in checker else {}
    for target, url in urls.items():
        entry = checker["download"][target]
        program = entry.get("program") or entry.get("upstream_program")
        # point.py lists a pointed target, after a smoke test.
        if not program or url in listed or entry.get("point"):
            continue
        with tempfile.TemporaryDirectory() as tmp:
            got = mc.download(url, Path(tmp))
            if mc.sha256(got) != entry["sha256"]:
                raise SystemExit(f"{url} has SHA-256 {mc.sha256(got)}, not {entry['sha256']}")
            form, path = ("binary", "") if program == "." else ("tar.gz", member(got, program))
        found.append(
            {
                "checker": checker_id,
                "version": checker["version"].removeprefix(checker["tag"].rstrip("*")),
                "target": target,
                "commit": mc.pin(checker_id),
                "url": url,
                "sha256": entry["sha256"],
                "format": form,
                "path": path,
                "run": checker["run"],
            }
        )
    return found


def releases() -> list[str]:
    """The tags of our releases, oldest first."""
    fields = "tagName,publishedAt"
    listed = json.loads(
        mc.gh("release", "list", "--exclude-drafts", "--limit", "10000", "--json", fields)
    )
    return [r["tagName"] for r in sorted(listed, key=lambda r: r["publishedAt"])]


def update(directory: Path | None) -> None:
    """Adds what the registry does not list: the pins' upstream files, and the
    builds of each release and of the release in directory, which is about to be
    published, that upstream has no file of. Writes registry.json there, or in the
    repository."""
    artifacts = load()
    listed = {a["url"] for a in artifacts}
    for checker_id, checker in mc.manifest().items():
        add(artifacts, upstream(checker_id, checker, listed))
    for tag in releases():
        # A release's URLs hold its tag: one that is listed was read before.
        if any(url.startswith(f"{OURS}releases/download/{tag}/") for url in listed):
            continue
        add(artifacts, hosted(mc.asset(tag, "index.json"), mc.asset(tag, "manifest.json")))
    if directory:
        index, resolved = (
            json.loads((directory / name).read_text()) for name in ("index.json", "manifest.json")
        )
        add(artifacts, hosted(index, resolved))
    if not directory:
        current = json.loads(mc.gh("release", "view", "--json", "tagName"))["tagName"]
        index = mc.asset(current, "index.json")
    write(artifacts, index, (directory or mc.ROOT) / "registry.json")


def skipped(artifacts: list[dict]) -> list[dict]:
    """The versions that skipped.json says are not listed, and why, less any that
    is listed after all, as when upstream adds a release file."""
    path = mc.ROOT / "skipped.json"
    found = json.loads(path.read_text()) if path.exists() else []
    listed = {(a["checker"], a["version"]) for a in artifacts}
    return [s for s in found if (s["checker"], s["version"]) not in listed]


def lines(entries: list[dict]) -> str:
    """One entry a line, so that a diff shows which were added."""
    return ",\n".join(f"    {json.dumps(e)}" for e in entries)


def write(artifacts: list[dict], index: dict, out: Path) -> None:
    """Writes the registry, with index.json of the latest release deciding its order."""
    latest, artifacts = recommend(artifacts, index)
    out.write_text(
        f'{{\n  "format": 1,\n  "latest": {json.dumps(latest)},\n'
        f'  "artifacts": [\n{lines(artifacts)}\n  ],\n'
        f'  "skipped": [\n{lines(skipped(artifacts))}\n  ]\n}}\n'
    )


TARGETS = [*mc.RUNNERS, "any"]


def schema(a: dict) -> list[str]:
    """What an entry lacks of the backend registry's page (soasme/manyan,
    docs/backend-registry.md)."""
    strings = ("checker", "version", "target", "url", "sha256", "format", "path")
    if missing := [k for k in strings if not isinstance(a.get(k), str)]:
        return [f"{a.get('url')}: no {' '.join(missing)}"]
    run = a.get("run")
    wrong = {
        "target": a["target"] not in TARGETS,
        "url": not a["url"].startswith("https://"),
        "sha256": not re.fullmatch("[0-9a-f]{64}", a["sha256"]),
        "format": a["format"] not in ("tar.gz", "binary", "file"),
        "path": bool(a["path"]) != (a["format"] == "tar.gz") or ".." in a["path"].split("/"),
        "run": not isinstance(run, list) or not all(isinstance(x, str) for x in run),
        "glibc": "glibc" in a
        and (not a["target"].startswith("linux") or not re.fullmatch(r"\d+\.\d+", str(a["glibc"]))),
        "commit": "commit" in a and not isinstance(a["commit"], str),
        mc.QUIRK: a.get(mc.QUIRK, 0) != 0,
    }
    return [f"{a['url']}: bad {k}" for k, bad in wrong.items() if bad]


def changes(old: list[dict], new: list[dict], downloads: Callable[[str], bool]) -> list[str]:
    """What new does that a registry must not: a listed build never changes, and a
    file of ours does not take the place of upstream's while upstream's downloads.
    Dropping a file of ours for upstream's is the one removal."""
    pointed: dict[tuple[str, str, str], set[str]] = {}
    for a in new:
        if not ours(a):
            pointed.setdefault(slot(a), set()).add(a["url"])
    errors = [
        f"changed or removed: {a['url']}"
        for a in old
        if a not in new and not (ours(a) and slot(a) in pointed)
    ]
    errors += [
        f"{a['url']} replaces {url}, which downloads"
        for a in new
        if a not in old and ours(a)
        for url in sorted(pointed.get(slot(a), ()))
        if downloads(url)
    ]
    hashes: dict[str, set[str]] = {}
    for a in new:
        hashes.setdefault(a["url"], set()).add(a["sha256"])
    return errors + [f"two SHA-256 for {url}" for url, found in hashes.items() if len(found) > 1]


def downloads(url: str) -> bool:
    try:
        mc.curl("--head", "-o", "/dev/null", url)
    except subprocess.CalledProcessError:
        print(f"{url} does not download", file=sys.stderr)
        return False
    return True


def check(base: str) -> None:
    new = load()
    errors = changes(load(mc.git(mc.ROOT, "merge-base", base, "HEAD")), new, downloads)
    if errors := errors + [e for a in new for e in schema(a)]:
        raise SystemExit("\n".join(errors))


def verify(base: str | None) -> None:
    """Downloads each upstream file, or each one added since base, and compares
    its SHA-256."""
    old = load(mc.git(mc.ROOT, "merge-base", base, "HEAD")) if base else []
    files = {a["url"]: a["sha256"] for a in load() if a not in old}
    errors = []
    for url, digest in files.items():
        if url.startswith(OURS):
            continue
        with tempfile.TemporaryDirectory() as tmp:
            try:
                got = mc.sha256(mc.download(url, Path(tmp)))
            except subprocess.CalledProcessError:
                errors.append(f"{url} cannot be downloaded")
                continue
        if got != digest:
            errors.append(f"{url} has SHA-256 {got}, not {digest}")
    if errors:
        raise SystemExit("\n".join(errors))


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("update").add_argument("directory", nargs="?", type=Path)
    commands.add_parser("check").add_argument("base")
    commands.add_parser("verify").add_argument("base", nargs="?")
    args = parser.parse_args()
    if args.command == "update":
        update(args.directory)
    elif args.command == "check":
        check(args.base)
    else:
        verify(args.base)


if __name__ == "__main__":
    main()
