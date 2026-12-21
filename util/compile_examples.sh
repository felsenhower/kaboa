#!/usr/bin/env bash

set -euo pipefail
IFS=$'\n\t'

[ "${SHELLCHECK:-0}" == "1" ] && shellcheck "$0"

find ../examples -name '*.kb' | while read -r f ; do
    printf '\e[0;34mCompile "%s"...\e[0m\n' "$f"
    printf '\e[0;33mCompile to HTML...\e[0m\n'
    kaboa compile "$f"
    printf '\e[0;33mTake screenshot...\e[0m\n'
    node make_screenshots.js "${f%.kb}.html" "${f%.kb}.png"
    printf '\e[0;33mCrop image...\e[0m\n'
    magick "${f%.kb}.png" -fuzz 2% -trim +repage -bordercolor white -border 20 "${f%.kb}_cropped.png"
    mv "${f%.kb}_cropped.png" "${f%.kb}.png"
    printf '\e[0;33mOptimize PNG...\e[0m\n'
    zopflipng "${f%.kb}.png" "${f%.kb}_optimized.png"
    mv "${f%.kb}_optimized.png" "${f%.kb}.png"
done
