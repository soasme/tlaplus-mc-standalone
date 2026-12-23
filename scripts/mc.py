#!/usr/bin/env python3
"""Plan, build, smoke-test and index the checkers of manifest.json.

mc.py plan [--base REV] [--checkers "a b"] [--targets "t u"]
mc.py build CHECKER TARGET
mc.py index TAG DIR
mc.py table
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNNERS = {
    # The oldest images GitHub offers, so that the binaries run on old systems too.
    "linux-x86_64": "ubuntu-22.04",
    "linux-arm64": "ubuntu-22.04-arm",
    "macos-arm64": "macos-15",
    "macos-x86_64": "macos-15-intel",
}
# A change under one of these rebuilds only that checker; under any other, all of them.
PER_CHECKER = re.compile(r"^(?:upstream/([^/]+)|recipes/([^/]+)\.sh)$")
# A change to these rebuilds nothing: no archive depends on them.
NO_BUILD = re.compile(
    r"\.md$|^tests/|^(LICENSE|\.shellcheckrc|pyproject\.toml|uv\.lock|\.editorconfig|\.gitignore)$"
    r"|^\.github/(dependabot\.yml|workflows/check\.yml)$"
)


def manifest() -> dict:
    return json.loads((ROOT / "manifest.json").read_text())


def git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def version(src: Path, tag_glob: str) -> str:
    """The pinned commit as a version: "1.2.3" on a tag, "1.2.3-4-gabc1234" past
    one, and "20260131-gabc1234" in a repository with no matching tag."""
    try:
        described = git(src, "describe", "--tags", "--match", tag_glob)
    except subprocess.CalledProcessError:
        day = git(src, "show", "-s", "--format=%cd", "--date=format:%Y%m%d", "HEAD")
        return f"{day}-g{git(src, 'rev-parse', '--short=7', 'HEAD')}"
    return described.removeprefix(tag_glob.rstrip("*"))


def changed_checkers(paths: list[str], known: list[str]) -> list[str]:
    hit = set()
    for path in paths:
        if match := PER_CHECKER.match(path):
            hit.add(match[1] or match[2])
        elif not NO_BUILD.search(path):
            return known
    return [c for c in known if c in hit]


def plan(base: str | None, only: str, targets: str) -> list[dict]:
    checkers = manifest()
    selected = only.split() or list(checkers)
    if unknown := set(selected) - set(checkers):
        raise SystemExit(f"unknown checkers: {' '.join(sorted(unknown))}")
    if base and not only:
        try:
            paths = git(ROOT, "diff", "--name-only", base, "HEAD").splitlines()
        except subprocess.CalledProcessError:
            pass  # the base is gone (a force push, a first push): build all
        else:
            selected = changed_checkers(paths, selected)
    return [
        {"checker": c, "target": t, "runner": RUNNERS[t], "toolchain": checkers[c]["toolchain"]}
        for c in selected
        for t in checkers[c]["targets"]
        if not targets.split() or t in targets.split()
    ]


def copy_licenses(src: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    found = [
        f
        for pattern in ("LICENSE*", "LICENCE*", "COPYING*", "NOTICE*", "THIRD*PARTY*")
        for f in src.glob(pattern)
    ]
    if not any(f.name.upper().startswith(("LICEN", "COPYING")) for f in found):
        raise SystemExit(f"no license file in {src}")
    for f in found:
        if f.is_dir():
            shutil.copytree(f, dest / f.name, dirs_exist_ok=True)
        else:
            shutil.copy(f, dest / f.name)


def copy_crate_licenses(src: Path, dest: Path) -> None:
    """The licenses of the crates a Rust binary links statically."""
    rustc = subprocess.check_output(["rustc", "-vV"], text=True)
    host = next(line.split()[1] for line in rustc.splitlines() if line.startswith("host:"))
    meta = json.loads(
        subprocess.check_output(
            ["cargo", "metadata", "--format-version", "1", "--locked", "--filter-platform", host],
            cwd=src,
        )
    )
    used = {node["id"] for node in meta["resolve"]["nodes"]}
    listing = []
    for package in meta["packages"]:
        if package["id"] not in used or package["source"] is None:
            continue
        name = f"{package['name']}-{package['version']}"
        listing.append(f"{name}: {package['license'] or 'see its license file'}")
        crate = Path(package["manifest_path"]).parent
        for f in [*crate.glob("LICEN*"), *crate.glob("COPYING*"), *crate.glob("NOTICE*")]:
            if f.is_file():
                (dest / name).mkdir(parents=True, exist_ok=True)
                shutil.copy(f, dest / name / f.name)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "CRATES.txt").write_text("\n".join(sorted(listing)) + "\n")


# What a Linux program may load: the C and C++ runtimes of every distribution.
LINUX_LIBRARIES = re.compile(r"lib(c|m|dl|rt|pthread|util|gcc_s|stdc\+\+|atomic)\.so|ld-linux")


def foreign_libraries(program: Path) -> list[str]:
    """The libraries a program loads that a user's machine may not have."""
    with program.open("rb") as f:
        magic = f.read(4)
    if magic == b"\x7fELF":
        dump = subprocess.check_output(["objdump", "-p", program], text=True)
        needed = re.findall(r"^\s*NEEDED\s+(\S+)", dump, re.MULTILINE)
        return [lib for lib in needed if not LINUX_LIBRARIES.match(lib)]
    if magic == b"\xcf\xfa\xed\xfe":  # Mach-O
        lines = subprocess.check_output(["otool", "-L", program], text=True).splitlines()[1:]
        needed = [line.split()[0] for line in lines]
        # @executable_path/../lib/ is the archive's own lib/.
        allowed = ("/usr/lib/", "/System/", "@executable_path/../lib/")
        return [lib for lib in needed if not lib.startswith(allowed)]
    return []


