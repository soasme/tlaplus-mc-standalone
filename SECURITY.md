# Security

## Report a problem

Report it privately with "Report a vulnerability" on this repository's Security
tab. For a problem in a checker itself, report it to that checker's project.

## What a release promises

- Each checker is built in GitHub Actions from the commit in `checker.json`.
- `index.json` and `SHA256SUMS` have the SHA-256 of each archive. They detect a
  damaged download. They come from the same release as the archives, so they do
  not prove who built them.

## What it does not promise

- Nobody here reviews the upstream code. A release runs what upstream wrote.
- The archives are not signed, and have no build attestation.
- The builds are not reproducible. Some recipes install their toolchain from its
  latest installer, and some upstreams have no lock file.
