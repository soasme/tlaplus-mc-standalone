# Apalache's release, with a Java runtime beside it.
mkdir -p "$PKG/lib/apalache"
tar -xzf "$DOWNLOAD" -C "$PKG/lib/apalache" --strip-components=1
cp -RL "$JRE" "$PKG/jre"
# 0.60.0 passes a flag of Java 23 to any Java. Later versions probe for it first.
sed -i.orig 's/^JVM_COMPAT_ARGS="--sun-misc-unsafe-memory-access=allow"$/JVM_COMPAT_ARGS=""/' \
  "$PKG/lib/apalache/bin/apalache-mc"
rm "$PKG/lib/apalache/bin/apalache-mc.orig"
cat > "$PKG/bin/apalache" <<'SH'
#!/bin/sh
root=$(cd "$(dirname "$0")/.." && pwd)
export JAVA_HOME="$root/jre" PATH="$root/jre/bin:$PATH"
exec "$root/lib/apalache/bin/apalache-mc" "$@"
SH
