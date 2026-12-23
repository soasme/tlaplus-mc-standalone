# LLVM IR, linked with no libc. Large models also call opt, llc and ld.lld at run
# time, which the archive does not carry.
case $TARGET in
  linux-*)
    curl -fsSL --retry 3 https://apt.llvm.org/llvm.sh | sudo bash -s -- 21
    sudo apt-get install -y lld-21
    llvm=/usr/lib/llvm-21/bin
    lld=$llvm/ld.lld
    ;;
  *)
    brew install llvm lld
    llvm=$(brew --prefix llvm)/bin
    lld=$(brew --prefix lld)/bin/ld.lld
    ;;
esac
case $TARGET in
  linux-x86_64) name=x86_64-linux bin=irontla-x86_64-linux flags= ;;
  linux-arm64) name=arm64-linux bin=irontla-arm64-linux flags= ;;
  macos-x86_64) name=x86_64-darwin bin=irontla-x86_64-darwin flags= ;;
  # Upstream builds this one with -mcpu=native; every Apple Silicon Mac has M1's.
  macos-arm64) name=arm64-darwin bin=irontla flags="-O3 -mcpu=apple-m1 -filetype=obj -relocation-model=pic" ;;
esac
make -C "$SRC" TARGET="$name" LLVM_BIN="$llvm" LD_LLD="$lld" ${flags:+LLC_FLAGS="$flags"}
cp "$SRC/build/$bin" "$PKG/bin/irontla"
