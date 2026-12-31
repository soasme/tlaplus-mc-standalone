import os
import shutil
import signal
import subprocess
import sys
import time
from contextlib import suppress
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


@pytest.mark.parametrize("checker", VIOLATIONS)
@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGHUP, signal.SIGINT])
@pytest.mark.parametrize("real", [False, True], ids=["sleep", "native"])
def test_signal_cleanup(tmp_path: Path, checker: str, sig: int, real: bool) -> None:
    """Signal only the wrapper: it must reap its checker and remove its scratch files."""
    if sys.platform != "linux":
        pytest.skip("uses /proc to wait until the checker has exec'd")
    pkg = tmp_path / checker
    if real:
        if checker == "moon-tla":
            pytest.skip("moon-tla native runtime blocks TERM, HUP and INT")
        packages = os.environ.get("CHECKER_PACKAGES")
        if not packages:
            pytest.skip("set CHECKER_PACKAGES to run the real checker regression")
        shutil.copytree(Path(packages) / checker, pkg)
        engine = pkg / "bin" / "engine"
        (pkg / "bin" / checker).rename(engine)
        # A wide graph stays busy without reaching a checker's depth or state limit.
        (tmp_path / "Counter.tla").write_text(
            COUNTER.replace("x' = (x + 1) % 5", r"x' \in 0..1999")
        )
        (tmp_path / "Counter.cfg").write_text("INIT Init\nNEXT Next\n")
        values = {
            "module": "Counter.tla",
            "config": "Counter.cfg",
            "tmp": str(tmp_path / "states"),
        }
        args = [arg.format(**values) for arg in mc.manifest()[checker]["run"]]
    else:
        (pkg / "bin").mkdir(parents=True)
        engine = Path(shutil.which("sleep") or "/bin/sleep").resolve()
        args = ["60"]
    exe = pkg / "bin" / checker
    # exec preserves the recorded PID, so this observes the actual native process.
    exe.write_text('#!/bin/sh\nprintf "%s" "$$" > "$PID_FILE"\nexec "$ENGINE" "$@"\n')
    exe.chmod(0o755)
    mc.wrap_program(pkg, checker)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    pid_file = tmp_path / "pid"
    env = os.environ | {
        "TMPDIR": str(scratch),
        "PID_FILE": str(pid_file),
        "ENGINE": str(engine),
    }
    pid = None
    with (tmp_path / "output").open("w") as output:
        process = subprocess.Popen(
            [exe, *args], cwd=tmp_path, env=env, stdout=output, stderr=output
        )
        try:
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                assert process.poll() is None, (tmp_path / "output").read_text()
                if pid_file.exists() and pid_file.read_text():
                    pid = int(pid_file.read_text())
                    if Path(f"/proc/{pid}/exe").resolve() == engine:
                        break
                time.sleep(0.01)
            else:
                pytest.fail("checker did not start")
            time.sleep(0.1)
            assert process.poll() is None, (tmp_path / "output").read_text()
            assert list(scratch.iterdir()), "wrapper did not create its temporary directory"
            process.send_signal(sig)
            code = process.wait(timeout=10)
            with pytest.raises(ProcessLookupError):
                os.kill(pid, 0)
            assert list(scratch.iterdir()) == []
            assert code == 128 + sig
            print(
                f"{checker} {'native' if real else 'sleep'} signal {sig}: "
                f"exit {process.returncode}, checker reaped, scratch empty"
            )
        finally:
            # A broken wrapper must not leave this test's checker behind.
            if pid is not None:
                with suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
            if process.poll() is None:
                process.kill()
            process.wait(timeout=10)
