#!/usr/bin/env bash
#
# BUPT-SipPhone macOS 一键环境配置与源码编译脚本
# 兼容 Apple Silicon (/opt/homebrew) 与 Intel Mac (/usr/local)
#
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CLIENT_DIR="${PROJECT_ROOT}/client"
THIRD_PARTY_DIR="${CLIENT_DIR}/third_party"
PJ_SRC_DIR="${THIRD_PARTY_DIR}/pjproject"
PJ_BUILD_DIR="${THIRD_PARTY_DIR}/pjsip-build-macos"
PJ_INSTALL_DIR="${THIRD_PARTY_DIR}/pjsip-install-macos"
CLIENT_BUILD_DIR="${CLIENT_DIR}/build"
SITE_CONFIG_SRC="${CLIENT_DIR}/config/config_site.h"
PJSIP_TAG="2.18"

echo "============================================================"
echo "  BUPT-SipPhone macOS 一键编译环境安装脚本"
echo "  项目根目录: ${PROJECT_ROOT}"
echo "  系统架构  : $(uname -m) ($(sw_vers -productVersion 2>/dev/null || uname -r))"
echo "============================================================"

# 1. 检查 Xcode Command Line Tools 与 Homebrew
if ! xcode-select -p >/dev/null 2>&1; then
  echo "[错误] 未检测到 Xcode Command Line Tools，请先运行: xcode-select --install"
  exit 1
fi

if ! command -v brew >/dev/null 2>&1; then
  echo "[错误] 未检测到 Homebrew，请先安装 Homebrew: https://brew.sh"
  exit 1
fi

BREW_PREFIX="$(brew --prefix)"
export PATH="${BREW_PREFIX}/bin:${BREW_PREFIX}/sbin:${PATH}"
NCPU="$(sysctl -n hw.ncpu 2>/dev/null || echo 4)"
echo "[1/5] 检测到 Homebrew 前缀: ${BREW_PREFIX} (并行核心数: ${NCPU})"

# 2. 安装 Homebrew 构建与多媒体依赖
DEPS=(qtbase cmake pkgconf openh264 libvpx opus coturn)
MISSING=()
for pkg in "${DEPS[@]}"; do
  if ! brew list --formula "${pkg}" >/dev/null 2>&1; then
    MISSING+=("${pkg}")
  fi
done

if [ "${#MISSING[@]}" -gt 0 ]; then
  echo "[2/5] 安装缺失的 Homebrew 依赖: ${MISSING[*]}"
  HOMEBREW_NO_AUTO_UPDATE=1 brew install "${MISSING[@]}"
else
  echo "[2/5] 所有 Homebrew 依赖均已安装 (${DEPS[*]})"
fi

QT_PREFIX="$(brew --prefix qtbase)"
CMAKE_BIN="${BREW_PREFIX}/bin/cmake"

# 3. 克隆 PJSIP 2.18 并同步 config_site.h
mkdir -p "${THIRD_PARTY_DIR}"
if [ ! -f "${PJ_SRC_DIR}/CMakeLists.txt" ]; then
  echo "[3/5] 浅克隆 PJSIP ${PJSIP_TAG} 至 ${PJ_SRC_DIR} ..."
  git clone --depth 1 --branch "${PJSIP_TAG}" https://github.com/pjsip/pjproject.git "${PJ_SRC_DIR}"
else
  echo "[3/5] 已存在 PJSIP 源码目录: ${PJ_SRC_DIR}"
fi

if [ ! -f "${SITE_CONFIG_SRC}" ]; then
  echo "[错误] 缺少配置文件: ${SITE_CONFIG_SRC}"
  exit 1
fi
if [ "$(git -C "$PJ_SRC_DIR" rev-parse HEAD)" != "bd4a7189d83d94237b6f42f3b8274664dbe6ff94" ]; then
  echo "PJSIP 源码版本不符，请将已有目录另存，再重新运行脚本"
  exit 1
