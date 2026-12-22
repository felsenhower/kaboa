#!/usr/bin/env bash

set -euo pipefail
IFS=$'\n\t'

[ "${SHELLCHECK:-0}" == "1" ] && shellcheck "$0"

# Dependencies:
#   - kaboa
#   - node
#   - imagemagick
#   - zopflipng
#   - termframe
# Prerequisites:
#   Run `npm install` in this directory.

find ../examples -name '*.kb' | while read -r f ; do
    printf '\e[0;34mCompile "%s"...\e[0m\n' "$f"
    printf '\e[0;33m[HTML] Compile to HTML...\e[0m\n'
    kaboa compile "$f" "${f%.kb}_html.html"
    printf '\e[0;33m[HTML] Take screenshot...\e[0m\n'
    node make_screenshots.js "${f%.kb}_html.html" "${f%.kb}_html.png"
    printf '\e[0;33m[HTML] Crop image...\e[0m\n'
    magick "${f%.kb}_html.png" -fuzz 2% -trim +repage -bordercolor white -border 20 "${f%.kb}_html_cropped.png"
    mv "${f%.kb}_html_cropped.png" "${f%.kb}_html.png"
    printf '\e[0;33m[HTML] Optimize PNG...\e[0m\n'
    zopflipng "${f%.kb}_html.png" "${f%.kb}_html_optimized.png"
    mv "${f%.kb}_html_optimized.png" "${f%.kb}_html.png"
    
    (
        printf '\e[0;33m[Term] Take screenshot...\e[0m\n'
        cd "$(dirname "$f")"
        termframe \
          --window false \
          --show-command \
          --font-size 16 \
          --width auto \
          --height auto \
          --mode dark \
          --output "$(basename "${f%.kb}_term.svg")" \
          -- \
          kaboa show "$(basename "$f")"
    )
done
