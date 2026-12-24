# Releasing

## When

The `build` workflow runs each Monday at 03:17 UTC. It builds every checker for
every target, and publishes a release only if all of them pass.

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
submodule and its `version` back to the last release that built.

If an upstream moved a tag after its last bump, the build fails on the old pin.
Run `gh workflow run bump.yml`, and release again once the bump has merged.

## A bad release

Delete it with `gh release delete <tag> --cleanup-tag`, fix the cause, and
publish again. `releases/latest` then points at the previous release until the
new one is up.