fi
if ! git -C "$PJ_SRC_DIR" diff --quiet HEAD --; then
  echo "检测到第三方源码修改，请使用干净的 pjproject 2.18 目录"
  exit 1
fi
if ! cmp -s "$SITE_CONFIG_SRC" "$PJ_SRC_DIR/pjlib/include/pj/config_site.h"; then
  cp "$SITE_CONFIG_SRC" "$PJ_SRC_DIR/pjlib/include/pj/config_site.h"
fi

# 4. Always reconfigure and incrementally build. A prior installation might
# have different config_site.h, Qt or codec packages.
echo "[4/5] 构建 PJSIP 2.18 静态库 ..."
"$CMAKE_BIN" -S "$PJ_SRC_DIR" -B "$PJ_BUILD_DIR" \
  -DCMAKE_PROJECT_pjproject_INCLUDE="$CLIENT_DIR/config/pj_ice_update.cmake" \
  -DCMAKE_INSTALL_PREFIX="$PJ_INSTALL_DIR" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_PREFIX_PATH="$BREW_PREFIX" -DBUILD_SHARED_LIBS=OFF \
  -DPJ_BUILD_PJSUA2=OFF -DPJ_BUILD_APPS=OFF -DBUILD_TESTING=OFF \
  -DPJLIB_WITH_SSL=darwin -DSRTP_WITH_OPENSSL=OFF \
  -DPJMEDIA_WITH_VIDEO=ON -DPJMEDIA_WITH_FFMPEG=OFF -DPJMEDIA_WITH_VIDEODEV_SDL=OFF \
  -DPJMEDIA_WITH_OPEN_H264_CODEC=ON -DPJMEDIA_WITH_VPX_CODEC=ON -DPJMEDIA_WITH_OPUS_CODEC=ON \
  -DPJMEDIA_WITH_VID_TOOLBOX_CODEC=ON -DPJMEDIA_WITH_VIDEODEV_DARWIN=ON
for feature in OPEN_H264_CODEC VPX_CODEC OPUS_CODEC VIDEODEV_DARWIN VID_TOOLBOX_CODEC; do
  grep -q "^PJMEDIA_WITH_$feature:BOOL=ON" "$PJ_BUILD_DIR/CMakeCache.txt" || { echo "缺少 $feature"; exit 1; }
done
"$CMAKE_BIN" --build "$PJ_BUILD_DIR" -j"$NCPU"
"$CMAKE_BIN" --install "$PJ_BUILD_DIR"

# 5. 编译 BUPT-SipPhone 客户端并运行自检
echo "[5/5] 配置并编译 BUPT-SipPhone (Release) ..."
"${CMAKE_BIN}" -S "${CLIENT_DIR}" -B "${CLIENT_BUILD_DIR}" \
  -DCMAKE_BUILD_TYPE=Release \
  -DPJSIP_PREFIX="${PJ_INSTALL_DIR}" \
  -DCMAKE_PREFIX_PATH="${PJ_INSTALL_DIR};${QT_PREFIX};${BREW_PREFIX}"
"${CMAKE_BIN}" --build "${CLIENT_BUILD_DIR}" -j"${NCPU}"

ctest --test-dir "$CLIENT_BUILD_DIR" --output-on-failure
CLIENT_BIN="${CLIENT_BUILD_DIR}/BUPT-SipPhone"
if [ ! -x "${CLIENT_BIN}" ]; then
  echo "[错误] 未找到编译产物: ${CLIENT_BIN}"
  exit 1
fi

echo ""
echo "=== 运行引擎自检 (--self-test --null-audio) ==="
"${CLIENT_BIN}" --self-test --null-audio

echo ""
echo "============================================================"
echo "  编译与自检全部通过！"
echo "  客户端路径: ${CLIENT_BIN}"
echo "  启动本地服务端: ${PROJECT_ROOT}/server/start_testbed.sh"
echo "  启动客户端示例: ${CLIENT_BIN} --profile alice --local-demo --user 3001 --port 5062"
echo "============================================================"
