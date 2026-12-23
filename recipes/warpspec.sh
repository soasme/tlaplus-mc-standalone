cd "$SRC" # rustup reads rust-toolchain.toml from here
locked=
[ -f Cargo.lock ] && locked=--locked
cargo build --release $locked --bin warpspec
cp target/release/warpspec "$PKG/bin/warpspec"
