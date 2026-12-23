# Running a checker

## Download

Pick a release and an archive. The archive name is
`<checker>-<version>-<target>.tar.gz`.

```sh
repo=soasme/tlaplus-mc-standalone
gh release list -R $repo
gh release download -R $repo -p 'tlc-*-macos-arm64.tar.gz' -p SHA256SUMS
shasum -a 256 --ignore-missing -c SHA256SUMS
tar -xzf tlc-*-macos-arm64.tar.gz
tlc/bin/tlc -config Spec.cfg Spec.tla
```

Leave out the tag to get the latest release. Give it, as in
`gh release download 20261223`, to stay on one version.

## Targets

| Target | Built on |
| --- | --- |
| `linux-x86_64` | Ubuntu 22.04 |
| `linux-arm64` | Ubuntu 22.04 |
| `macos-arm64` | macOS 15 |
| `macos-x86_64` | macOS 15 |

Dynamically linked Linux binaries need glibc 2.35 or newer. CI does not test
older versions of Linux or macOS. There are no Windows builds.

macOS can refuse to run a downloaded binary, because the archives are not signed
or notarized. A download with `gh` or `curl` is not affected. To clear the mark a
browser adds, run `xattr -dr com.apple.quarantine <checker>`.

## Arguments

The checkers do not share a command line. `checker.json` in each archive has the
arguments that check a spec, in `run`:

```json
"run": ["-metadir", "{tmp}", "-config", "{config}", "{module}"]
```

Replace `{module}` with the spec, `{config}` with its config and `{tmp}` with a
scratch directory.

A checker exits with status 0 when it finds no error. The other statuses differ
between checkers. Most checkers print TLC's messages, and some print their own.

See [checkers](checkers.md) for what a checker needs from your machine.
