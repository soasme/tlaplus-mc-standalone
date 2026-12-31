#!/usr/bin/env python3
"""Plan, build, smoke-test and index the checkers of manifest.json, and move their pins.

mc.py outdated [CHECKER...]
mc.py bump CHECKER COMMIT [TAG]
mc.py verify [--base REV] [--branch NAME]
mc.py plan [--base REV] [--checkers "a b"] [--targets "t u"]
mc.py plan --release TAG [--rebuild "a b"]
mc.py clone CHECKER
mc.py build CHECKER TARGET
mc.py reuse TAG DIR
mc.py index [--backfill] TAG DIR
mc.py versions DIR
mc.py unlisted
mc.py table
"""

import argparse
import fnmatch
import functools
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
# A change under one of these rebuilds only that checker; under any other, SAMPLE.
PER_CHECKER = re.compile(r"^(?:recipes|wrappers)/([^/]+)\.sh$")
# A change to these rebuilds nothing: no archive depends on them.
NO_BUILD = re.compile(
    r"\.md$|^tests/|^(scripts/(registry|backfill|point)\.py|registry\.json|rejected\.json|skipped\.json|backfill\.json|LICENSE|\.shellcheckrc|pyproject\.toml|uv\.lock|\.editorconfig|\.gitignore)$"
    r"|^\.github/(dependabot\.yml|actionlint\.yaml|workflows/(check|bump|registry|backfill|point)\.yml)$"
)


def manifest(rev: str | None = None) -> dict:
    """The manifest of the working tree, or of a commit."""
    if rev:
        return json.loads(git(ROOT, "show", f"{rev}:manifest.json"))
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


def remote_refs(url: str) -> dict[str, str]:
    lines = git(ROOT, "ls-remote", url).splitlines()
    return {ref: sha for sha, ref in (line.split("\t") for line in lines)}


def tag_commit(refs: dict[str, str], tag: str) -> str | None:
    """The commit a tag points to: an annotated tag lists it as "^{}"."""
    ref = f"refs/tags/{tag}"
    return refs.get(ref + "^{}", refs.get(ref))


def moved(checker_id: str, tag: str, commit: str | None, pinned: str) -> str:
    where = f"to {commit[:7]}" if commit else "away"
    return f"{checker_id}: upstream moved the tag {tag} {where}, and the pin is {pinned[:7]}"


def held_at(checker: dict, commit: str) -> bool:
    """Whether commit is the one that a "held" version, such as "1.8.0-pre+26dcc43",
    names after its "+"."""
    return commit.startswith(checker["held"].partition("+")[2] or "-")


def release_key(tag: str, checker: dict) -> tuple | None:
    """Orders the release tags of a checker. None for a tag that is not a release:
    another pattern, or a pre-release such as "v1.5.0rc1" unless "prereleases" is set."""
    glob = checker["tag"]
    match = re.fullmatch(r"(\d+(?:\.\d+)*)(.*)", tag.removeprefix(glob.rstrip("*")))
    if not fnmatch.fnmatchcase(tag, glob) or not match:
        return None
    numbers, suffix = match.groups()
    if suffix and not checker.get("prereleases"):
        return None
    return tuple(map(int, numbers.split("."))), not suffix, suffix


def latest(checker: dict, refs: dict[str, str]) -> tuple[str | None, str]:
    """What the pin should be: the newest release tag and its commit, or the
    default branch of an upstream that has no release tag."""
    tags = [ref.removeprefix("refs/tags/") for ref in refs if ref.startswith("refs/tags/")]
    releases = [(key, t) for t in tags if (key := release_key(t.removesuffix("^{}"), checker))]
    pinned = checker.get("version")
    if not releases:
        if pinned:
            raise ValueError(f"the upstream has no release tag, but {pinned} is pinned")
        return None, refs["HEAD"]
    key, tag = max(releases)
    tag = tag.removesuffix("^{}")
    if pinned and (old := release_key(pinned, checker)) and key < old:
        raise ValueError(f"the newest release tag, {tag}, is older than {pinned}")
    return tag, refs.get(f"refs/tags/{tag}^{{}}", refs[f"refs/tags/{tag}"])