def check_portable(pkg: Path) -> None:
    """The smoke test runs where the build ran, so it cannot miss a library that
    the build installed. jre/ and node/ are their vendors' own distributions."""
    for program in sorted([*pkg.glob("bin/*"), *pkg.glob("lib/*")]):
        if program.is_file() and (libraries := foreign_libraries(program)):
            raise SystemExit(f"{program.name} needs {' '.join(libraries)}")


def smoke(archive: Path, checker: dict, checker_id: str) -> None:
    """Unpacks the archive somewhere else and checks the two smoke configs with it,
    with no JAVA_HOME and a bare PATH: the archive must bring what it needs."""
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(archive) as tar:
            tar.extractall(tmp, filter="tar")
        exe = Path(tmp) / checker_id / "bin" / checker_id
        for case, pattern in checker["smoke"].items():
            work = Path(tmp) / case
            shutil.copytree(ROOT / "smoke", work)
            values = {"config": f"{case}.cfg", "module": "Smoke.tla", "tmp": str(work / "states")}
            args = [a.format(**values) for a in checker["run"]]
            done = subprocess.run(
                [exe, *args],
                check=False,  # a violation exits non-zero
                cwd=work,
                env={"PATH": "/usr/bin:/bin", "HOME": tmp},
                capture_output=True,
                text=True,
                timeout=600,
            )
            output = done.stdout + done.stderr
            failed = (done.returncode == 0) != (case == "pass")
            if failed or not re.search(pattern, output):
                raise SystemExit(
                    f"smoke {case}: exit {done.returncode}, wanted /{pattern}/\n{output}"
                )
            print(f"smoke {case}: ok (exit {done.returncode})")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(checker_id: str, target: str) -> Path:
    checker = manifest()[checker_id]
    src = ROOT / "upstream" / checker_id
    if "version_file" in checker:  # upstream releases it without a git tag
        released = json.loads((src / checker["version_file"]).read_text())["version"]
        pinned = f"{released}-g{git(src, 'rev-parse', '--short=7', 'HEAD')}"
    else:
        pinned = version(src, checker["tag"])
    out = ROOT / "dist"
    pkg = out / "pkg" / checker_id
    shutil.rmtree(pkg, ignore_errors=True)
    (pkg / "bin").mkdir(parents=True)
    env = os.environ | {
        "SRC": str(src),
        "PKG": str(pkg),
        "TARGET": target,
        "VERSION": pinned,
        "MACOSX_DEPLOYMENT_TARGET": "12.0",
    }
    subprocess.run(
        ["bash", "-euxo", "pipefail", ROOT / "recipes" / f"{checker_id}.sh"], check=True, env=env
    )
    (pkg / "bin" / checker_id).chmod(0o755)
    copy_licenses(src, pkg / "licenses")
    if checker["toolchain"] == "rust":
        copy_crate_licenses(src, pkg / "licenses" / "crates")
    check_portable(pkg)
    info = {
        "checker": checker_id,
        "version": pinned,
        "target": target,
        "upstream": checker["upstream"],
        "commit": git(src, "rev-parse", "HEAD"),
        "license": checker["license"],
        "run": checker["run"],
    }
    (pkg / "checker.json").write_text(json.dumps(info, indent=2) + "\n")
    name = f"{checker_id}-{pinned}-{target}"
    archive = out / f"{name}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(pkg, arcname=checker_id)
    smoke(archive, checker, checker_id)
    (out / f"{name}.json").write_text(json.dumps(info) + "\n")
    return archive


