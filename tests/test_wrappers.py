import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import mc
import registry

VIOLATIONS = {
    "aemiformal": "Invariant Small is violated.",
    "moon-tla": "Status: Invariant Small is violated",
    "tla-rs": "Invariant 0 (Small) violated!",
    "tlaplusplus": "violation=true (1 violations found)",
}
COUNTER = r"""---- MODULE Counter ----
EXTENDS Naturals
VARIABLE
    \* @type: Int;
    x
Init == x = 0
Next == x' = (x + 1) % 5
Small == x < 3
====
"""


@pytest.mark.parametrize("checker", VIOLATIONS)
@pytest.mark.parametrize("stream", ["stdout", "stderr"])
@pytest.mark.parametrize("code", [0, 1, 2, 64])
def test_violation_exit(tmp_path: Path, checker: str, stream: str, code: int) -> None:
    exe = tmp_path / "bin" / checker
    exe.parent.mkdir()
    exe.write_text('#!/bin/sh\nprintf "%s\\n" "$1"\nexit "$2"\n')
    if stream == "stderr":
        exe.write_text(exe.read_text().replace('"$1"', '"$1" >&2'))
    exe.chmod(0o755)
    mc.wrap_program(tmp_path, checker)
    for line, expected in [
        (VIOLATIONS[checker], 12 if code == 1 else code),
        ("Parse error: unexpected token", code),
        (f'Parse error in string "{VIOLATIONS[checker]}"', code),
        ("", code),
    ]:
        done = subprocess.run(
            [exe, line, str(code)], check=False, capture_output=True, text=True, timeout=10
        )
        assert done.returncode == expected
        assert getattr(done, stream) == line + "\n"
        assert getattr(done, "stderr" if stream == "stdout" else "stdout") == ""


@pytest.mark.parametrize("checker", VIOLATIONS)
def test_wrapper_build_and_registry(checker: str) -> None:
    checkers = mc.manifest()
    assert mc.changed_checkers([f"wrappers/{checker}.sh"], checkers, checkers) == [checker]
    assert set(mc.changed_checkers(["wrappers/violation-exit.sh"], checkers, checkers)) == set(
        VIOLATIONS
    )
    # An upstream binary has no wrapper, so it cannot replace the packaged entry.
    assert registry.upstream(checker, checkers[checker], set()) == []


@pytest.mark.parametrize("checker", VIOLATIONS)
def test_counter_with_real_checker(tmp_path: Path, checker: str) -> None:
    """CHECKER_PACKAGES holds the four unpacked Linux release archives."""
    packages = os.environ.get("CHECKER_PACKAGES")
    if not packages:
        pytest.skip("set CHECKER_PACKAGES to run the real checker regression")
    pkg = tmp_path / checker
    shutil.copytree(Path(packages) / checker, pkg)
    mc.wrap_program(pkg, checker)
    (tmp_path / "Counter.tla").write_text(COUNTER)
    (tmp_path / "Counter.cfg").write_text("INIT Init\nNEXT Next\nINVARIANT Small\n")
    values = {"config": "Counter.cfg", "module": "Counter.tla", "tmp": str(tmp_path / "states")}
    args = [arg.format(**values) for arg in mc.manifest()[checker]["run"]]

    def run() -> subprocess.CompletedProcess:
        return subprocess.run(
            [pkg / "bin" / checker, *args],
            cwd=tmp_path,
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )

    done = run()
    assert done.returncode == 12, done.stdout + done.stderr
    assert VIOLATIONS[checker] in done.stdout + done.stderr
    print(f"{checker}: exit {done.returncode}; {VIOLATIONS[checker]}")
    (tmp_path / "Counter.cfg").write_text("INIT Init\nNEXT Next\n")
    done = run()
    assert done.returncode == 0, done.stdout + done.stderr
    (tmp_path / "Counter.tla").write_text("---- MODULE Counter ----\nInit == (\n====\n")
    done = run()
    assert done.returncode not in (0, 12), done.stdout + done.stderr
    print(f"{checker}: parse error exit {done.returncode}")
    (tmp_path / "Counter.tla").unlink()
    done = run()
    assert done.returncode not in (0, 12), done.stdout + done.stderr
    print(f"{checker}: missing module exit {done.returncode}")
