#!/usr/bin/env bash
# Build Newlib 4.4.0 for the FlowEVO r9-relative RAM relocation audit.
# Run with: wsl --exec bash demo/flowce/build_pic_newlib_wsl.sh
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$root"
dist="$root/.build/flowce/toolchain-dist"
toolchain="$root/.build/flowce/toolchain-linux"
build="$root/.build/flowce/newlib-pic-build"
target_flags='-mcpu=cortex-m33 -mthumb -Os -fPIC -msingle-pic-base -mpic-register=r9'
if [[ "${1:-}" == '--nontext-data' ]]; then
  build="$root/.build/flowce/newlib-pic-nontext-build"
  target_flags="$target_flags -mno-pic-data-is-text-relative"
elif [[ -n "${1:-}" ]]; then
  echo "Unknown option: $1" >&2
  exit 2
fi
source="$root/.build/flowce/newlib-4.4.0.20231231"
mkdir -p "$dist" "$toolchain" "$build"

if [[ -x "$toolchain/usr/bin/arm-none-eabi-gcc" ]]; then
  export PATH="$toolchain/usr/bin:$PATH"
fi
if ! command -v arm-none-eabi-gcc >/dev/null; then
  (
    cd "$dist"
    apt download 'gcc-arm-none-eabi=15:14.2.rel1-1' \
      'binutils-arm-none-eabi=2.45.50.20251209-1ubuntu1+23build1'
    printf '%s  %s\n' \
      '43e626970e5b2c7b25bf03fb84508a4aff6d85216544038ff80bf6363787c12d' \
      'gcc-arm-none-eabi_15%3a14.2.rel1-1_amd64.deb' \
      'abccb894e824f007bd2f969e2164d164d308badf507910f105c3c3641345b416' \
      'binutils-arm-none-eabi_2.45.50.20251209-1ubuntu1+23build1_amd64.deb' \
      | sha256sum -c -
    for package in ./*.deb; do dpkg-deb -x "$package" "$toolchain"; done
  )
  export PATH="$toolchain/usr/bin:$PATH"
fi
version="$(arm-none-eabi-gcc --version | head -n 1)"
if [[ "$version" != *'14.2.1 20241119'* ]]; then
  echo "Expected Arm GCC 14.2.1 20241119, got: $version" >&2
  exit 1
fi

archive="$dist/newlib-4.4.0.20231231.tar.gz"
if [[ ! -f "$archive" ]]; then
  curl -L --fail --silent --show-error \
    -o "$archive" \
    'https://sourceware.org/pub/newlib/newlib-4.4.0.20231231.tar.gz'
fi
printf '%s  %s\n' \
  '0c166a39e1bf0951dfafcd68949fe0e4b6d3658081d6282f39aeefc6310f2f13' \
  "$archive" | sha256sum -c -
if [[ ! -d "$source" ]]; then
  tar -xzf "$archive" -C "$root/.build/flowce"
fi
if [[ ! -f "$build/Makefile" ]]; then
  (
    cd "$build"
    "$source/configure" --target=arm-none-eabi \
      --prefix="$root/.build/flowce/newlib-pic-install" \
      --disable-multilib --disable-nls --disable-libgloss \
      CFLAGS_FOR_TARGET="$target_flags" \
      > configure.log 2>&1
  )
fi
make -C "$build" -j4 all-target-newlib > "$build/build.log" 2>&1
for name in libc.a libm.a; do
  path="$build/arm-none-eabi/newlib/$name"
  if [[ ! -s "$path" ]]; then
    echo "Missing built archive: $path" >&2
    exit 1
  fi
  sha256sum "$path"
done
