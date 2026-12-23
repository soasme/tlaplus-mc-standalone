cd "$SRC" # rustup reads rust-toolchain.toml from here
locked=
[ -f Cargo.lock ] && locked=--locked
cargo build --release $locked --bin fasttlc
cp target/release/fasttlc "$PKG/bin/fasttlc"
