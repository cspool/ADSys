#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd -P)"
PROJECT_DIR="$(cd -- "${SCRIPT_DIR}/.." >/dev/null 2>&1 && pwd -P)"
UV_BIN="${UV_BIN:-$(command -v uv || true)}"
UNIAD_DIR="${UNIAD_DIR:-${PROJECT_DIR}/.cache/UniAD}"
UNIAD_REV="${UNIAD_REV:-7903eadbcf5a5592b90990c02ab9ff15ba332129}"

if [ -z "${UV_BIN}" ]; then
  install_dir="${PROJECT_DIR}/.cache/bin"
  mkdir -p "${install_dir}"
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="${install_dir}" sh
  UV_BIN="${install_dir}/uv"
fi

cd "${PROJECT_DIR}"
"${PROJECT_DIR}/scripts/bootstrap_rtl.sh"
"${UV_BIN}" python install 3.11
"${UV_BIN}" sync --python 3.11 --extra dev --link-mode copy

mkdir -p "$(dirname -- "${UNIAD_DIR}")"
if [ ! -d "${UNIAD_DIR}/.git" ]; then
  git clone --filter=blob:none --no-checkout https://github.com/OpenDriveLab/UniAD.git "${UNIAD_DIR}"
fi
git -C "${UNIAD_DIR}" fetch --depth 1 origin "${UNIAD_REV}"
git -C "${UNIAD_DIR}" checkout --detach "${UNIAD_REV}"

mkdir -p artifacts
"${PROJECT_DIR}/.venv/bin/adsys" inspect-uniad \
  --root "${UNIAD_DIR}" \
  --output "${PROJECT_DIR}/artifacts/uniad_source_manifest.json"

echo "ADSys environment ready: ${PROJECT_DIR}/.venv"
