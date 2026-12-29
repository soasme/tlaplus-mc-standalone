# TLC compiled to a native binary with GraalVM, as the project releases it.
tar -xzf "$DOWNLOAD" -C "$PKG/bin"
mkdir -p "$PKG/licenses"
mv "$PKG/bin/TLAplus-LICENSE.txt" "$PKG/bin/THIRD-PARTY-NOTICES.txt" "$PKG/licenses/" 2>/dev/null || true
rm "$PKG/bin/LICENSE"
mv "$PKG/bin/tlc" "$PKG/bin/tlc-static"
