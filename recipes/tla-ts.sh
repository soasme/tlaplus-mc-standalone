# The npm package that upstream publishes, with a Node.js runtime beside it.
mkdir -p "$PKG/lib" "$PKG/node/bin" "$PKG/licenses/node"
npm install --prefix "$PKG/lib" --omit=dev "$DOWNLOAD"
node=$(dirname "$(node -p process.execPath)")
cp -L "$node/node" "$PKG/node/bin/node"
cp "$node/../LICENSE" "$PKG/licenses/node/"
cat > "$PKG/bin/tla-ts" <<'SH'
#!/bin/sh
root=$(cd "$(dirname "$0")/.." && pwd)
exec "$root/node/bin/node" "$root/lib/node_modules/tla/dist/cli.js" "$@"
SH
