# tlac compiles each spec to C and then to a checker, so it needs a C compiler on
# the machine that runs it. The archive carries the Java side.
mkdir -p "$PKG/lib/tlac"
cp -R "$SRC"/*.java "$SRC/rt" "$SRC/tlac.sh" "$SRC/tlac_client.c" "$PKG/lib/tlac/"
"$SRC/fetch-tlc.sh" "$PKG/lib/tlac/tla2tools.jar"
"$JAVA_HOME/bin/jlink" --add-modules java.se,jdk.compiler --output "$PKG/jre"
mkdir -p "$PKG/licenses/tla2tools"
unzip -p "$PKG/lib/tlac/tla2tools.jar" META-INF/LICENSE* > "$PKG/licenses/tla2tools/LICENSE" || true
cat > "$PKG/bin/tlac" <<'SH'
#!/bin/sh
# usage: tlac SPEC_DIR Module[.tla] Config[.cfg] [SECONDS]
root=$(cd "$(dirname "$0")/.." && pwd)
export PATH="$root/jre/bin:$PATH" TLAC_NO_DAEMON=1
dir=$1 module=${2%.tla}
shift 2
exec bash "$root/lib/tlac/tlac.sh" "$dir" "$module" "$@"
SH
