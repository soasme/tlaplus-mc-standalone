cd "$SRC" # rustup reads rust-toolchain.toml from here
locked=
[ -f Cargo.lock ] && locked=--locked
cargo build --release $locked --bin diodor
cp target/release/diodor "$PKG/bin/diodor"
