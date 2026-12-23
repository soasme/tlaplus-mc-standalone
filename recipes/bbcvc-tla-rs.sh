cd "$SRC" # rustup reads rust-toolchain.toml from here
locked=
[ -f Cargo.lock ] && locked=--locked
cargo build --release $locked --bin tla-rs
cp target/release/tla-rs "$PKG/bin/bbcvc-tla-rs"
