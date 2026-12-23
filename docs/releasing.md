# Releasing

## When

The `build` workflow runs each Monday at 03:17 UTC. It builds every checker for
every target, and publishes a release only if all of them pass.

A push to `main` or a pull request builds the checkers it changes and publishes
nothing.

## By hand

```sh
gh workflow run build.yml -f release=true
```

A run that names checkers or targets does not publish.

## When a build fails

For a failure that can pass on a second try, such as a download, rerun the failed
jobs: `gh run rerun <run> --failed`. The run publishes when they pass.

For a failure that comes from an upstream change, fix the recipe, or move the
submodule back to the last commit that built.

## A bad release

Delete it with `gh release delete <tag> --cleanup-tag`, fix the cause, and
publish again. `releases/latest` then points at the previous release until the
new one is up.
