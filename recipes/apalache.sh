# Apalache's release, with a Java runtime beside it.
mkdir -p "$PKG/lib/apalache"
if [[ $DOWNLOAD == *.zip ]]; then # 0.52.3 ships no .tgz
  tmp=$(mktemp -d)
  unzip -q "$DOWNLOAD" -d "$tmp"
  cp -R "$tmp"/*/. "$PKG/lib/apalache"
  rm -rf "$tmp"
else
  # Releases up to 0.20 have bin/ at the root of the archive, later ones one directory above it.
  strip=1
  if [[ $(tar -tzf "$DOWNLOAD" | grep -cE '^(\./)?bin/apalache-mc$') == 1 ]]; then strip=0; fi
  tar -xzf "$DOWNLOAD" -C "$PKG/lib/apalache" --strip-components=$strip
fi
cp -RL "$JRE" "$PKG/jre"
cat > "$PKG/bin/apalache" <<'SH'
#!/bin/sh
root=$(cd "$(dirname "$0")/.." && pwd)
export JAVA_HOME="$root/jre" PATH="$root/jre/bin:$PATH"
exec "$root/lib/apalache/bin/apalache-mc" "$@"
SH