def index(tag: str, directory: Path, repository: str) -> None:
    """Writes index.json, manifest.json and SHA256SUMS for the archives in directory."""
    built = [
        (json.loads(f.read_text()), f.with_name(f.name.removesuffix(".json") + ".tar.gz"))
        for f in sorted(directory.glob("*.json"))
    ]
    if not built:
        raise SystemExit(f"nothing built in {directory}")
    base = f"https://github.com/{repository}/releases/download/{tag}"
    artifacts, resolved = [], {}
    static = manifest()
    for info, archive in built:
        digest = sha256(archive)
        artifacts.append(
            {k: info[k] for k in ("checker", "version", "target")}
            | {"url": f"{base}/{archive.name}", "sha256": digest}
        )
        entry = static[info["checker"]]
        resolved[info["checker"]] = {
            k: entry[k] for k in ("name", "upstream", "license", "run")
        } | {"version": info["version"], "commit": info["commit"]}
    for f in directory.glob("*.json"):
        f.unlink()
    (directory / "index.json").write_text(
        json.dumps({"release": tag, "artifacts": artifacts}, indent=2) + "\n"
    )
    (directory / "manifest.json").write_text(json.dumps(resolved, indent=2) + "\n")
    # Every archive, the source of the GPL checkers included.
    sums = [f"{sha256(f)}  {f.name}\n" for f in sorted(directory.glob("*.tar.gz"))]
    (directory / "SHA256SUMS").write_text("".join(sums))


TABLE_START, TABLE_END = "<!-- checkers -->\n", "<!-- /checkers -->\n"


def table(document: str) -> str:
    """The document with its checker table rewritten from the manifest."""
    rows = [
        "| Checker | Id | License | " + " | ".join(RUNNERS) + " |",
        "| --- | --- | --- |" + " --- |" * len(RUNNERS),
    ]
    for checker_id, c in sorted(manifest().items(), key=lambda item: item[1]["name"].lower()):
        cells = [f"[{c['name']}]({c['upstream']})", f"`{checker_id}`", c["license"]]
        cells += ["yes" if t in c["targets"] else "no" for t in RUNNERS]
        rows.append("| " + " | ".join(cells) + " |")
    head, rest = document.split(TABLE_START)
    tail = rest.split(TABLE_END)[1]
    return head + TABLE_START + "\n".join(rows) + "\n" + TABLE_END + tail


def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("plan")
    p.add_argument("--base")
    p.add_argument("--checkers", default="")
    p.add_argument("--targets", default="")
    p = commands.add_parser("build")
    p.add_argument("checker")
    p.add_argument("target", choices=RUNNERS)
    p = commands.add_parser("index")
    p.add_argument("tag")
    p.add_argument("directory", type=Path)
    commands.add_parser("table", help="rewrite the table of docs/checkers.md")
    args = parser.parse_args()
    if args.command == "plan":
        print(json.dumps(plan(args.base, args.checkers, args.targets)))
    elif args.command == "build":
        print(build(args.checker, args.target))
    elif args.command == "table":
        page = ROOT / "docs" / "checkers.md"
        page.write_text(table(page.read_text()))
    else:
        index(args.tag, args.directory, os.environ["GITHUB_REPOSITORY"])


if __name__ == "__main__":
    main()
