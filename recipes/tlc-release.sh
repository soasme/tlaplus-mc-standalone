# TLC from a tla2tools.jar that upstream built, in DOWNLOAD, with a Java runtime
# beside it. backfill.py pins one; recipes/tlc.sh builds the current pin.
mkdir -p "$PKG/lib" "$PKG/licenses/bundled"
cp "$DOWNLOAD" "$PKG/lib/tla2tools.jar"
# The libraries inside the jar have their own licenses. Which ones depends on the
# version.
find "$SRC" \( -name 'jline-LICENSE*' -o -name 'gson-LICENSE*' -o -name 'CommonsMath-*.txt' \) \
  -exec cp {} "$PKG/licenses/bundled/" \;
cp -RL "$JRE" "$PKG/jre"
cat > "$PKG/bin/tlc" <<'SH'
#!/bin/sh
root=$(cd "$(dirname "$0")/.." && pwd)
exec "$root/jre/bin/java" -XX:+UseParallelGC -cp "$root/lib/tla2tools.jar" tlc2.TLC "$@"
SH
