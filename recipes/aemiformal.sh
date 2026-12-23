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
    ;;
esac
cp .build/release/aformal "$PKG/bin/aemiformal"
