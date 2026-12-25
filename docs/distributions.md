# Release format

## Releases

A release is named after the UTC date it was published, such as `20261223`. A
second release on the same day is `20261223.1`.

A release holds:

- one `<checker>-<version>-<target>.tar.gz` for each checker and target
- `index.json`, the list of those archives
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

Treat a version as an opaque string. Order releases by their date, not by the
versions in them.
