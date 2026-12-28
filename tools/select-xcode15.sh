#!/usr/bin/env bash
# Select an Xcode 15.4 toolchain and verify the iig used by the XNU build.
#
# xnu-8796 needs the Xcode 15 iig ABI. Xcode 16's iig emits
# IORPC.kernelContent, which xnu-8796 does not define. The selected
# macos-26-intel runner reports Xcode 26.6 / iig DriverKit-440 (the probe did
# not test Xcode 15.4), so this script either uses a pre-provisioned Xcode
# (XCODE15_DEVELOPER_DIR) or installs Xcode 15.4 with xcodes when
# INSTALL_XCODE15=true.

set -euo pipefail

TARGET_XCODE_VERSION="${TARGET_XCODE_VERSION:-15.4}"
EXPECTED_IIG_VERSION="${EXPECTED_IIG_VERSION:-DriverKit-286}"
INSTALL_XCODE15="${INSTALL_XCODE15:-false}"
XCODE15_DEVELOPER_DIR="${XCODE15_DEVELOPER_DIR:-}"

fail() {
  echo "ERROR: $*" >&2
  exit 1
}

resolve_path() {
  if command -v python3 >/dev/null 2>&1; then
    python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$1"
  else
    (cd "$(dirname "$1")" && printf '%s/%s\n' "$(pwd -P)" "$(basename "$1")")
  fi
}

normalize_dev_dir() {
  local path="$1"
  if [[ -d "$path/Contents/Developer" ]]; then
    path="$path/Contents/Developer"
  fi
  [[ -d "$path" ]] || return 1
  resolve_path "$path"
}

find_installed_xcode15() {
  local candidate
  for candidate in \
    "/Applications/Xcode_${TARGET_XCODE_VERSION}.app/Contents/Developer" \
    "/Applications/Xcode-${TARGET_XCODE_VERSION}.app/Contents/Developer" \
    "/Applications/Xcode_${TARGET_XCODE_VERSION}.0.app/Contents/Developer" \
    "/Applications/Xcode-${TARGET_XCODE_VERSION}.0.app/Contents/Developer"; do
    if [[ -d "$candidate" ]]; then
      normalize_dev_dir "$candidate" && return 0
    fi
  done

  for candidate in /Applications/Xcode*"${TARGET_XCODE_VERSION}"*.app; do
    [[ -d "$candidate" ]] || continue
    normalize_dev_dir "$candidate" && return 0
  done
  return 1
}

install_xcode15() {
  command -v xcodes >/dev/null 2>&1 || fail "xcodes is required when INSTALL_XCODE15=true"

  if [[ ! -t 0 ]] && { [[ -z "${XCODES_USERNAME:-}" ]] || [[ -z "${XCODES_PASSWORD:-}" ]]; }; then
    fail "INSTALL_XCODE15=true requires XCODES_USERNAME and XCODES_PASSWORD secrets in non-interactive mode; alternatively provide a pre-provisioned Xcode 15.4 through XCODE15_DEVELOPER_DIR"
  fi

  echo "Installing Xcode ${TARGET_XCODE_VERSION} with xcodes..."
  if ! xcodes install "$TARGET_XCODE_VERSION" \
      --experimental-unxip --no-superuser --empty-trash --directory /Applications; then
    fail "xcodes install ${TARGET_XCODE_VERSION} failed (Apple ID 2FA can block unattended xcodes installs; use a pre-provisioned Xcode 15.4 via XCODE15_DEVELOPER_DIR if needed)"
  fi
}

DEV_DIR=""
INSTALLED_NOW=false

if [[ -n "$XCODE15_DEVELOPER_DIR" ]]; then
  DEV_DIR="$(normalize_dev_dir "$XCODE15_DEVELOPER_DIR")" \
    || fail "XCODE15_DEVELOPER_DIR is not a valid Xcode Developer directory: $XCODE15_DEVELOPER_DIR"
else
  DEV_DIR="$(find_installed_xcode15 || true)"
  if [[ -z "$DEV_DIR" ]]; then
    if [[ "$INSTALL_XCODE15" == "true" ]]; then
      install_xcode15
      INSTALLED_NOW=true
      DEV_DIR="$(find_installed_xcode15 || true)"
    fi
  fi
fi

if [[ -z "$DEV_DIR" ]]; then
  fail "Xcode ${TARGET_XCODE_VERSION} not found. Set the repository variable XCODE15_DEVELOPER_DIR to a pre-provisioned Xcode 15.4, or dispatch with install_xcode15=true and XCODES_USERNAME/XCODES_PASSWORD secrets. Xcode 16 is intentionally not selected."
fi

