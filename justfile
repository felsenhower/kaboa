set default-list := true

check:
    uv run pytest
    uv run ruff check
    uv run ty check
