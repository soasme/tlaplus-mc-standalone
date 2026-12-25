# TLC from tla2tools.jar, with a Java runtime beside it.
# The build stamps the jar with the commit of the repository around the current
# directory. Its old Git library cannot read a submodule, so build a plain clone.
work=$(mktemp -d)
git clone -q "$SRC" "$work/tlaplus"
(cd "$work/tlaplus/tlatools/org.lamport.tlatools" &&
  ant -f customBuild.xml -Dtest.skip=true -DISO8601=2026-12-24T19:18:11.646Z -DTODAY=2026-12-24 -Dgit.tag= -Dgit.branch=master info compile compile-test dist)
mkdir -p "$PKG/lib"
cp "$work/tlaplus/tlatools/org.lamport.tlatools/dist/tla2tools.jar" "$PKG/lib/"
unzip -p "$PKG/lib/tla2tools.jar" META-INF/MANIFEST.MF | grep "X-Git-Revision: $(git -C "$SRC" rev-parse HEAD)"
# The libraries inside the jar have their own licenses.
mkdir -p "$PKG/licenses/bundled"
(cd "$work/tlaplus/tlatools/org.lamport.tlatools" &&
  cp lib/jline/jline-LICENSE.txt lib/gson/gson-LICENSE \
    src/org/apache/commons/math3/CommonsMath-LICENSE.txt \
    src/org/apache/commons/math3/CommonsMath-NOTICE.txt "$PKG/licenses/bundled/")
cp -RL "$JRE" "$PKG/jre"
cat > "$PKG/bin/tlc" <<'SH'
#!/bin/sh
root=$(cd "$(dirname "$0")/.." && pwd)
exec "$root/jre/bin/java" -XX:+UseParallelGC -cp "$root/lib/tla2tools.jar" tlc2.TLC "$@"
SH
