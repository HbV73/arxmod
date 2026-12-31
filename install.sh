#!/usr/bin/env bash
set -euo pipefail
main() (
    file=$(mktemp)
    trap 'rm -f -- "$file"' EXIT
    curl -q --proto '=https' --proto-redir '=https' -fsSL --retry 3 \
        https://github.com/HbV73/arxmod/releases/latest/download/install.sh -o "$file"
    bash "$file" "$@"
)
main "$@"
