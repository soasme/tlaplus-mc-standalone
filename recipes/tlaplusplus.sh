cd "$SRC" # rustup reads rust-toolchain.toml from here
locked=
[ -f Cargo.lock ] && locked=--locked
cargo build --release $locked --bin tlaplusplus
cp target/release/tlaplusplus "$PKG/bin/tlaplusplus"

# GPL-3.0: the release carries the corresponding source, the crates included.
# It is the same for every target, so one of them writes it.
[ "$TARGET" = linux-x86_64 ] || exit 0
cargo vendor --locked "$SRC/vendor" >/dev/null
tar -C "$SRC/.." --exclude=tlaplusplus/target --exclude=.git \
  -czf "$PKG/../../tlaplusplus-$VERSION-source.tar.gz" tlaplusplus