export DEVELOPER_DIR="$DEV_DIR"
DEV_REAL="$(resolve_path "$DEV_DIR")"

if [[ "$INSTALLED_NOW" == "true" || "${GITHUB_ACTIONS:-}" == "true" ]]; then
  sudo env DEVELOPER_DIR="$DEV_DIR" xcodebuild -license accept
  if ! env DEVELOPER_DIR="$DEV_DIR" xcodebuild -checkFirstLaunchStatus >/dev/null 2>&1; then
    sudo env DEVELOPER_DIR="$DEV_DIR" xcodebuild -runFirstLaunch
  fi
fi

XCODE_BUILD_INFO="$(env DEVELOPER_DIR="$DEV_DIR" xcodebuild -version 2>&1)" \
  || fail "xcodebuild -version failed for $DEV_DIR"
printf '%s\n' "$XCODE_BUILD_INFO"

XCODE_VERSION="$(printf '%s\n' "$XCODE_BUILD_INFO" | sed -n 's/^Xcode \([0-9][0-9.]*\).*/\1/p' | head -1)"
if [[ "$XCODE_VERSION" != "$TARGET_XCODE_VERSION" && "$XCODE_VERSION" != "${TARGET_XCODE_VERSION}.0" ]]; then
  fail "Expected Xcode ${TARGET_XCODE_VERSION}, got '${XCODE_VERSION:-unknown}' at $DEV_DIR; refusing to use an unexpected Xcode/iig"
fi

SDK_PATH="$(env DEVELOPER_DIR="$DEV_DIR" xcrun --sdk macosx --show-sdk-path 2>/dev/null || true)"
[[ -n "$SDK_PATH" && -d "$SDK_PATH" ]] || fail "xcrun could not resolve a valid macOS SDK in $DEV_DIR"
SDK_REAL="$(resolve_path "$SDK_PATH")"
case "$SDK_REAL" in
  "$DEV_REAL"/*) ;;
  *) fail "Refusing macOS SDK outside the selected Xcode: $SDK_REAL (selected $DEV_REAL)" ;;
esac

CLANG="$(env DEVELOPER_DIR="$DEV_DIR" xcrun --find clang 2>/dev/null || true)"
[[ -n "$CLANG" && -x "$CLANG" ]] || fail "xcrun could not find clang in $DEV_DIR"
CLANG_REAL="$(resolve_path "$CLANG")"
case "$CLANG_REAL" in
  "$DEV_REAL"/*) ;;
  *) fail "Refusing clang outside the selected Xcode: $CLANG_REAL (selected $DEV_REAL)" ;;
esac

IIG="$(env DEVELOPER_DIR="$DEV_DIR" xcrun --find iig 2>/dev/null || true)"
[[ -n "$IIG" && -x "$IIG" ]] || fail "xcrun could not find an executable iig in $DEV_DIR"

IIG_REAL="$(resolve_path "$IIG")"
case "$IIG_REAL" in
  "$DEV_REAL"/*) ;;
  *) fail "Refusing iig outside the selected Xcode: $IIG_REAL (selected $DEV_REAL)" ;;
esac

STRINGS_BIN="/usr/bin/strings"
[[ -x "$STRINGS_BIN" ]] || STRINGS_BIN="$(command -v strings || true)"
[[ -n "$STRINGS_BIN" ]] || fail "strings is required for the iig version preflight"

# iig stamps generated headers/impls with "iig(DriverKit-<version>)". That
# token is embedded in the toolchain binary; require exactly DriverKit-286.
IIG_VERSIONS="$("$STRINGS_BIN" "$IIG_REAL" 2>/dev/null | grep -Eo 'DriverKit-[0-9]+(\.[0-9]+)*' | sort -u || true)"
if [[ "$IIG_VERSIONS" != "$EXPECTED_IIG_VERSION" ]]; then
  fail "Unexpected iig version at $IIG_REAL: '${IIG_VERSIONS:-unknown}' (expected ${EXPECTED_IIG_VERSION}; Xcode 16 iig is incompatible with xnu-8796)"
fi

if [[ "${GITHUB_ACTIONS:-}" == "true" ]]; then
  sudo xcode-select -s "$DEV_DIR"
fi

if [[ -n "${GITHUB_ENV:-}" ]]; then
  {
    echo "DEVELOPER_DIR=$DEV_DIR"
    echo "XCODE15_DEVELOPER_DIR=$DEV_DIR"
  } >> "$GITHUB_ENV"
fi

echo "Selected Xcode ${XCODE_VERSION} at ${DEV_DIR}"
echo "Verified iig ${IIG_VERSIONS} at ${IIG_REAL}"