def pin(checker_id: str, rev: str | None = None) -> str:
    """The pinned commit of a checker, or "" if rev has none."""
    return manifest(rev).get(checker_id, {}).get("commit", "")


def clone(checker_id: str) -> None:
    """Clones the upstream into upstream/<id> at the pinned commit, with the history
    and the tags that `git describe` needs."""
    checker = manifest()[checker_id]
    src = ROOT / "upstream" / checker_id
    shutil.rmtree(src, ignore_errors=True)
    subprocess.run(["git", "clone", "-q", "--no-checkout", checker["upstream"], src], check=True)
    # A pinned commit may have left every branch and tag.
    git(src, "fetch", "-q", "origin", checker["commit"])
    git(src, "checkout", "-q", checker["commit"])


def outdated(only: list[str]) -> None:
    """Prints "checker commit tag" for each pin to move, with "-" for no tag."""
    checkers = manifest()
    errors = []
    for checker_id in only or checkers:
        checker = checkers[checker_id]
        if "held" in checker:  # a person moves this pin
            continue
        try:
            tag, commit = latest(checker, remote_refs(checker["upstream"]))
        except (ValueError, subprocess.CalledProcessError) as error:
            errors.append(f"{checker_id}: {error}")
            continue
        if commit != pin(checker_id) or (tag and tag != checker.get("version")):
            try:  # a tag can come before its release files
                for url in release_urls(checker, tag).values() if tag else []:
                    curl("-I", "-o", os.devnull, url)
            except subprocess.CalledProcessError:
                errors.append(f"{checker_id}: {tag} has no {url} yet")
                continue
            print(checker_id, commit, tag or "-")
    if errors:
        raise SystemExit("\n".join(errors))


def bump(checker_id: str, commit: str, tag: str | None) -> None:
    """Writes the pin and its tag to the manifest, and stages it."""
    checkers = manifest()
    checkers[checker_id]["commit"] = commit
    if tag:
        checkers[checker_id]["version"] = tag
        with tempfile.TemporaryDirectory() as tmp:
            for target, url in release_urls(checkers[checker_id], tag).items():
                got = download(url, Path(tmp))
                checkers[checker_id]["download"][target]["sha256"] = sha256(got)
    (ROOT / "manifest.json").write_text(json.dumps(checkers, indent=2) + "\n")
    git(ROOT, "add", "manifest.json")


def without_version(checkers: dict, checker_id: str) -> dict:
    """checkers less what a bump of checker_id writes."""
    entry = {k: v for k, v in checkers[checker_id].items() if k not in ("commit", "version")}
    if "download" in entry:
        entry["download"] = {t: d | {"sha256": ""} for t, d in entry["download"].items()}
    return checkers | {checker_id: entry}


def verify(base: str | None, branch: str) -> None:
    """Checks that each pin that moved since base is the commit of its release tag,
    and that a bump/<checker> branch moves nothing else."""
    checkers = manifest()
    old, changed = {}, list(checkers)
    if base:
        base = git(ROOT, "merge-base", base, "HEAD")
        old = manifest(base)
        changed = [c for c in checkers if old.get(c) != checkers[c]]
    if branch.startswith("bump/"):
        checker_id = branch.removeprefix("bump/")
        if not base:
            raise SystemExit("a bump branch needs --base")
        paths = set(git(ROOT, "diff", "--name-only", base, "HEAD").splitlines())
        if paths - {"manifest.json"} or without_version(old, checker_id) != without_version(
            checkers, checker_id
        ):
            raise SystemExit(f"{branch} may change only the pin and the version of {checker_id}")
    errors = []
    for checker_id in changed:
        checker = checkers[checker_id]
        if "held" in checker:
            if not held_at(checker, pin(checker_id)):
                errors.append(f"{checker_id}: {checker['held']} is not the pin {pin(checker_id)}")
        elif tag := checker.get("version"):
            commit = tag_commit(remote_refs(checker["upstream"]), tag)
            if commit != pin(checker_id):
                errors.append(moved(checker_id, tag, commit, pin(checker_id)))
        elif base and pin(checker_id, base) != pin(checker_id):
            tag, _ = latest(checker, remote_refs(checker["upstream"]))
            if tag:
                errors.append(f"{checker_id}: the manifest needs the release tag as its version")
    if errors:
        raise SystemExit("\n".join(errors))


