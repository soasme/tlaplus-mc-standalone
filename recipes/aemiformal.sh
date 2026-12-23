cd "$SRC"
case $TARGET in
  linux-*)
    # Swift 6.4 from the official image, with the Swift runtime linked in.
    docker run --rm -v "$SRC:/src" -w /src swift:6.4-jammy \
      swift build -c release --static-swift-stdlib --product aformal
    ;;
  macos-*)
    # The package needs Swift 6.4, newer than the runner's Xcode. macOS has the runtime.
    release=swift-6.4.0-RELEASE
    curl -fsSL --retry 3 -o "$RUNNER_TEMP/swift.pkg" \
      "https://download.swift.org/swift-6.4.0-release/xcode/$release/$release-osx.pkg"
    installer -pkg "$RUNNER_TEMP/swift.pkg" -target CurrentUserHomeDirectory
    TOOLCHAINS=$(plutil -extract CFBundleIdentifier raw \
      "$HOME/Library/Developer/Toolchains/$release.xctoolchain/Info.plist")
    export TOOLCHAINS
    xcrun swift build -c release --product aformal
    # macOS 15 lacks Span: the binary links a library that only the toolchain has.
    toolchain=$HOME/Library/Developer/Toolchains/$release.xctoolchain/usr
    span=libswiftCompatibilitySpan.dylib
    mkdir -p "$PKG/lib" "$PKG/licenses/swift"
    cp "$(find "$toolchain/lib" -name $span -path '*macosx*' | head -1)" "$PKG/lib/"
    cp "$toolchain/share/swift/LICENSE.txt" "$PKG/licenses/swift/"
    install_name_tool -id "@executable_path/../lib/$span" "$PKG/lib/$span"
    install_name_tool -change "@rpath/$span" "@executable_path/../lib/$span" .build/release/aformal
    # Changing a binary voids its signature, and Apple Silicon runs only signed ones.
    codesign -f -s - "$PKG/lib/$span" .build/release/aformal
    ;;
esac
cp .build/release/aformal "$PKG/bin/aemiformal"
