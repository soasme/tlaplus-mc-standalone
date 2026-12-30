#!/usr/bin/env python3
"""Point registry.json at upstream's own release files: each version of a native
checker that upstream publishes and the registry does not list. Nothing is built
or copied.

point.py find
point.py check "TARGET..." OUT
point.py add FILE...

check downloads each file once, records its SHA-256 and, on the Linux it is for,
runs the smoke test with it. It runs upstream's programs, so it runs where there
is nothing to take. add merges what check wrote into registry.json, and into
rejected.json the files that are not listed, with the reason.
"""

import argparse
import fnmatch
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

import mc
import registry

# The checkers whose release files run as they are. TLC and Apalache need the Java
# runtime that our archives hold, tla-ts needs Node, and Statehound needs the
# wrapper that our archive adds.
NATIVE = [
    "manyan",
    "everystate",
    "tlx",
    "tla-rs",
    "warpspec",
    "tlc-rs",
    "bbcvc-tla-rs",
    "diodor",
    "dive",
    "fasttlc",
    "taehoon-tla-rs",
    "tlc-static",
    "irontla",
    "stla",
]
VERSION = re.compile(r"\d+\.\d+[\w.+-]*")
# Release files that the manifest does not name: older names, and targets that the
# current pin's release has no file of.
NAMES = {
    "manyan": {t: ["tpp-{version}-" + t + ".tar.gz"] for t in mc.RUNNERS},
    "irontla": {
        "linux-x86_64": ["irontla-{tag}-x86_64-linux"],
        "linux-arm64": ["irontla-{tag}-arm64-linux"],
        "macos-arm64": ["irontla-{tag}-arm64-darwin"],
        "macos-x86_64": ["irontla-{tag}-x86_64-darwin"],
    },
    "stla": {t: [f"stla-{t}.tar.gz"] for t in mc.RUNNERS},
    # Linux files that need a newer glibc than a build does.
    "tlx": {
        "linux-x86_64": ["tlx-x86_64-unknown-linux-gnu-{tag}.tar.gz"],
        "linux-arm64": ["tlx-aarch64-unknown-linux-gnu-{tag}.tar.gz"],
    },
    "tlc-rs": {
        "linux-x86_64": ["tlc-rs-{tag}-x86_64-unknown-linux-gnu.tar.gz"],
        "linux-arm64": ["tlc-rs-{tag}-aarch64-unknown-linux-gnu.tar.gz"],
    },
    "tla-rs": {"linux-x86_64": ["tla-linux-amd64"]},
    "fasttlc": {"linux-x86_64": ["fasttlc-x86_64-unknown-linux-gnu.tar.gz"]},
}
# The program's path in the archive, where the manifest does not say; "." for a
# release file that is the program.
PROGRAMS = {"irontla": ".", "stla": "stla", "tlc-static": "tlc"}


def rejected() -> dict[str, str]:
    """URL -> why it is not listed."""
    path = mc.ROOT / "rejected.json"
    return json.loads(path.read_text()) if path.exists() else {}


def names(checker_id: str, checker: dict, target: str) -> list[str]:
    """What the release file of the target may be called."""
    found = []
    if entry := checker.get("download", {}).get(target):
        found.append(entry["url"].rsplit("/", 1)[1])
    return found + NAMES.get(checker_id, {}).get(target, [])


def program(checker_id: str, checker: dict, name: str) -> str:
    if name.startswith("tpp-"):  # Manyan's first name
        return "tpp"
    if checker_id in PROGRAMS:
        return PROGRAMS[checker_id]
    entries = checker["download"].values()
    return next(e.get("program") or e["upstream_program"] for e in entries)


def files(checker_id: str, checker: dict, releases: list[dict]) -> list[dict]:
    """The release files of a checker, one for each version and target that has one."""
    found = []
    prefix = checker["tag"].rstrip("*")
    for release in releases:
        tag = release["tag_name"]
        version = tag.removeprefix(prefix)
        if release["draft"] or not fnmatch.fnmatchcase(tag, checker["tag"]):
            continue
        if not VERSION.fullmatch(version):
            continue
        assets = {a["name"] for a in release["assets"]}
        for target in mc.RUNNERS:
            for pattern in names(checker_id, checker, target):
                if (name := pattern.format(tag=tag, version=version)) in assets:
                    found.append(
                        {
                            "checker": checker_id,
                            "version": version,
                            "target": target,
                            "tag": tag,
                            "url": f"{checker['upstream']}/releases/download/{tag}/{name}",
                            "program": program(checker_id, checker, name),
                        }
                    )
                    break
    return found


def missing(found: list[dict], artifacts: list[dict], skip: dict[str, str]) -> list[dict]:
    """The files of a version and target that nothing lists: a listed one keeps the
    build it has."""
    keys = ("checker", "version", "target")
    listed = {tuple(a[k] for k in keys) for a in artifacts}
    return [f for f in found if tuple(f[k] for k in keys) not in listed and f["url"] not in skip]


