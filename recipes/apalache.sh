# Apalache's distribution, with a Java runtime beside it.
(cd "$SRC" && make dist)
mkdir -p "$PKG/lib/apalache"
tar -xzf "$SRC"/target/universal/apalache-*.tgz -C "$PKG/lib/apalache" --strip-components=1
cp -RL "$JRE" "$PKG/jre"
cat > "$PKG/bin/apalache" <<'SH'
#!/bin/sh
root=$(cd "$(dirname "$0")/.." && pwd)
export JAVA_HOME="$root/jre" PATH="$root/jre/bin:$PATH"
exec "$root/lib/apalache/bin/apalache-mc" "$@"
SH
