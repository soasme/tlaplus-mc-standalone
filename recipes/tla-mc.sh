rm -f "$SRC/.cargo/config.toml" # it sets target-cpu=native
cd "$SRC" # rustup reads rust-toolchain.toml from here
locked=
[ -f Cargo.lock ] && locked=--locked
cargo build --release $locked --bin tla-mc
cp target/release/tla-mc "$PKG/bin/tla-mc"
