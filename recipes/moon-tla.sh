curl -fsSL --retry 3 https://cli.moonbitlang.com/install/unix.sh | bash
export PATH="$HOME/.moon/bin:$PATH"
cd "$SRC"
moon update
moon build --target native --release cmd/main
cp "$(find _build/native/release/build/cmd/main -maxdepth 1 -type f -perm -u+x -name 'main*' | head -1)" "$PKG/bin/moon-tla"
