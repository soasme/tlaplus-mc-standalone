# sTLA+ is one native program: Blood compiles it to LLVM, Clang and LLD build and link it.
# -Dstla.compile, which compiles actions while TLC runs, is off: its README calls it
# experimental and says it may miss states. The run options take no -D flag.
# Blood's compile of sTLA+ needs about 40 GB by upstream's count, far more than the 16 GB of a hosted
# runner. A swapfile on / absorbs the difference, once the preinstalled SDKs have made room.
sudo swapoff -a
sudo rm -f /swapfile
sudo rm -rf /usr/share/dotnet /opt/ghc /usr/local/lib/android
sudo fallocate -l 28G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
free -g
df -h /
# Blood and LLVM, from their own releases, each checked against its SHA-256. LLVM's
# archive holds 12 GB; the build needs only clang, LLD and their libraries.
tools=$(mktemp -d)
(
  cd "$tools"
  curl -fsSL -O https://github.com/anomalyco/blood/releases/download/v0.0.22/blood-0.0.22-linux-x86_64.tar.gz
  curl -fsSL -O https://github.com/llvm/llvm-project/releases/download/llvmorg-23.1.8/LLVM-23.1.8-Linux-X64.tar.zst
  sha256sum -c - <<'SUMS'
f2189452575967f00d754e8a9c67dc6a915f9d8e8110b65514dcf52547e20b7b  blood-0.0.22-linux-x86_64.tar.gz
d14d3b1a4aa77813d489e79ea27c9dd8f9d560f6be416ece307dffaf8e3a4c0b  LLVM-23.1.8-Linux-X64.tar.zst
SUMS
  mkdir blood llvm
  tar -xzf blood-0.0.22-linux-x86_64.tar.gz -C blood
  zstd -dc --long=31 LLVM-23.1.8-Linux-X64.tar.zst | tar -x -C llvm --strip-components=1 \
    --exclude='*.a' --exclude='*/include/llvm' --exclude='*/include/llvm-c' --exclude='*/include/clang' --exclude='*/include/clang-c' --exclude='*/include/mlir' --exclude='*/include/mlir-c' --exclude='*/include/lld' --exclude='*/include/lldb' --exclude='*/include/flang' --exclude='*/include/polly' --exclude='*/bin/flang*' --exclude='*/bin/mlir*' \
    --exclude='*/bin/lldb*' --exclude='*/bin/f18*' --exclude='*/bin/bbc'
  rm -f ./*.tar.gz ./*.tar.zst
)
export PATH="$tools/blood:$tools/llvm/bin:$PATH"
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
