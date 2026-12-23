# Lake builds with the Lean release that lean-toolchain names.
curl -fsSL --retry 3 https://elan.lean-lang.org/elan-init.sh | sh -s -- -y --default-toolchain none
cd "$SRC"
"$HOME/.elan/bin/lake" build
cp .lake/build/bin/tla-lean "$PKG/bin/tla-lean"
# The Lean runtime is linked in, GMP with it.
mkdir -p "$PKG/licenses/lean"
cp "$("$HOME/.elan/bin/lean" --print-prefix)"/LICENSE* "$PKG/licenses/lean/"
