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
PJ_BUILD_DIR="${THIRD_PARTY_DIR}/pjsip-build"
PJ_INSTALL_DIR="${THIRD_PARTY_DIR}/pjsip-install"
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
DEPS=(qt cmake openh264 libvpx sdl2 opus ffmpeg openssl@3 coturn)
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

OPENSSL3_PREFIX="$(brew --prefix openssl@3)"
QT_PREFIX="$(brew --prefix qt)"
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
cp -f "${SITE_CONFIG_SRC}" "${PJ_SRC_DIR}/pjlib/include/pj/config_site.h"
echo "      已同步 config_site.h -> ${PJ_SRC_DIR}/pjlib/include/pj/config_site.h"

# 4. 构建并安装 PJSIP 2.18 静态库
if [ -f "${PJ_INSTALL_DIR}/lib/cmake/Pj/PjConfig.cmake" ] && [ "${REBUILD_PJSIP:-0}" != "1" ]; then
  echo "[4/5] 检测到已安装的 PJSIP 2.18 (${PJ_INSTALL_DIR})，跳过重编（如需重编请设置 REBUILD_PJSIP=1）"
else
  echo "[4/5] 使用 CMake 配置、编译并安装 PJSIP 2.18 静态库 ..."
  "${CMAKE_BIN}" -S "${PJ_SRC_DIR}" -B "${PJ_BUILD_DIR}" \
    -DCMAKE_INSTALL_PREFIX="${PJ_INSTALL_DIR}" \
    -DCMAKE_PREFIX_PATH="${BREW_PREFIX}" \
    -DOpenSSL_ROOT="${OPENSSL3_PREFIX}" \
    -DOPENSSL_ROOT_DIR="${OPENSSL3_PREFIX}" \
    -DBUILD_SHARED_LIBS=OFF \
    -DPJ_WITH_CXX=ON \
    -DPJ_BUILD_PJSUA2=ON \
    -DPJ_BUILD_APPS=ON \
    -DBUILD_TESTING=OFF
  "${CMAKE_BIN}" --build "${PJ_BUILD_DIR}" -j"${NCPU}"
  "${CMAKE_BIN}" --install "${PJ_BUILD_DIR}"
fi

# 5. 编译 BUPT-SipPhone 客户端并运行自检
echo "[5/5] 配置并编译 BUPT-SipPhone (Release) ..."
"${CMAKE_BIN}" -S "${CLIENT_DIR}" -B "${CLIENT_BUILD_DIR}" \
  -DCMAKE_BUILD_TYPE=Release \
  -DPJSIP_PREFIX="${PJ_INSTALL_DIR}" \
  -DCMAKE_PREFIX_PATH="${PJ_INSTALL_DIR};${QT_PREFIX};${BREW_PREFIX};${OPENSSL3_PREFIX}"
"${CMAKE_BIN}" --build "${CLIENT_BUILD_DIR}" -j"${NCPU}"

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
echo "  启动客户端示例: ${CLIENT_BIN} --profile alice --user 3001 --password bupt3001 --server 127.0.0.1 --port 5062"
echo "============================================================"
