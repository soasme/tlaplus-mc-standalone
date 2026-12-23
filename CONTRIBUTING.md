# Contributing

## Set up

Install [uv](https://docs.astral.sh/uv/),
[actionlint](https://github.com/rhysd/actionlint) and
[shellcheck](https://www.shellcheck.net).

```sh
git clone https://github.com/soasme/tlaplus-mc-standalone
cd tlaplus-mc-standalone
```

Submodules are large. Initialize only the ones you build.

## Check a change

```sh
uv run ruff check
uv run ruff format --check
uv run ty check
uv run pytest
actionlint
shellcheck recipes/*.sh
```

CI runs the same commands.

## Changes

- Make one change in one commit. The subject says what the commit does.
- Add a line to `CHANGELOG.md` for a change that users of the releases see.
- To add a checker, follow [building](docs/building.md#add-a-checker).
- Do not add a checker whose license does not allow redistribution, or that has
  no license.
