# Checkers

<!-- checkers -->
| Checker | Id | License | linux-x86_64 | linux-arm64 | macos-arm64 | macos-x86_64 |
| --- | --- | --- | --- | --- | --- | --- |
| [AemiFormal](https://github.com/g-cqd/AemiFormal) | `aemiformal` | MIT | yes | yes | yes | no |
| [Apalache](https://github.com/apalache-mc/apalache) | `apalache` | Apache-2.0 | yes | yes | yes | yes |
| [diodor](https://github.com/enode/diodor) | `diodor` | MIT | yes | yes | yes | yes |
| [dive](https://github.com/jeffreykentjr/dive) | `dive` | MIT | yes | yes | yes | yes |
| [everystate](https://github.com/mattzcarey/everystate) | `everystate` | MIT | yes | yes | yes | yes |
| [fasttlc](https://github.com/danialhasan/fasttlc) | `fasttlc` | MIT | yes | yes | yes | yes |
| [IronTLA](https://github.com/miolini/irontla) | `irontla` | BSD-2-Clause | yes | yes | yes | no |
| [Manyan](https://github.com/soasme/manyan) | `manyan` | MIT | yes | yes | yes | yes |
| [moon-tla](https://github.com/Sam-Hui-dot/moon-tla) | `moon-tla` | Apache-2.0 | yes | yes | yes | no |
| [Statehound](https://github.com/allthingssecurity/statehound) | `statehound` | Apache-2.0 AND MIT | yes | yes | yes | yes |
| [sTLA+](https://github.com/vjeux/stlaplus) | `stla` | MIT | yes | no | no | no |
| [TLA++](https://github.com/zoratu/tlaplusplus) | `tlaplusplus` | GPL-3.0 | yes | yes | yes | yes |
| [tla-lean](https://github.com/alok/tla-lean) | `tla-lean` | Apache-2.0 | yes | yes | yes | yes |
| [tla-mc](https://github.com/ddalton/tla-mc) | `tla-mc` | MIT | yes | yes | yes | yes |
| [tla-rs](https://github.com/fabracht/tla-rs) | `tla-rs` | MIT OR Apache-2.0 | yes | yes | yes | yes |
| [tla-rs (bbcvc)](https://github.com/bbcvc/tla-rs) | `bbcvc-tla-rs` | MIT | yes | yes | yes | yes |
| [tla-ts](https://github.com/aidenybai/tla-ts) | `tla-ts` | LicenseRef-tla-ts-modified-MIT | yes | yes | yes | yes |
| [tlac](https://github.com/sedited/tlac) | `tlac` | MIT | yes | yes | no | no |
| [tlago](https://github.com/glycerine/tlago) | `tlago` | MIT | yes | yes | yes | yes |
| [TLC](https://github.com/tlaplus/tlaplus) | `tlc` | MIT | yes | yes | yes | yes |
| [tlc-rs](https://github.com/samuraisatoshi/tlc-rs) | `tlc-rs` | MIT | yes | yes | yes | yes |
| [tlc-rs (taehoon1lee/tla-rs)](https://github.com/taehoon1lee/tla-rs) | `taehoon-tla-rs` | MIT | yes | yes | yes | yes |
| [tlc-static](https://github.com/yashikota/tlc-static) | `tlc-static` | MIT | yes | yes | yes | no |
| [tlx](https://github.com/tlaplus-x/tlx) | `tlx` | MIT | yes | yes | yes | yes |
| [WarpSpec](https://github.com/praveenperera/warpspec) | `warpspec` | Apache-2.0 | yes | yes | yes | yes |
<!-- /checkers -->

The table comes from `manifest.json`. Run `uv run scripts/mc.py table` after you
change it.

## Targets left out

`irontla` has no `macos-x86_64` build: installing LLVM there compiles it from
source, which took more than 50 minutes without finishing.

`moon-tla` has no `macos-x86_64` build: MoonBit has no toolchain for Intel Macs.

## What a checker needs from your machine

The Java checkers and `tla-ts` carry their own runtime. These need more:

- `tlac` compiles each spec to C, so it needs a C compiler.
- `irontla` calls LLVM's `opt`, `llc` and `ld.lld` for large models.
- `tla-mc` needs `cargo` for its `-codegen` mode.

## Notes

- `tlc-static` is TLC compiled to native code. It cannot load Java module
  overrides, such as CommunityModules.
- `tlc` ships without CommunityModules.
- `statehound` carries the patched everystate that it runs.

## Licenses

- `tla-ts` uses a modified MIT license. Using it as machine learning training
  data, or selling it or hosting it as a paid service, needs the author's
  permission.
- `tlaplusplus` is GPL-3.0. Each release carries its source.

## Not included

| Checker | Reason |
| --- | --- |
| [tiger-tla](https://github.com/voiys/tiger-tla) | Its license excludes Anthropic and its models, and Claude wrote these build scripts. |
| [bboxy450-tlc](https://github.com/bboxy450/bboxy450-tlc) | A Rust library with no command that reads a TLA+ spec. |
| `formal-verification`, `jdanger-tla-mc`, `spectacle`, `tla2`, `tlzig` | [tlabench](https://github.com/BeLazy167/tlabench) excludes them, and gives the reason in each `EXCLUDED.md`. |

The list of candidates is the union of the checkers in
[TLA+ Arena](https://github.com/soasme/tlaplus-leaderboard) and tlabench. A mode
of a checker, such as Manyan's `-jit`, is not a separate entry.

`stla` (sTLA+) has only a `linux-x86_64` build: its README supports Linux on
x86-64 with the GNU C library and nothing else. It is one native program with no JVM.
Its build runs `blood build` with Blood 0.0.22 and LLVM 23.1.8, and leaves out
`-Dstla.compile`, the compiler for specifications that the upstream calls
experimental and says may miss states. Its pin follows the upstream's `v*` release
tags, and the build is at v1.0.0.
