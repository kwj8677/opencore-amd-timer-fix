#!/bin/bash
# Reference build sequence for OpenCorePkg 1.0.8 X64 (EDK II CLANGPDB) on Linux.
# Produces OpenCore-unpatched.efi and OpenCore-patched-023283.efi in WORKDIR.
#
# Requirements: git gcc make python3 zip clang lld-link llvm-lib llvm-rc nasm iasl
# Tested with:  clang 22.1.8, lld 22.1.8, nasm 2.16.03, iasl 20210604,
#               python 3.9, gcc 11 on aarch64 Linux.
#
# Usage: build-reference.sh [WORKDIR]

set -euo pipefail
unset CDPATH

WORKDIR="${1:-$PWD/oc-build}"
OC_TAG="1.0.8"
AUDK_COMMIT="0672a009e9ca85753d240324d761341adf0291b3"
# OpenCore 1.0.8 release time (2026-09-27T21:44:35Z):
# pins __DATE__ = "Sep 27 2026" -> runtime version REL-108-2026-09-27.
export SOURCE_DATE_EPOCH="1790545475"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PATCH="$SCRIPT_DIR/../pair.patch"

if (( $# > 1 )) || [[ ${1:-} == --help ]]; then
  echo "Usage: $0 [new-work-directory]"
  exit "$(( $# > 1 ))"
fi
# Only ever replace the submodule placeholder in a fresh checkout.
mkdir -p -- "$(dirname -- "$WORKDIR")"
mkdir -- "$WORKDIR"
cd -- "$WORKDIR"

git clone --branch "$OC_TAG" --depth 1 \
  https://github.com/acidanthera/OpenCorePkg OpenCorePkg

test "$(git -C OpenCorePkg rev-parse HEAD)" = "6fe4d15cb66596d99d8cfedce69d8fc6dad71886"
mkdir UDK
(
  cd UDK
  git init -q
  git remote add origin https://github.com/acidanthera/audk
  git fetch -q --depth 1 origin "$AUDK_COMMIT"
  git checkout -q FETCH_HEAD
)

# audk lists OpenCorePkg as a submodule. OpenCorePkg's own build_oc.tool
# discards that submodule; here it is replaced by a symlink to the checkout.
cd UDK
git config -f .gitmodules --remove-section submodule.OpenCorePkg 2>/dev/null || true
git add .gitmodules
git rm --cached -q OpenCorePkg
if [[ -d OpenCorePkg ]]; then rmdir OpenCorePkg; fi
ln -s ../OpenCorePkg OpenCorePkg
git submodule update --init --recommend-shallow --depth 1
for p in ../OpenCorePkg/Patches/*; do
  git apply --ignore-whitespace "$p"
done
cd ..

make -C UDK/BaseTools -j"$(nproc)"

build_efi() {  # $1 = RELEASE|DEBUG  $2 = output file
  (
    cd UDK
    export WORKSPACE="$PWD"
    export EDK_TOOLS_PATH="$PWD/BaseTools"
    export CLANG_BIN=/usr/bin/
    export PATH="$PWD/BaseTools/BinWrappers/PosixLike:$PWD/BaseTools/Source/C/bin:$PATH"
    set +eu
    source ./edksetup.sh --reconfig >/dev/null || exit $?
    set -eu
    build -a X64 -b "$1" -t CLANGPDB -n 4 \
      -p OpenCorePkg/OpenCorePkg.dsc >/dev/null
  )
  cp "UDK/Build/OpenCorePkg/$1_CLANGPDB/X64/OpenCore.efi" "$2"
}

(cd OpenCorePkg && git apply --check "$PATCH")

build_efi RELEASE OpenCore-unpatched.efi
build_efi DEBUG   OpenCore-debug-unpatched.efi

(cd OpenCorePkg && git apply "$PATCH")

build_efi RELEASE OpenCore-patched-023283.efi
build_efi DEBUG   OpenCore-patched-023283-DEBUG.efi

sha256sum OpenCore-unpatched.efi \
          OpenCore-patched-023283.efi \
          OpenCore-debug-unpatched.efi \
          OpenCore-patched-023283-DEBUG.efi
