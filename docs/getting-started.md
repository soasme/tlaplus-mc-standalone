# Getting started

[Manyan](https://github.com/soasme/manyan) is a model checker for TLA+ that can
also run the checkers this repository builds. `manyan -backend NAME` downloads
an archive from the latest release, compares its SHA-256 with the one in
`index.json`, and runs the checker.

You need Linux or macOS, with `curl` and `tar`. Manyan has been able to do this
since 0.36.0, and its commands can change before 1.0.

## Install Manyan

With pip, in a virtual environment:

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install manyan
```

With [uv](https://docs.astral.sh/uv/):

```sh
uv tool install manyan
```

Or take a binary from the
[Manyan releases](https://github.com/soasme/manyan/releases). Set `target` to
`linux-x86_64`, `linux-arm64`, `macos-arm64` or `macos-x86_64`:

```sh
version=0.36.2
target=linux-x86_64
curl -LO https://github.com/soasme/manyan/releases/download/v$version/manyan-$version-$target.tar.gz
tar -xzf manyan-$version-$target.tar.gz
export PATH="$PWD/manyan-$version-$target:$PATH"
```

Manyan's npm package, `@soasme/manyan`, and its Rust crate embed the checker in
a program. Neither one has `-backend`.

## Write a spec

Save this as `Counter.tla`:

```tla
---- MODULE Counter ----
EXTENDS Naturals
VARIABLE
    \* @type: Int;
    x
Init == x = 0
Next == x' = (x + 1) % 5
Small == x < 3
====
```

And this as `Counter.cfg`:

```
INIT Init
NEXT Next
INVARIANT Small
```

`Small` is false once `x` reaches 3, so a checker has an error to report. The
`@type` comment is for Apalache, which needs types. TLC ignores it.

## Check it with TLC

```sh
manyan -backend tlc Counter.tla
```

The first run installs TLC, which brings its own Java. This is the output on
linux-x86_64 with Manyan 0.36.2 and release 20261224, with some of TLC's
start-up lines cut at `...`:

```
manyan: installing tlc 1.8.0 for linux-x86_64
manyan: running tlc 1.8.0
TLC2 Version 2026.12.24.175527 (rev: 8650790)
...
Semantic processing of module Counter
...
Starting... (2026-12-26 11:47:11)
Computing initial states...
Finished computing initial states: 1 distinct state generated at 2026-12-26 11:47:11.
Error: Invariant Small is violated.
Error: The behavior up to this point is:
State 1: <Initial predicate>
x = 0

State 2: <Next line 7, col 9 to line 7, col 24 of module Counter>
x = 1

State 3: <Next line 7, col 9 to line 7, col 24 of module Counter>
x = 2

State 4: <Next line 7, col 9 to line 7, col 24 of module Counter>
x = 3

4 states generated, 4 distinct states found, 0 states left on queue.
The depth of the complete state graph search is 4.
Finished in 00s at (2026-12-26 11:47:11)
Trace exploration spec path: ./Counter_TTrace_1798285630.tla
```

The exit status is 12, TLC's status for a violated invariant. TLC also writes the
`Counter_TTrace` files next to the spec. Add `-noTE` before `Counter.tla` to
leave them out.

## Try another checker

The command is the same with another id from the [list of checkers](checkers.md):

```sh
manyan -backend tlc-rs Counter.tla
manyan -backend apalache Counter.tla
manyan -backend tlx Counter.tla
```

Keep the `.tla` on the file name. TLC does not need it, but some checkers cannot
find the module without it.

On linux-x86_64, all 24 checkers of release 20261224 reported that `Small` is
violated. `aemiformal`, `moon-tla`, `tla-rs` and `tlaplusplus` exited with
status 1, and the others with 12. This spec is small, and says nothing about
what else each checker supports. Manyan translates its options for TLC, tlc-rs,
`bbcvc-tla-rs` and Apalache only. See
[options](https://github.com/soasme/manyan/blob/main/docs/backends.md#options).

## Install, pin and remove

| Command | What it does |
| --- | --- |
| `manyan -backend-list` | lists the installed checkers |
| `manyan -backend-list -all` | lists what the index has for your system |
| `manyan -backend-install NAME[@VERSION]` | installs without running |
| `manyan -backend-pin NAME[@VERSION]` | records a version for the project |
| `manyan -backend-remove NAME[@VERSION]` | deletes a version, or all versions of the checker |

To run one version without a pin, write `manyan -backend tlc@VERSION Counter.tla`.

Pin the checker so that everyone on the project runs the same version:

```sh
$ manyan -backend-pin tlc
tlasm.json: tlc 1.8.0
$ cat tlasm.json
{
  "tlasm": 1,
  "backends": {
    "tlc": {
      "version": "1.8.0",
      "release": "20261224",
      "sha256": {
        "linux-x86_64": "188b525690cfa9de2c637fddcc23c99433e7dbc36b1499aa7c90ba5945729477"
      }
    }
  }
}
```

The pin records the version, the release it came from, and the SHA-256 of the
archive for your system. Commit `tlasm.json`. Run `-backend-pin` again on another
system to add its hash. Manyan refuses an archive whose hash differs from the
pinned one.

Installed checkers are in the first of these that applies:

| Directory | When |
| --- | --- |
| `$MANYAN_HOME/backends` | `MANYAN_HOME` is set |
| `$XDG_DATA_HOME/manyan/backends` | `XDG_DATA_HOME` is set |
| `~/Library/Application Support/manyan/backends` | on macOS |
| `~/.local/share/manyan/backends` | otherwise |

Each version has its own directory, `NAME/VERSION-TARGET/`.

```sh
manyan -backend-remove tlc
```

This deletes the installed TLC and leaves the pin. The next
`manyan -backend tlc` in the project installs the pinned version again.

[Other checkers](https://github.com/soasme/manyan/blob/main/docs/backends.md) in
Manyan's docs has the rest: how Manyan chooses a version, what it verifies, and
exit statuses.
