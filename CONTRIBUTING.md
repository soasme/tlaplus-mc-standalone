# Contributing

## Set up

Install [uv](https://docs.astral.sh/uv/),
[actionlint](https://github.com/rhysd/actionlint) and
[shellcheck](https://www.shellcheck.net).

```sh
git clone https://github.com/soasme/tlaplus-mc-standalone
cd tlaplus-mc-standalone
```

## Check a change

```sh
uv run ruff check
uv run ruff format --check
uv run ty check
uv run pytest
actionlint
shellcheck recipes/*.sh wrappers/*.sh
```

CI runs the same commands. To test the invariant wrappers with real checkers,
unpack the four release archives under one directory and run:

```sh
CHECKER_PACKAGES=/path/to/packages uv run pytest tests/test_wrappers.py -v -s
```

The real-checker tests use #31's Counter/Small reproduction, then check a passing
model, a parse error and a missing module. On Linux, they also send TERM, HUP
and INT to each running wrapper and verify the checker is reaped and its
temporary directory is removed. The wrappers use Bash so background checkers
can retain the default SIGINT behavior. The three native moon-tla signal cases
are skipped because its runtime blocks TERM, HUP and INT; its wrapper is still
tested with a sleeping process for all three signals.

## Changes

- Make one change in one commit. The subject says what the commit does.
- Add a line to `CHANGELOG.md` for a change that users of the releases see.
- To add a checker, follow [building](docs/building.md#add-a-checker).
- Do not add a checker whose license does not allow redistribution, or that has
  no license.
