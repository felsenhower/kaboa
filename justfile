set default-list := true

VERSION := `grep -oP '(?<=version = ")[^"]+' pyproject.toml`

install:
    uv tool install --editable .

build-vscode-ext:
    cd vscode && npm install

check:
    uv run pytest
    uv run ruff check
    uv run ty check
    uv run ruff format --check

format:
    uv run ruff format

docs-serve:
    uv run --group docs mkdocs serve

docs-build:
    uv run --group docs mkdocs build --strict

# Bump version to NEW_VERSION
bump-version NEW_VERSION:
    @echo Bumping from version {{VERSION}} to {{NEW_VERSION}}
    sed -i "$(/usr/bin/printf 's/version = "%s"/version = "%s"/g' "{{VERSION}}" "{{NEW_VERSION}}")" pyproject.toml
    sed -i "$(/usr/bin/printf 's/"version"\s*:\s*"%s"/"version": "%s"/g' "{{VERSION}}" "{{NEW_VERSION}}")" vscode/package.json
