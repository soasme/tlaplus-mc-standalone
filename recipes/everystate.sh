cd "$SRC" # rustup reads rust-toolchain.toml from here
locked=
[ -f Cargo.lock ] && locked=--locked
cargo build --release $locked --bin everystate
cp target/release/everystate "$PKG/bin/everystate"
