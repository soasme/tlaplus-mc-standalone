# TLC compiled to a native binary with GraalVM, by the project's own build.
work=$(mktemp -d)
git clone -q "$SRC" "$work/src"
cd "$work/src"
case $TARGET in
  linux-x86_64) name=linux-amd64 ;;
  linux-arm64) name=linux-arm64 ;;
  macos-arm64) name=macos-arm64 ;;
esac
case $TARGET in
  linux-*)
    docker build --output out .
    archive=out/release/tlc-$name.tar.gz
    ;;
  *)
    python3 ci/build.py --target "$name"
    archive=release/tlc-$name.tar.gz
    ;;
esac
tar -xzf "$archive" -C "$PKG/bin"
mkdir -p "$PKG/licenses"
mv "$PKG/bin/TLAplus-LICENSE.txt" "$PKG/bin/THIRD-PARTY-NOTICES.txt" "$PKG/licenses/" 2>/dev/null || true
rm "$PKG/bin/LICENSE"
mv "$PKG/bin/tlc" "$PKG/bin/tlc-static"