def find() -> list[dict]:
    checkers, found = mc.manifest(), []
    for checker_id in NATIVE:
        repository = checkers[checker_id]["upstream"].removeprefix("https://github.com/")
        pages = mc.gh("api", "--paginate", "--slurp", f"repos/{repository}/releases?per_page=100")
        releases = [r for page in json.loads(pages) for r in page]
        found += files(checker_id, checkers[checker_id], releases)
    return missing(found, registry.load(), rejected())


def entry(item: dict, checker: dict, got: Path, run: bool) -> dict:
    """The registry entry of a downloaded file; runs the smoke test with it if run."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        if item["program"] == ".":
            form, path = "binary", ""
            exe = Path(shutil.copy(got, work / item["checker"]))
        else:
            form, path = "tar.gz", registry.member(got, item["program"])
            with tarfile.open(got) as tar:
                tar.extractall(work / "x", filter="data")
            exe = work / "x" / path
        exe.chmod(0o755)
        glibc = mc.glibc_floor(exe) if item["target"].startswith("linux") else ""
        if run:
            mc.smoke_program(exe, checker, work)
    return (
        {k: item[k] for k in ("checker", "version", "target", "commit")}
        | {"url": item["url"], "sha256": mc.sha256(got), "format": form, "path": path}
        | ({"glibc": glibc} if glibc else {})
        | {"run": checker["run"]}
    )


def check(targets: list[str], out: Path) -> None:
    """Writes to out the entry, or the reason against it, of each missing file of
    the targets."""
    checkers, refs, entries, errors = mc.manifest(), {}, [], {}
    for item in find():
        if item["target"] not in targets:
            continue
        checker = checkers[item["checker"]]
        if item["checker"] not in refs:
            refs[item["checker"]] = mc.remote_refs(checker["upstream"])
        item["commit"] = mc.tag_commit(refs[item["checker"]], item["tag"])
        with tempfile.TemporaryDirectory() as tmp:
            try:
                got = mc.download(item["url"], Path(tmp))
            except subprocess.CalledProcessError:
                print("not downloaded, to be tried again:", item["url"])
                continue
            try:
                # A Linux runner cannot run a macOS file: its hash and layout only.
                entries.append(entry(item, checker, got, item["target"].startswith("linux")))
                print("ok", item["url"])
            except subprocess.TimeoutExpired:  # a slow runner is not the file's fault
                print("timed out, to be tried again:", item["url"])
            except (Exception, SystemExit) as error:  # noqa: BLE001  one file, not the batch
                errors[item["url"]] = str(error)[:300]
                print("rejected", item["url"], errors[item["url"]])
        out.write_text(json.dumps({"entries": entries, "rejected": errors}))
    out.write_text(json.dumps({"entries": entries, "rejected": errors}))


def accept(entries: list[dict], artifacts: list[dict]) -> list[dict]:
    """The entries that may be added. A job that ran upstream's programs wrote them,
    so each must point at its own checker's releases and replace nothing."""
    checkers = mc.manifest()
    keys = ("checker", "version", "target")
    listed = {tuple(a[k] for k in keys) for a in artifacts}
    for e in entries:
        if e["checker"] not in NATIVE or e["target"] not in mc.RUNNERS:
            raise SystemExit(f"not a pointed checker and target: {e['url']}")
        if not e["url"].startswith(checkers[e["checker"]]["upstream"] + "/releases/download/"):
            raise SystemExit(f"{e['url']} is not a release file of {e['checker']}")
    return [e for e in entries if tuple(e[k] for k in keys) not in listed]


def hold_back(entries: list[dict], errors: dict[str, str]) -> tuple[list[dict], dict[str, str]]:
    """The entries to add and the files to reject. A macOS file is not run, so one
    of a release whose Linux file failed is not listed either."""
    failed = {url.rsplit("/", 1)[0] for url in errors if "linux" in url.rsplit("/", 1)[1]}
    held = {
        e["url"]: "its release's Linux file was rejected"
        for e in entries
        if e["target"].startswith("macos") and e["url"].rsplit("/", 1)[0] in failed
    }
    return [e for e in entries if e["url"] not in held], errors | held


def add(found: list[Path]) -> None:
    artifacts, skip = registry.load(), rejected()
    results = [json.loads(f.read_text()) for f in found]
    entries, errors = hold_back(
        [e for r in results for e in r["entries"]],
        {url: why for r in results for url, why in r["rejected"].items()},
    )
    registry.add(artifacts, accept(entries, artifacts))
    skip |= errors
    tag = json.loads(mc.gh("release", "view", "--json", "tagName"))["tagName"]
    registry.write(artifacts, mc.asset(tag, "index.json"), mc.ROOT / "registry.json")
    (mc.ROOT / "rejected.json").write_text(json.dumps(skip, indent=2, sort_keys=True) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("find")
    p = commands.add_parser("check")
    p.add_argument("targets")
    p.add_argument("out", type=Path)
    commands.add_parser("add").add_argument("files", nargs="+", type=Path)
    args = parser.parse_args()
    if args.command == "find":
        print(json.dumps(find(), indent=2))
    elif args.command == "check":
        check(args.targets.split(), args.out)
    else:
        add(args.files)


if __name__ == "__main__":
    main()