# What a change to the scripts or the shared workflows builds, in place of every
# checker: one fetched, one built from source and one with a Java runtime.
# The exit status of a violation, where it is 0: the exit status alone then tells a
# pass from a violation for no one.
QUIRK = "violation_exit_code"
SAMPLE = ["manyan", "tla-mc", "apalache"]


def pointed(checker: dict, target: str) -> bool:
    """Whether registry.json points at upstream's file of the target, and nothing
    builds it."""
    return checker.get("download", {}).get(target, {}).get("point", False)


def without_pointed(checker: dict | None) -> dict | None:
    """The entry less what no build depends on: the files of the pointed targets."""
    if not checker or "download" not in checker:
        return checker
    rest = {k: v for k, v in checker.items() if k != "download"}
    download = {t: d for t, d in checker["download"].items() if not d.get("point")}
    return rest | ({"download": download} if download else {})


def changed_checkers(paths: list[str], old: dict, new: dict, shared: bool = True) -> list[str]:
    """The checkers that the paths change. With shared, a path that no one checker
    owns changes the ones in SAMPLE."""
    known = list(new)
    hit = set()
    for path in paths:
        if path == "wrappers/violation-exit.sh":
            hit.update(c for c in known if (ROOT / "wrappers" / f"{c}.sh").is_file())
        elif path == "manifest.json":
            for c in known:
                before, after = without_pointed(old.get(c)), without_pointed(new[c])
                # A base from before the manifest held the commits: they are not news.
                if before is not None and after and "commit" not in before:
                    after = {k: v for k, v in after.items() if k != "commit"}
                if before != after:
                    hit.add(c)
        elif match := PER_CHECKER.match(path):
            hit.add(match[1])
        elif shared and not NO_BUILD.search(path):
            hit.update(SAMPLE)
    return [c for c in known if c in hit]


def since(release: str, rebuild: str) -> str:
    """The checkers that a release after this one has to build: those whose manifest
    entry or recipe changed, and those in rebuild ("all" for every one)."""
    checkers = manifest()
    if rebuild == "all":
        return " ".join(checkers)
    paths = git(ROOT, "diff", "--name-only", release, "HEAD").splitlines()
    old = manifest(release)
    # A release of before the manifest held the commits names them in its own manifest.
    if any("commit" not in entry for entry in old.values()):
        built = asset(release, "manifest.json")
        for checker_id, entry in old.items():
            if "commit" not in entry and checker_id in built:
                entry["commit"] = built[checker_id]["commit"]
    changed = changed_checkers(paths, old, checkers, shared=False)
    return " ".join(dict.fromkeys([*changed, *rebuild.split()]))


