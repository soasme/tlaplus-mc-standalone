# sTLA+'s release, with the licenses of Gson and Prettier4j, which the program links
# and the release leaves out: they come from the source.
release=$(mktemp -d)
tar -xzf "$DOWNLOAD" -C "$release" --strip-components=1
cp "$release/stla" "$PKG/bin/stla"
mkdir -p "$PKG/licenses/upstream" "$PKG/licenses/third-party"
cp -R "$release/LICENSE" "$release/licenses" "$PKG/licenses/upstream/"
for lib in gson prettier4j; do
  cp "$SRC/ext/$lib/LICENSE" "$PKG/licenses/third-party/LICENSE-$lib"
done
