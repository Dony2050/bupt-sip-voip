#!/bin/bash
# Standalone arm64 release. Do not mix Homebrew libraries into the bundle.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
base="${BUPT_MAC_BUILD_DIR:-$(mktemp -d /tmp/bupt-sip-build.XXXXXXXX)}"
qt="${BUPT_QT_ROOT:-$base/qt/6.8.3/macos}"
dest="${1:-$base/package-$(date +%Y%m%d-%H%M%S)}"
jobs="${BUPT_JOBS:-6}"
[ "$(uname -sm)" = "Darwin arm64" ] || { echo "Apple Silicon macOS required"; exit 2; }
case "$base" in /*) ;; *) echo "BUPT_MAC_BUILD_DIR must be absolute"; exit 2;; esac
case "$base" in *" "*) echo "Use a build path without spaces for libvpx"; exit 2;; esac
for tool in git cmake pkg-config make python3 codesign lipo otool; do
    command -v "$tool" >/dev/null || { echo "Required tool missing: $tool"; exit 2; }
done
mkdir -p "$base"
echo "Build directory $base"
if [ ! -f "$qt/lib/cmake/Qt6/Qt6Config.cmake" ]; then
    [ -z "${BUPT_QT_ROOT:-}" ] || { echo "Invalid BUPT_QT_ROOT"; exit 2; }
    python3 -m venv "$base/aqt-venv"
    "$base/aqt-venv/bin/python" -m pip install aqtinstall==3.3.0
    ( cd "$base" && "$base/aqt-venv/bin/aqt" install-qt mac desktop 6.8.3 clang_64 -O "$base/qt" --archives qtbase )
fi
[ "$("$qt/bin/qmake" -query QT_VERSION)" = 6.8.3 ] || { echo "Select Qt 6.8.3"; exit 2; }

checkout_dep() {
    local repo="$1" name="$2" tag="$3" rev="$4"
    if [ ! -d "$base/$name/.git" ]; then
        git clone --depth 1 --branch "$tag" "https://github.com/$repo.git" "$base/$name"
    fi
    [ "$(git -C "$base/$name" rev-parse HEAD)" = "$rev" ] || { echo "Unexpected $name revision"; exit 2; }
    git -C "$base/$name" diff --quiet HEAD -- || { echo "Modified dependency $name. Use a fresh directory"; exit 2; }
}
checkout_dep xiph/opus opus v1.5.2 ddbe48383984d56acd9e1ab6a090c54ca6b735a6
checkout_dep cisco/openh264 openh264 v2.6.0 652bdb7719f30b52b08e506645a7322ff1b2cc6f
checkout_dep webmproject/libvpx libvpx v1.15.2 d168454ecd099805c675d4a98c66f4891373302a
checkout_dep pjsip/pjproject pjproject 2.18 bd4a7189d83d94237b6f42f3b8274664dbe6ff94

export MACOSX_DEPLOYMENT_TARGET=13.0
unset DYLD_FRAMEWORK_PATH DYLD_LIBRARY_PATH CMAKE_PREFIX_PATH CPATH LIBRARY_PATH
export PKG_CONFIG_LIBDIR="$base/deps/lib/pkgconfig"
export PKG_CONFIG_PATH="$PKG_CONFIG_LIBDIR"
prefix="$base/deps"
cmake -S "$base/opus" -B "$base/opus-build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DOPUS_BUILD_TESTING=OFF -DOPUS_BUILD_PROGRAMS=OFF -DCMAKE_INSTALL_PREFIX="$prefix"
cmake --build "$base/opus-build" -j"$jobs"
cmake --install "$base/opus-build"
make -C "$base/openh264" -j"$jobs" OS=darwin ARCH=arm64 PREFIX="$prefix" install-static
mkdir -p "$base/vpx-build"
(
  cd "$base/vpx-build"
  "$base/libvpx/configure" --target=arm64-darwin24-gcc --prefix="$prefix" --disable-examples --disable-tools --disable-docs --disable-unit-tests --disable-shared --enable-pic
  make -j"$jobs"
  make install
)
for lib in "$prefix"/lib/lib{vpx,openh264,opus}.a; do
    test "$(lipo -archs "$lib")" = arm64
done

cp "$root/client/config/config_site.h" "$base/pjproject/pjlib/include/pj/config_site.h"
cmake -S "$base/pjproject" -B "$base/pj-build" \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64 \
    -DCMAKE_PROJECT_pjproject_INCLUDE="$root/client/config/pj_ice_update.cmake" \
    -DCMAKE_INSTALL_PREFIX="$base/pj-install" -DCMAKE_PREFIX_PATH="$base/deps" \
    -DCMAKE_IGNORE_PREFIX_PATH="/opt/homebrew;/usr/local" \
    -DBUILD_SHARED_LIBS=OFF -DPJ_BUILD_APPS=OFF -DPJ_BUILD_PJSUA2=OFF -DBUILD_TESTING=OFF \
    -DPJLIB_WITH_SSL=darwin -DSRTP_WITH_OPENSSL=OFF \
    -DPJMEDIA_WITH_VIDEO=ON -DPJMEDIA_WITH_FFMPEG=OFF -DPJMEDIA_WITH_VIDEODEV_SDL=OFF \
    -DPJMEDIA_WITH_OPEN_H264_CODEC=ON -DPJMEDIA_WITH_VPX_CODEC=ON -DPJMEDIA_WITH_OPUS_CODEC=ON \
    -DPJMEDIA_WITH_VID_TOOLBOX_CODEC=ON -DPJMEDIA_WITH_VIDEODEV_DARWIN=ON
for feature in OPEN_H264_CODEC VPX_CODEC OPUS_CODEC VIDEODEV_DARWIN VID_TOOLBOX_CODEC; do
  grep -q "^PJMEDIA_WITH_$feature:BOOL=ON" "$base/pj-build/CMakeCache.txt" || exit 1
done
cmake --build "$base/pj-build" -j"$jobs"
cmake --install "$base/pj-build"

cmake -S "$root/client" -B "$base/client-build" \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_DEPLOYMENT_TARGET=13.0 -DCMAKE_OSX_ARCHITECTURES=arm64 \
  -DBUPT_SEARCH_HOMEBREW=OFF -DPJSIP_PREFIX="$base/pj-install" \
  -DQt6_DIR="$qt/lib/cmake/Qt6" -DCMAKE_PREFIX_PATH="$base/pj-install;$qt;$base/deps" \
  -DCMAKE_IGNORE_PREFIX_PATH="/opt/homebrew;/usr/local"
cmake --build "$base/client-build" -j"$jobs"
ctest --test-dir "$base/client-build" --output-on-failure
otool -L "$base/client-build/BUPT-SipPhone"
"$base/client-build/BUPT-SipPhone" --self-test --null-audio --local-ip 127.0.0.1
python3 -m venv "$base/freezer"
"$base/freezer/bin/python" -m pip install "pyinstaller==6.16.0"
"$base/freezer/bin/python" "$root/scripts/package_macos.py" --base "$base" --qt "$qt" --output "$dest"
