# Changelog

## Unreleased

- Stop building tlx and tlc-rs for Linux, and tla-rs and fasttlc for Linux x86-64: `registry.json` points at upstream's files, which need glibc 2.39. `index.json` has no such build from the next release for tlx and tlc-rs, and for the others once their pins move.
- `registry.json` points at the release files of the native checkers' older versions, in place of packaging them. Linux entries name their `glibc` floor.
- `registry.json` names the current version of each checker in `latest`, and lists the build to take last.
- Keep each build of TLC's rolling `v1.8.0` release, as `tlc@1.8.0-g<commit>`. `tlc` and `tlc@1.8.0` mean what they did.
- Publish older upstream versions, which `backfill.json` pins, starting with TLC 1.7.x.
- A release copies the archive of a checker that did not change since the previous one, instead of building it again.
- The upstream pins are the `commit` fields of `manifest.json`, in place of submodules.
- Publish `registry.json`, every build of every checker with its URL and SHA-256, our own and upstream's. It only grows.
- Pack the release files of an upstream that publishes them, and build the source only for the other targets.
- Build at most 8 jobs at once, and drop the push run of a commit that a release builds too, so that a release does not hold every hosted runner.
- Plan: a change to `.gitmodules` alone no longer rebuilds every checker.
- Name TLC `1.8.0-pre+26dcc43` and build that commit, because upstream moves its `v1.8.0` tag. `1.8.0` stays as an alias.
- Publish `versions.json`, which lists the releases that hold each version of each checker.
- Add sTLA+ (`stla`), TLC ported from Java to Blood as one native program, for Linux x86-64.
- Move each checker to its newest upstream release automatically, once its build passes.
- Publish TLC's `tla2tools.jar` in each release that builds TLC, named after its commit.
- The Java checkers carry an Azul Zulu runtime in place of Temurin's.

## 20261223

- Build archives of 24 TLA+ model checkers for Linux and macOS.
- Write `index.json`, `manifest.json` and `SHA256SUMS` for a release.
