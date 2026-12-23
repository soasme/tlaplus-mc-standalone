cd "$SRC" # rustup reads rust-toolchain.toml from here
locked=
[ -f Cargo.lock ] && locked=--locked
cargo build --release $locked --bin tla
cp target/release/tla "$PKG/bin/tla-rs"
