set default-list := true

VERSION := `grep -oP '(?<=version = ")[^"]+' pyproject.toml`

# Bump version to NEW_VERSION
bump-version NEW_VERSION:
    @echo Bumping from version {{VERSION}} to {{NEW_VERSION}}
    sed -i "$(/usr/bin/printf 's/version = "%s"/version = "%s"/g' "{{VERSION}}" "{{NEW_VERSION}}")" pyproject.toml
    sed -i "$(/usr/bin/printf 's/"version"\s*:\s*"%s"/"version": "%s"/g' "{{VERSION}}" "{{NEW_VERSION}}")" vscode/package.json

check:
    uv run pytest
    uv run ruff check
    uv run ty check
