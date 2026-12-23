cd "$SRC" # rustup reads rust-toolchain.toml from here
locked=
[ -f Cargo.lock ] && locked=--locked
cargo build --release $locked --bin tlc-rs
cp target/release/tlc-rs "$PKG/bin/taehoon-tla-rs"
