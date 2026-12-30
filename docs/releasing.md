# Releasing

## When

The `build` workflow runs each Monday at 03:17 UTC. It builds each checker whose
`manifest.json` entry or recipe changed since the latest release, copies the other
archives from that release, and publishes a release only if every build passes.
With nothing to build, it publishes nothing.

A change to a script or a workflow builds three checkers on a pull request or a
push, and rebuilds nothing in a release by itself. After one that
changes the archives, name the checkers:

```sh
gh workflow run build.yml -f release=true -f rebuild=all
```

A push to `main` or a pull request builds the checkers it changes and publishes
nothing.

A release holds the newest upstream releases that passed: the
[`bump` workflow](building.md#upstream-updates) merges them into `main` by itself.
A bump's merge starts no build on `main`, since the pull request already built it.

## By hand

```sh
gh workflow run build.yml -f release=true
```

A run that names checkers or targets does not publish.

## When a build fails

For a failure that can pass on a second try, such as a download, rerun the failed
jobs: `gh run rerun <run> --failed`. The run publishes when they pass.

For a failure that comes from an upstream change, fix the recipe, or move the
`commit` and `version` in `manifest.json` back to the last release that built.

If an upstream moved a tag after its last bump, the build fails on the old pin.
Run `gh workflow run bump.yml`, and release again once the bump has merged.

## A bad release

Releases are immutable: no asset or tag of a published release can change. To
withdraw one, delete it with `gh release delete <tag>`, fix the cause, and
publish again. Keep its git tag: GitHub refuses a new release under that name,
and the workflow skips the tags that exist. `releases/latest` then points at the
previous release until the new one is up. A `versions.json` that lists the deleted
release keeps it until the next release.

Anything pinned to a release, such as TLC's jar, breaks when it is deleted.

## TLC's rolling release

Upstream rebuilds the `tla2tools.jar` of its `v1.8.0` release in place. The
`backfill` workflow reads it daily. A commit that the repository does not have is
published once, in the release `tlc-<commit>`, as `tlc@1.8.0-g<commit>`. No
snapshot is ever removed.

## What TLC's names mean

- `tlc`: the current pin, from the latest release. A client that has builds
  installed may prefer one of those.
- `tlc@1.8.0`: another name of the current pin, today `1.8.0-pre+26dcc43`. It
  moves only when a person moves the pin.
- `tlc@1.8.0-g<commit>` and `tlc@1.8.0-pre+<commit>`: one build each, for good.

A snapshot changes neither `tlc` nor `tlc@1.8.0`: its release is never the
latest, and no published name gets another archive. Each release copies TLC's
archives from release `20261229` (`KEPT` in `scripts/mc.py`) until the pin moves.

## Older versions

`backfill.json` pins older upstream versions: the tag, its commit, and the
release file of each target with its SHA-256. Add some, commit, and publish them:

```sh
python3 scripts/backfill.py pin tlc v1.7.4 v1.7.3
gh workflow run backfill.yml -f versions="tlc@1.7.4 tlc@1.7.3"
```

This is for TLC and Apalache, whose archives carry a Java runtime. A job
packages up to 20 versions for one target, and a release takes at most 10
versions of Apalache. Each archive is smoke-tested as any
other. A version that fails stays out, and the rest are published in a `backfill-<date>` release, which is never
the latest. The workflow then dispatches a release, so that the latest
`versions.json` lists them.

An archive carries Java 21. A version that needs another Java names it in its
`backfill.json` entry: `"25"` for Apalache 0.60.0, which is compiled for it,
`"11"` for Apalache 0.10.1 and older, whose Guice fails on 21, and `"8"` for TLC
1.5.6 and 1.5.7, which use `javax.activation`.

TLC 1.5.6 and 1.5.7, and Apalache 0.15.3 and older, also exit 0 on a violation.
Their entries say `"violation_exit_code": 0`, which the smoke test then accepts
beside the message, and `index.json`, `registry.json` and the release notes carry
it.

## Upstream's own files

The other checkers that publish release files are not packaged again. The `point`
workflow runs each day: for every version and target that `registry.json` does not
list, it downloads upstream's file once, records its SHA-256 and its glibc floor,
runs the smoke test with it on the system it is for, and opens a pull request
that adds the entry. The checks of the pull request download the file again,
compare the SHA-256 and check the entry's shape. A pull request of more than 100
entries is not merged by itself: it waits for a review. A file that fails
is named in `rejected.json` with the reason, and is not tried again until its
line is removed. A version that cannot be listed at all is named in
`skipped.json` with the reason, which `registry.json` carries. The next run dispatches a release, so that the registry that
`releases/latest` serves lists what was added.

A target with `"point": true` under `download` is not built: the current pin's
file is listed the same way. An archive of that target from an earlier release is
copied into new releases until the pin moves. After that `index.json` has no
build of the target.
