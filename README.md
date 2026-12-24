# tlaplus-mc-standalone

Prebuilt TLA+ model checkers, published as GitHub release assets. Download a
checker at a pinned version and run it without building or installing it.

CI builds the checkers from their upstream sources every week. Each build must
pass one correct spec and report the violated invariant of another before it is
published. The release layout can change while the project is young.

## Quick start

```sh
gh release download -R soasme/tlaplus-mc-standalone -p 'manyan-*-linux-x86_64.tar.gz'
tar -xzf manyan-*-linux-x86_64.tar.gz
manyan/bin/manyan -config Spec.cfg Spec.tla
```

## What you can download

TLC, Apalache, Manyan and about twenty more checkers, for Linux and macOS.
[Checkers](docs/checkers.md) lists each one with its license and targets.

## Documentation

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