def plan(base: str | None, only: str, targets: str) -> list[dict]:
    checkers = manifest()
    selected = only.split() or list(checkers)
    if unknown := set(selected) - set(checkers):
        raise SystemExit(f"unknown checkers: {' '.join(sorted(unknown))}")
    if base and not only:
        try:
            base = git(ROOT, "merge-base", base, "HEAD")
            paths = git(ROOT, "diff", "--name-only", base, "HEAD").splitlines()
            old = manifest(base)
        except subprocess.CalledProcessError:
            pass  # the base is gone (a force push, a first push): build all
        else:
            selected = changed_checkers(paths, old, checkers)
    return [
        {
            "checker": c,
            "target": t,
            "runner": RUNNERS[t],
            "toolchain": checkers[c]["toolchain"],
            "fetch": t in checkers[c].get("download", {}),
        }
        for c in selected
        for t in checkers[c]["targets"]
        if (not targets.split() or t in targets.split()) and not pointed(checkers[c], t)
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
    command = ["cargo", "metadata", "--format-version", "1", "--filter-platform", host]
    # An upstream may commit no Cargo.lock, and a fetched target builds none.
    if (src / "Cargo.lock").is_file():
        command.append("--locked")
    meta = json.loads(subprocess.check_output(command, cwd=src))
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


def release_urls(checker: dict, tag: str) -> dict[str, str]:
    """The upstream release file of each target that is fetched and not built."""
    version = tag.removeprefix(checker["tag"].rstrip("*"))
    return {
        target: entry["url"].format(tag=tag, version=version)
        for target, entry in checker.get("download", {}).items()
    }


def curl(*args: str) -> None:
    subprocess.run(["curl", "-fsSL", "--retry", "3", *args], check=True)


def download(url: str, directory: Path) -> Path:
    path = directory / url.rsplit("/", 1)[1]
    curl("-o", str(path), url)
    return path


def wrap_program(pkg: Path, checker_id: str) -> None:
    """Keep the native program beside a launcher that recognizes invariant failures."""
    wrapper = ROOT / "wrappers" / f"{checker_id}.sh"
    if not wrapper.is_file():
        return
    exe = pkg / "bin" / checker_id
    exe.rename(exe.with_name(f"{checker_id}-native"))
    shutil.copy(wrapper, exe)
    exe.chmod(0o755)
    (pkg / "lib").mkdir(exist_ok=True)
    shutil.copy(ROOT / "wrappers" / "violation-exit.sh", pkg / "lib")


def take_program(download: Path, program: str, pkg: Path, checker_id: str) -> None:
    """Copies the program out of an upstream release, and the license files beside
    it. program is its path in the archive, under the archive's one directory if
    there is one, or "." for a release file that is the program."""
    if program == ".":
        shutil.copy(download, pkg / "bin" / checker_id)
        return
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(download) as tar:
            tar.extractall(tmp, filter="data")
        root = Path(tmp)
        if len(entries := list(root.iterdir())) == 1 and entries[0].is_dir():
            root = entries[0]
        shutil.copy(root / program, pkg / "bin" / checker_id)
        for f in root.iterdir():
            if re.match(r"(?i)licen|copying|notice|third.?party", f.name):
                copy = shutil.copytree if f.is_dir() else shutil.copy
                (pkg / "licenses" / "upstream").mkdir(parents=True, exist_ok=True)
                copy(f, pkg / "licenses" / "upstream" / f.name)


# The newest glibc that a downloaded program may ask for: what the built ones ask for.
GLIBC = (2, 34)


def glibc_floor(program: Path) -> str:
    """The oldest glibc that a program runs on, or "" for one that needs none."""
    with program.open("rb") as f:
        if f.read(4) != b"\x7fELF":
            return ""
    dump = subprocess.check_output(["objdump", "-p", program], text=True)
    needed = [tuple(map(int, v)) for v in re.findall(r"GLIBC_(\d+)\.(\d+)", dump)]
    return ".".join(map(str, max(needed))) if needed else ""


def newer_glibc(program: Path) -> str:
    """The glibc version a program needs, if it is newer than GLIBC."""
    floor = glibc_floor(program)
    return floor if floor and tuple(map(int, floor.split("."))) > GLIBC else ""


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
        smoke_program(Path(tmp) / checker_id / "bin" / checker_id, checker, Path(tmp))


def smoke_program(exe: Path, checker: dict, tmp: Path) -> None:
    """Checks the two smoke configs with exe, in tmp."""
    for case, pattern in checker["smoke"].items():
        work = tmp / case
        shutil.copytree(ROOT / "smoke", work)
        values = {"config": f"{case}.cfg", "module": "Smoke.tla", "tmp": str(work / "states")}
        args = [a.format(**values) for a in checker["run"]]
        done = subprocess.run(
            [exe, *args],
            check=False,  # a violation exits non-zero
            cwd=work,
            env={"PATH": "/usr/bin:/bin", "HOME": str(tmp)},
            capture_output=True,
            text=True,
            timeout=600,
        )
        output = done.stdout + done.stderr
        # An old TLC exits 0 on a violation too: its pin says so, and registry.json with it.
        zero = case == "pass" or checker.get(QUIRK) == 0
        failed = (done.returncode == 0) != zero
        if failed or not re.search(pattern, output):
            raise SystemExit(f"smoke {case}: exit {done.returncode}, wanted /{pattern}/\n{output}")
        print(f"smoke {case}: ok (exit {done.returncode})")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(checker_id: str, target: str) -> Path:
    checker = manifest()[checker_id]
    src = ROOT / "upstream" / checker_id
    head = git(src, "rev-parse", "HEAD")
    if "snapshot" in checker:  # backfill.py's, of a rolling release
        pinned = checker["snapshot"]
    elif "held" in checker:
        if not held_at(checker, head):
            raise SystemExit(
                f"{checker_id}: upstream/{checker_id} is at {head}, not {checker['held']}"
            )
        pinned = checker["held"]
    elif tag := checker.get("version"):
        released = git(src, "rev-parse", f"refs/tags/{tag}^{{commit}}")
        if released != head:
            raise SystemExit(moved(checker_id, tag, released, head))
        pinned = tag.removeprefix(checker["tag"].rstrip("*"))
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
    fetch = checker.get("download", {}).get(target)
    with tempfile.TemporaryDirectory() as tmp:
        if fetch:
            url = release_urls(checker, checker["version"])[target]
            got = download(url, Path(tmp))
            if sha256(got) != fetch["sha256"]:
                raise SystemExit(f"{url} has SHA-256 {sha256(got)}, not {fetch['sha256']}")
            env["DOWNLOAD"] = str(got)
        if fetch and "program" in fetch:
            take_program(got, fetch["program"], pkg, checker_id)
        else:
            # An upstream's own build may need another recipe than the source does.
            release = ROOT / "recipes" / f"{checker_id}-release.sh"
            recipe = (
                release if fetch and release.exists() else release.with_name(f"{checker_id}.sh")
            )
            subprocess.run(["bash", "-euxo", "pipefail", recipe], check=True, env=env)
    (pkg / "bin" / checker_id).chmod(0o755)
    wrap_program(pkg, checker_id)
    copy_licenses(src, pkg / "licenses")
    if checker["toolchain"] == "rust":
        copy_crate_licenses(src, pkg / "licenses" / "crates")
    check_portable(pkg)
    if fetch:
        for program in sorted([*pkg.glob("bin/*"), *pkg.glob("lib/*")]):
            if program.is_file() and (glibc := newer_glibc(program)):
                raise SystemExit(f"{program.name} needs glibc {glibc}: build {target} instead")
    info = {
        "checker": checker_id,
        "version": pinned,
        "target": target,
        "upstream": checker["upstream"],
        "commit": git(src, "rev-parse", "HEAD"),
        "license": checker["license"],
        "run": checker["run"],
    } | {k: checker[k] for k in (QUIRK,) if k in checker}
    (pkg / "checker.json").write_text(json.dumps(info, indent=2) + "\n")
    name = f"{checker_id}-{pinned}-{target}"
    archive = out / f"{name}.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(pkg, arcname=checker_id)
    smoke(archive, checker, checker_id)
    (out / f"{name}.json").write_text(json.dumps(info) + "\n")
    return archive


def extract_jar(info: dict, archive: Path, base: str) -> dict:
    """Puts TLC's jar beside its archive, with its checksum and license, under
    names that carry the upstream commit. Returns the jar's entry of index.json."""
    name = f"tla2tools-{info['commit'][:12]}"
    jar = archive.with_name(f"{name}.jar")
    with tarfile.open(archive) as tar:
        for member, path in (
            ("tlc/lib/tla2tools.jar", jar),
            ("tlc/licenses/LICENSE", archive.with_name(f"{name}-LICENSE")),
        ):
            with tar.extractfile(member) as f:  # ty: ignore[invalid-context-manager]
                path.write_bytes(f.read())
    digest = sha256(jar)
    archive.with_name(f"{jar.name}.sha256").write_text(f"{digest}  {jar.name}\n")
    return {"commit": info["commit"], "url": f"{base}/{jar.name}", "sha256": digest}


# A release copies these from the release named, not from the latest one, so that the
# names they have keep the same archive. Remove one when its pin moves.
KEPT = {"tlc": "20261229"}


def reuse(release: str, directory: Path) -> None:
    """Takes into directory, from the release, each checker and target of the manifest
    that was not built there: its archive, and its source archive if it has one.
    A checker in KEPT comes from the release named there."""
    directory.mkdir(exist_ok=True)
    built = [json.loads(f.read_text()) for f in directory.glob("*.json")]
    have = {(info["checker"], info["target"]) for info in built}

    @functools.cache
    def published(tag: str) -> tuple[dict, dict, dict]:
        index, resolved = asset(tag, "index.json"), asset(tag, "manifest.json")
        listed = json.loads(gh("release", "view", tag, "--json", "assets"))["assets"]
        artifacts = [a for a in index["artifacts"] if "alias_of" not in a]
        old = {(a["checker"], a["target"]): a for a in artifacts}
        return old, resolved, {a["name"]: a["url"] for a in listed}

    for checker_id, checker in manifest().items():
        source_release = KEPT.get(checker_id, release)
        for target in checker["targets"]:
            if (checker_id, target) in have:
                continue
            old, resolved, urls = published(source_release)
            found = old.get((checker_id, target))
            same = found and resolved[checker_id]["commit"] == checker["commit"]
            # An archive built before the target was pointed stays until the pin moves.
            if not same and pointed(checker, target):
                continue
            if not same:
                raise SystemExit(f"{checker_id} {target} is not built, and not in {source_release}")
            archive = download(found["url"], directory)
            if sha256(archive) != found["sha256"]:
                raise SystemExit(f"{found['url']} does not have SHA-256 {found['sha256']}")
            with tarfile.open(archive) as tar:
                info = tar.extractfile(f"{checker_id}/checker.json").read()  # ty: ignore[missing-union-attribute]
            archive.with_name(archive.name.removesuffix(".tar.gz") + ".json").write_bytes(info)
            source = f"{checker_id}-{found['version']}-source.tar.gz"
            if source in urls and not (directory / source).exists():
                download(urls[source], directory)


def index(tag: str, directory: Path, repository: str, backfill: bool = False) -> None:
    """Writes index.json, manifest.json and SHA256SUMS for the archives in
    directory, and takes TLC's jar out of its linux-x86_64 archive. A backfill
    holds older versions, several of a checker: it has no jar and no aliases."""
    built = [
        (json.loads(f.read_text()), f.with_name(f.name.removesuffix(".json") + ".tar.gz"))
        for f in sorted(directory.glob("*.json"))
    ]
    if not built:
        raise SystemExit(f"nothing built in {directory}")
    base = f"https://github.com/{repository}/releases/download/{tag}"
    artifacts, resolved, jar = [], {}, {}
    static = manifest()
    for info, archive in built:
        digest = sha256(archive)
        artifacts.append(
            {k: info[k] for k in ("checker", "version", "target", "commit")}
            | {"url": f"{base}/{archive.name}", "sha256": digest}
            | {k: info[k] for k in (QUIRK,) if k in info}
        )
        entry = static[info["checker"]]
        resolved[info["checker"]] = {
            k: entry[k] for k in ("name", "upstream", "license", "run")
        } | {"version": info["version"], "commit": info["commit"]}
        # Each target builds its own jar: the release holds one of them.
        if (info["checker"], info["target"]) == ("tlc", "linux-x86_64") and not backfill:
            jar = {"jar": extract_jar(info, archive, base)}
    # Other names of a version, after the real ones: a client takes the first match.
    artifacts += [
        a | {"version": alias, "alias_of": a["version"]}
        for a in artifacts
        for alias in static[a["checker"]].get("aliases", [])
        if not backfill
    ]
    for f in directory.glob("*.json"):
        f.unlink()
    (directory / "index.json").write_text(
        json.dumps({"release": tag, "artifacts": artifacts} | jar, indent=2) + "\n"
    )
    (directory / "manifest.json").write_text(json.dumps(resolved, indent=2) + "\n")
    # Every archive, the source of the GPL checkers included.
    sums = [f"{sha256(f)}  {f.name}\n" for f in sorted(directory.glob("*.tar.gz"))]
    (directory / "SHA256SUMS").write_text("".join(sums))


def add_releases(previous: dict, indexes: list[dict], releases: list[str]) -> dict:
    """versions.json: the builds of previous and of each index.json. releases names
    those that exist, oldest first; the builds of any other release are dropped."""
    found: dict = {}  # checker -> version -> release -> target -> sha256

    def builds(checker: str, version: str) -> dict:
        return found.setdefault(checker, {}).setdefault(version, {})

    for checker, versions in previous.get("checkers", {}).items():
        for version, entries in versions.items():
            for entry in entries:
                if entry["release"] in releases:
                    builds(checker, version)[entry["release"]] = entry["sha256"]
    for index in indexes:
        for a in index["artifacts"]:
            release = builds(a["checker"], a["version"]).setdefault(index["release"], {})
            release[a["target"]] = a["sha256"]
    checkers = {
        checker: {
            version: [
                {"release": r, "sha256": by_release[r]}
                for r in sorted(by_release, key=releases.index, reverse=True)
            ]
            for version, by_release in sorted(versions.items())
        }
        for checker, versions in sorted(found.items())
    }
    return {"format": 1, "release": releases[-1], "checkers": checkers}


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def asset(tag: str, name: str) -> dict:
    return json.loads(gh("release", "download", tag, "--pattern", name, "--output", "-"))


def listed_releases(versions: dict) -> set[str]:
    """The releases that a versions.json lists."""
    return {
        entry["release"]
        for checker in versions.get("checkers", {}).values()
        for entries in checker.values()
        for entry in entries
    }


def unlisted() -> list[str]:
    """What the latest release does not serve: the published releases that its
    versions.json does not list, such as a backfill, and "registry.json" if the
    repository's lists or skips more than its does. The next release adds them. A prerelease
    holds no archive of ours, such as the mirror of a jar, so none is missing."""
    fields = "tagName,isLatest,isPrerelease"
    listed = json.loads(
        gh("release", "list", "--exclude-drafts", "--limit", "10000", "--json", fields)
    )
    latest_tag = next(r["tagName"] for r in listed if r["isLatest"])
    known = listed_releases(asset(latest_tag, "versions.json"))
    found = [r["tagName"] for r in listed if not r["isPrerelease"] and r["tagName"] not in known]
    keys = ("checker", "version", "target", "sha256")
    theirs = asset(latest_tag, "registry.json")
    ours = json.loads((ROOT / "registry.json").read_text())
    served = {tuple(a[k] for k in keys) for a in theirs["artifacts"]}
    # A skipped version that the release lists has left its list: that is no news.
    told = theirs.get("skipped", []) + theirs["artifacts"]
    known_skips = {(a["checker"], a["version"]) for a in told}
    if any(tuple(a[k] for k in keys) not in served for a in ours["artifacts"]) or any(
        (s["checker"], s["version"]) not in known_skips for s in ours.get("skipped", [])
    ):
        found.append("registry.json")
    return found


def versions(directory: Path) -> None:
    """Writes versions.json beside the index.json of a release about to be published:
    the latest release's versions.json, plus every release that it does not list."""
    new = json.loads((directory / "index.json").read_text())
    fields = "tagName,publishedAt,isLatest"
    listed = json.loads(
        gh("release", "list", "--exclude-drafts", "--limit", "10000", "--json", fields)
    )
    tags = [r["tagName"] for r in sorted(listed, key=lambda r: r["publishedAt"])]
    previous = {}
    for r in listed:
        if r["isLatest"]:
            assets = json.loads(gh("release", "view", r["tagName"], "--json", "assets"))["assets"]
            if any(a["name"] == "versions.json" for a in assets):
                previous = asset(r["tagName"], "versions.json")
    known = listed_releases(previous)
    indexes = [asset(tag, "index.json") for tag in tags if tag not in known]
    result = add_releases(previous, [*indexes, new], [*tags, new["release"]])
    (directory / "versions.json").write_text(json.dumps(result, indent=2) + "\n")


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
    p = commands.add_parser("outdated")
    p.add_argument("checkers", nargs="*")
    p = commands.add_parser("bump")
    p.add_argument("checker")
    p.add_argument("commit")
    p.add_argument("tag", nargs="?")
    p = commands.add_parser("verify")
    p.add_argument("--base")
    p.add_argument("--branch", default="")
    p = commands.add_parser("plan")
    p.add_argument("--base")
    p.add_argument("--checkers", default="")
    p.add_argument("--targets", default="")
    p.add_argument("--release")
    p.add_argument("--rebuild", default="")
    commands.add_parser("clone").add_argument("checker")
    p = commands.add_parser("reuse")
    p.add_argument("tag")
    p.add_argument("directory", type=Path)
    p = commands.add_parser("build")
    p.add_argument("checker")
    p.add_argument("target", choices=RUNNERS)
    p = commands.add_parser("index")
    p.add_argument("tag")
    p.add_argument("directory", type=Path)
    p.add_argument("--backfill", action="store_true")
    p = commands.add_parser("versions")
    p.add_argument("directory", type=Path)
    commands.add_parser("unlisted")
    commands.add_parser("table", help="rewrite the table of docs/checkers.md")
    args = parser.parse_args()
    if args.command == "outdated":
        outdated(args.checkers)
    elif args.command == "bump":
        bump(args.checker, args.commit, args.tag)
    elif args.command == "verify":
        verify(args.base, args.branch)
    elif args.command == "plan":
        only = args.checkers
        if args.release:
            only = since(args.release, args.rebuild)
        # A release with nothing to build has an empty plan, not the plan of everything.
        planned = plan(args.base, only, args.targets) if only or not args.release else []
        print(json.dumps(planned))
    elif args.command == "clone":
        clone(args.checker)
    elif args.command == "reuse":
        reuse(args.tag, args.directory)
    elif args.command == "build":
        print(build(args.checker, args.target))
    elif args.command == "versions":
        versions(args.directory)
    elif args.command == "unlisted":
        print(" ".join(unlisted()))
    elif args.command == "table":
        page = ROOT / "docs" / "checkers.md"
        page.write_text(table(page.read_text()))
    else:
        index(args.tag, args.directory, os.environ["GITHUB_REPOSITORY"], args.backfill)


if __name__ == "__main__":
    main()
