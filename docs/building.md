# Building

`scripts/mc.py` does the work. CI runs the same commands.

## Build one checker

```sh
git clone https://github.com/soasme/tlaplus-mc-standalone
cd tlaplus-mc-standalone
python3 scripts/mc.py clone manyan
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

1. Takes the version from `version` in `manifest.json`, and fails if the
   clone is not at that tag's commit. With no `version`, it derives one from
   the commit.
2. For a target under `download`, fetches that upstream release file and checks
   its SHA-256. With `program`, it copies that program and the license files
   beside it. Otherwise it runs `recipes/<checker>.sh`, which packs the file in
   `$DOWNLOAD` or builds the source.
3. Installs `wrappers/<checker>.sh` when present, keeping the native program
   beside it as `bin/<checker>-native`. The four invariant wrappers preserve
   stdout and stderr and return 12 only for exit 1 with a matching violation line.
4. Copies the upstream license files, and for Rust those of the linked crates.
5. Writes `checker.json` and packs the archive.
6. Unpacks the archive elsewhere, with no `JAVA_HOME` and a bare `PATH`.
7. Checks `smoke/Smoke.tla` with `pass.cfg`, which must succeed, and with
   `violation.cfg`, which must report the violated invariant.

## Add a checker

1. Check that its license allows redistribution.
2. Set `commit` to the upstream commit to build, then clone it:
   `python3 scripts/mc.py clone <checker>`.
3. If the upstream publishes release files, list them under `download`. For a
   target without one, write `recipes/<checker>.sh`. It builds `$SRC` and writes
   the program to `$PKG/bin/<checker>`. It also gets `$TARGET` and `$VERSION`.
4. Add an entry to `manifest.json`. If the upstream tags releases, pin the commit
   of the newest release tag and record the tag as `version`.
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
| `version` | The release tag of `commit`. Absent for an upstream with no release tag |
| `commit` | The upstream commit that is built |
| `held` | In place of `version`, the version of a pin that `bump` leaves alone: it ends with `+` and the commit |
| `prereleases` | `true` to also pin tags such as `v1.0.0-rc1` |
| `targets` | The targets to publish |
| `download` | By target, the upstream release file to fetch instead of building: `url`, with `{tag}` and `{version}` for the pin, `sha256`, and `program` ([below](#upstream-release-files)) |
| `run` | Arguments that check a spec, with `{module}`, `{config}` and `{tmp}` |
| `smoke` | A pattern the output must match, for `pass` and for `violation` |

## Upstream release files

A target under `download` is not built. `upstream_program` names the program of a
file whose recipe only adds to it, so that `registry.json` can point at the file. `program` is the path of the program in
the file, under the file's one directory if it has one, or `.` when the file is
the program. Without `program`, the recipe unpacks `$DOWNLOAD`.

A Linux program from upstream may need glibc 2.34 at most, as the built ones do.
The build fails on a newer one. Mark that target `"point": true`: nothing builds
it, and `registry.json` points at the upstream file and names the glibc it needs
(see [releasing](releasing.md#upstreams-own-files)).

## Upstream updates

The `bump` workflow runs each day at 01:17 UTC. For each checker it lists the
upstream's tags with `git ls-remote`, and compares the newest release tag with the
pin. A new tag waits until every release file under `download` exists. The bump
then writes the SHA-256 of each.

- A release tag matches the `tag` glob and ends in dotted numbers. A suffix such
  as `rc1` makes it a pre-release, which is skipped unless `prereleases` is set.
  The greatest number wins, on whichever branch the tag is.
- The pin is the commit of that tag, and `version` is the tag. A tag that the
  upstream moved counts as a new release.
- `moon-tla` and `tlac` have no tags. Their pins follow the upstream's default
  branch and have no `version`.
- A checker with `held` instead of `version` is never bumped: a person moves its
  pin. `held` is the archive's version and ends with `+` and the pinned commit.
  `tlc` is held, because upstream moves its `v1.8.0` tag with each build.

For each pin to move, the workflow pushes `bump/<checker>`, opens the pull request
`Bump <checker> to <version>`, and turns on auto-merge. The pull request merges
when both required checks pass:

- `check`, which also fails if a moved pin is not the commit of its `version`, or
  if the branch changes anything but that pin, `version` and the SHA-256s.
- `built`, which passes when the checker built and passed its smoke test on every
  target it lists.

A bump that fails stays open with the label `bump-failed`. To fix it, make the
change and the new pin in a pull request from a branch of your own, then close the
bump. To try the bump again after a fix on `main`, delete `bump/<checker>` and run
the workflow:

```sh
gh workflow run bump.yml -f checkers=<checker>
```

A closed bump is not opened again until the upstream releases again.

The workflow needs the repository settings "Allow auto-merge" and "Allow GitHub
Actions to create and approve pull requests". `GITHUB_TOKEN` pull requests do not
start workflows, so it starts `check` and `build` on the branch itself. Those
runs report to the pull request as the commit statuses `check` and `built`.
