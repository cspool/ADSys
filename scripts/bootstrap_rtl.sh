#!/usr/bin/env bash
set -euo pipefail

missing=()
for tool in iverilog vvp verilator yosys; do
  command -v "${tool}" >/dev/null 2>&1 || missing+=("${tool}")
done

if [ "${#missing[@]}" -gt 0 ]; then
  packages=(iverilog verilator yosys)
  if [ "$(id -u)" = "0" ]; then
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${packages[@]}"
  elif command -v sudo >/dev/null 2>&1 && sudo -n true 2>/dev/null; then
    sudo apt-get update -qq
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${packages[@]}"
  else
    echo "Missing RTL tools: ${missing[*]}" >&2
    echo "Install packages: ${packages[*]}" >&2
    exit 1
  fi
fi

iverilog -V 2>&1 | sed -n '1p'
verilator --version
yosys -V

