# tlaplus-mc-standalone

Prebuilt TLA+ model checkers, published as GitHub release assets. Download a
checker at a pinned version and run it without building or installing it.

CI releases the checkers every week. It packs the upstream's own release files
where they exist, and builds the source where they do not. Each archive must
pass one correct spec and report the violated invariant of another before it is
published. The release layout can change while the project is young.

## Run a checker with Manyan

[Manyan](https://github.com/soasme/manyan) downloads, pins and runs the checkers
in this repository, so you do not fetch archives by hand. It works on Linux and
macOS.

```sh
pip install manyan                      # or: uv tool install manyan
manyan -backend tlc Spec.tla            # installs TLC on first use, then checks
manyan -backend-list -all               # every checker for your system
manyan -backend-pin tlc                 # record the version in tlasm.json
```

[Getting started](docs/getting-started.md) has the other ways to install Manyan
and a complete example.

## Download an archive yourself

```sh
gh release download -R soasme/tlaplus-mc-standalone -p 'manyan-*-linux-x86_64.tar.gz'
tar -xzf manyan-*-linux-x86_64.tar.gz
manyan/bin/manyan -config Spec.cfg Spec.tla
```

## What you can download

TLC, Apalache, Manyan and about twenty more checkers, for Linux and macOS.
[Checkers](docs/checkers.md) lists each one with its license and targets.

## Documentation

- [Getting started](docs/getting-started.md)
- [Running a checker](docs/running.md)
- [Release format](docs/distributions.md), for tools that download checkers
- [Checkers](docs/checkers.md)
- [Building](docs/building.md)
- [Releasing](docs/releasing.md)
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)
- [Changelog](CHANGELOG.md)

## License

The scripts in this repository are under the [MIT license](LICENSE). Each checker
keeps its own license, which its archive carries.
