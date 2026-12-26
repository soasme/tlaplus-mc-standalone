# sTLA+ is one native program: Blood compiles it to LLVM, Clang and LLD build and link it.
# -Dstla.compile, which compiles actions while TLC runs, is off: its README calls it
# experimental and says it may miss states. The run options take no -D flag.
cd "$SRC"
blood build --lto=thin --pgo use=stla.profdata -o "$PKG/bin/stla"
# Blood's runtime and standard library are linked in, and the program carries the
# tables of Unicode's CLDR, JLine, Gson and Prettier4j, and blood-tla's design.
blood_home=$(dirname "$(readlink -f "$(command -v blood)")")
mkdir -p "$PKG/licenses/blood" "$PKG/licenses/third-party"
cp "$blood_home"/LICENSE "$blood_home"/THIRD-PARTY-NOTICES.md "$blood_home"/UNICODE-LICENSE.txt "$PKG/licenses/blood/"
cp spec/LICENSE-blood-tla "$PKG/licenses/third-party/LICENSE-blood-tla"
cp resources/tables/UNICODE-LICENSE.txt "$PKG/licenses/third-party/UNICODE-LICENSE.txt"
for lib in gson jline prettier4j; do
  cp "ext/$lib/LICENSE" "$PKG/licenses/third-party/LICENSE-$lib"
done
