# TLC from tla2tools.jar, with a Java runtime beside it.
# The build stamps the jar with the commit of the repository around the current
# directory. Build a clone of $SRC, apart from this repository.
# An upstream release's jar, in DOWNLOAD, is packed as it is.
mkdir -p "$PKG/lib" "$PKG/licenses/bundled"
if [ -n "${DOWNLOAD:-}" ]; then
  cp "$DOWNLOAD" "$PKG/lib/tla2tools.jar"
  # The libraries inside the jar have their own licenses. Which ones depends on
  # the version.
  find "$SRC" \( -name 'jline-LICENSE*' -o -name 'gson-LICENSE*' -o -name 'CommonsMath-*.txt' \) \
    -exec cp {} "$PKG/licenses/bundled/" \;
else
  work=$(mktemp -d)
  git clone -q "$SRC" "$work/tlaplus"
  (cd "$work/tlaplus/tlatools/org.lamport.tlatools" &&
    ant -f customBuild.xml -Dtest.skip=true info compile compile-test dist)
  cp "$work/tlaplus/tlatools/org.lamport.tlatools/dist/tla2tools.jar" "$PKG/lib/"
  unzip -p "$PKG/lib/tla2tools.jar" META-INF/MANIFEST.MF | grep "X-Git-Revision: $(git -C "$SRC" rev-parse HEAD)"
  # The libraries inside the jar have their own licenses.
  (cd "$work/tlaplus/tlatools/org.lamport.tlatools" &&
    cp lib/jline/jline-LICENSE.txt lib/gson/gson-LICENSE \
      src/org/apache/commons/math3/CommonsMath-LICENSE.txt \
      src/org/apache/commons/math3/CommonsMath-NOTICE.txt "$PKG/licenses/bundled/")
fi
cp -RL "$JRE" "$PKG/jre"
cat > "$PKG/bin/tlc" <<'SH'
#!/bin/sh
root=$(cd "$(dirname "$0")/.." && pwd)
exec "$root/jre/bin/java" -XX:+UseParallelGC -cp "$root/lib/tla2tools.jar" tlc2.TLC "$@"
SH
