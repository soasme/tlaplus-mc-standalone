# Statehound runs a patched everystate. Its install script names the commit.
work=$(mktemp -d)
commit=$(sed -n 's/^EVERYSTATE_COMMIT="\([0-9a-f]*\)".*/\1/p' "$SRC/scripts/install.sh")
git clone -q https://github.com/mattzcarey/everystate "$work/everystate"
git -C "$work/everystate" checkout -q "$commit"
for p in "$SRC"/patches/everystate/*.patch; do
  git -C "$work/everystate" apply --whitespace=nowarn "$p"
done
mkdir -p "$PKG/lib" "$PKG/licenses/everystate"
(cd "$work/everystate" && cargo build --release --locked)
cp "$work/everystate/target/release/everystate" "$PKG/lib/"
cp "$work/everystate/LICENSE" "$PKG/licenses/everystate/"
(cd "$SRC" && cargo build --release --locked)
cp "$SRC/target/release/statehound" "$PKG/lib/"
cat > "$PKG/bin/statehound" <<'SH'
#!/bin/sh
root=$(cd "$(dirname "$0")/.." && pwd)
export STATEHOUND_EVERYSTATE="$root/lib/everystate"
exec "$root/lib/statehound" "$@"
SH
