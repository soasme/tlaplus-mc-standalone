# Building

`scripts/mc.py` does the work. CI runs the same commands.

## Build one checker

```sh
git clone https://github.com/soasme/tlaplus-mc-standalone
cd tlaplus-mc-standalone
git submodule update --init upstream/manyan
uv run scripts/mc.py build manyan macos-arm64
```

The archive lands in `dist/`. Build for the target of your machine. Nothing
cross-compiles.

You need the checker's toolchain: Java, Rust, Go, Node.js, Docker or another. The
workflow installs them, so `.github/workflows/build.yml` and the recipe say which.
Some recipes install tools on the machine, so prefer CI for those:

```sh
gh workflow run build.yml -f checkers=irontla -f targets=linux-x86_64
```

## What a build does

1. Derives the version from the submodule's commit.
2. Runs `recipes/<checker>.sh`.
3. Copies the upstream license files, and for Rust those of the linked crates.
4. Writes `checker.json` and packs the archive.
5. Unpacks the archive elsewhere, with no `JAVA_HOME` and a bare `PATH`.
6. Checks `smoke/Smoke.tla` with `pass.cfg`, which must succeed, and with
   `violation.cfg`, which must report the violated invariant.

## Add a checker

1. Check that its license allows redistribution.
2. Add the upstream as a submodule:
   `git submodule add <url> upstream/<checker>`.
3. Write `recipes/<checker>.sh`. It builds `$SRC` and writes the program to
   `$PKG/bin/<checker>`. It also gets `$TARGET` and `$VERSION`.
4. Add an entry to `manifest.json`.
5. Run `uv run scripts/mc.py table`.
6. Build it.

A `manifest.json` entry has these fields.

| Field | Meaning |
| --- | --- |
| `name` | The name to show |
| `upstream` | The repository URL |
| `license` | An SPDX expression, or `LicenseRef-...` for a custom license |
| `toolchain` | What the workflow installs: `java`, `rust`, `go`, `node`, `graalvm` or another |
| `tag` | The glob of release tags, such as `v*` |
| `version_file` | A JSON file with the version, for an upstream that does not tag |
| `targets` | The targets to build |
| `run` | Arguments that check a spec, with `{module}`, `{config}` and `{tmp}` |
| `smoke` | A pattern the output must match, for `pass` and for `violation` |

## Upstream updates

Dependabot checks the upstreams each week and opens one pull request for each
that moved. The pull request builds that checker. Read its direction before you
merge it.

- A pin on a release tag moves to a newer tag. Commits with no tag are skipped.
- A pin with no tag follows the upstream's default branch.
- Dependabot takes the newest tag it finds on the default branch. An upstream that
  tags elsewhere, as `dive` does, can get a pull request to an older version.
  Close it, and move that pin by hand.
