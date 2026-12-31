# Release format

## Releases

A release is named after the UTC date it was published, such as `20261223`. A
second release on the same day is `20261223.1`.

A release holds:

- one `<checker>-<version>-<target>.tar.gz` for each checker and target
- `index.json`, the list of those archives
- `versions.json`, the releases that hold each version
- `registry.json`, every build of every checker ([below](#registryjson))
- `manifest.json`, the version and license of each checker
- `SHA256SUMS`
- the source of each GPL checker
- TLC's jar, when the release holds TLC ([below](#tlcs-jar))

A published release never changes: its assets cannot be replaced.

The latest index has a fixed URL:

```
https://github.com/soasme/tlaplus-mc-standalone/releases/latest/download/index.json
```

## index.json

```json
{
  "release": "20261223",
  "artifacts": [
    {
      "checker": "manyan",
      "version": "0.34.0",
      "target": "linux-x86_64",
      "url": "https://github.com/soasme/tlaplus-mc-standalone/releases/download/20261223/manyan-0.34.0-linux-x86_64.tar.gz",
      "sha256": "..."
    }
  ]
}
```

To install a checker, find the artifact with its id and your target, download
`url`, and compare the SHA-256 with `sha256`.

## versions.json

An entry of `registry.json` or `index.json` with `"violation_exit_code": 0`, such
as TLC 1.5.7, exits 0 when it finds a violation too. Read its output.

`index.json` holds one version of each checker. `versions.json` holds every version
of every release up to its own, to find one that has left the latest index:

```
https://github.com/soasme/tlaplus-mc-standalone/releases/latest/download/versions.json
```

```json
{
  "format": 1,
  "release": "20261228",
  "checkers": {
    "tlc": {
      "1.8.0": [
        {"release": "20261228", "sha256": {"linux-x86_64": "...", "macos-arm64": "..."}}
      ]
    }
  }
}
```

A version has a list of releases, newest first: a later release can rebuild it with
other bytes. To install a pinned version, take the release whose `sha256` matches the
pin, or the newest one for your target, and find the artifact in that release's
`index.json`:

```
https://github.com/soasme/tlaplus-mc-standalone/releases/download/<release>/index.json
```

Each release starts from the previous `versions.json` and adds the releases that
file does not list. It leaves out a release that was deleted.

### Aliases

An artifact with `alias_of` is another name for that version: the same `url` and
`sha256`. It comes after the artifact it names, so take the first match when no
version is asked for.

`tlc` `1.8.0` is an alias of `1.8.0-pre+26dcc43`, so that a pin of `1.8.0` still
installs. It tracks upstream's rolling `v1.8.0` tag: its bytes change when the
held commit does. It goes away in a release made after a Manyan that reads
`versions.json` is released.

## registry.json

Every build of every checker, at a URL that serves it: one of our release assets,
or an upstream's own release file. It only grows: a listed build is never changed
or removed, though the order may change. The repository holds it, and each release has a copy.

```json
{
  "format": 1,
  "latest": {"manyan": "0.38.0"},
  "artifacts": [
    {
      "checker": "manyan",
      "version": "0.38.0",
      "target": "linux-x86_64",
      "commit": "...",
      "url": "https://github.com/soasme/manyan/releases/download/v0.38.0/...",
      "sha256": "...",
      "format": "tar.gz",
      "path": "manyan-0.38.0-linux-x86_64/manyan",
      "run": ["..."]
    }
  ]
}
```

`format` is `tar.gz`, or `binary` when the file is the program. `path` is the
program in the archive, and is empty for a `binary`. `run` is its arguments. A
version can have more than one build for a target: take the last one. `latest`
names the version of each checker to take when none is asked for.

`skipped` names versions that are not listed, with the reason, so that a client
can say why instead of calling the version unknown:

```json
"skipped": [
  {"checker": "apalache", "version": "0.6.0", "reason": "..."}
]
```

A version leaves it once it is listed, as when upstream adds a release file.

`glibc`, on a Linux entry that points at an upstream file, is the oldest glibc
that the program runs on; an entry without it says nothing about glibc. A client
on an older system cannot run it.

An upstream file is listed only when its program runs as it is. It comes with
what the upstream ships, so it may lack the `licenses/` of our own archive.

An entry whose `target` is `any` runs on every system that has the programs its
`requires` names. tla-ts's older versions are upstream's npm tarballs, and
require `node>=22`, which a client with
soasme/manyan#1999 checks before it downloads.

## TLC's jar

To run TLC on your own Java (11 or newer), take the plain jar. It is named after
the upstream commit, the first 12 characters of it:

| Asset | What it is |
| --- | --- |
| `tla2tools-a121004b223a.jar` | `lib/tla2tools.jar` of that release's `tlc` `linux-x86_64` archive |
| `tla2tools-a121004b223a.jar.sha256` | its SHA-256, for `shasum -a 256 -c` |
| `tla2tools-a121004b223a-LICENSE` | TLC's license |

`index.json` has it under `jar`:

```json
"jar": { "commit": "a121004b223a...", "url": "https://...", "sha256": "..." }
```

Pin the URL and the SHA-256 together. Another release can hold a jar of the same
commit with other bytes, since each build stamps its time in the jar.

A release can hold TLC alone, to publish the jar of one commit. Such a release is
never `latest`.

## manifest.json

The release's `manifest.json` maps each checker id to its `name`, `upstream`,
`license`, `run`, `version` and `commit`.

The `manifest.json` in this repository is the build's input. Its `version` is the
upstream tag of the pin, such as `v0.34.0`.

## Archives

An archive holds one directory, named after the checker.

```
manyan/
  bin/manyan      the program to run
  checker.json    version, target, commit, license and arguments
  licenses/       the upstream license files
```

A checker can add more directories, such as `jre/` for a Java runtime and `lib/`.
The directory can be moved anywhere.

## Versions

| Upstream pin | Version |
| --- | --- |
| On a tag `v0.34.0` | `0.34.0` |
| Three commits past it | `0.34.0-3-gabc1234` |
| No tags | `20261223-gabc1234`, the commit date |
| A commit before a tag that upstream moves | `1.8.0-pre+26dcc43` |

Treat a version as an opaque string. Order releases by their date, not by the
versions in them.
