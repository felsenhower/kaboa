import io

import pytest

import kaboa

RECIPE = "# Pasta\n\nBoil @water.\n"
HTML_START = "<!doctype html>"
MD_START = "# Pasta\n"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "foo.kb").write_text(RECIPE)
    return tmp_path


def run(monkeypatch, *args):
    monkeypatch.setattr("sys.argv", ["kaboa", "compile", *map(str, args)])
    kaboa.main()


def stdin(monkeypatch, text=RECIPE):
    monkeypatch.setattr("sys.stdin", io.StringIO(text))


def read(path):
    return path.read_text(encoding="utf-8")


def test_the_output_defaults_to_html_next_to_the_input(folder, monkeypatch, capsys):
    run(monkeypatch, "foo.kb")
    assert read(folder / "foo.html").startswith(HTML_START)
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("name", ["md", "markdown"])
def test_the_format_option_picks_the_default_output_name(folder, monkeypatch, name):
    run(monkeypatch, "-f", name, "foo.kb")
    assert read(folder / "foo.md").startswith(MD_START)
    assert not (folder / "foo.html").exists()


def test_the_default_output_goes_next_to_an_input_in_another_directory(
    folder, monkeypatch
):
    (folder / "recipes").mkdir()
    (folder / "recipes" / "soup.kb").write_text(RECIPE)
    run(monkeypatch, "recipes/soup.kb")
    assert (folder / "recipes" / "soup.html").exists()


@pytest.mark.parametrize(
    ("output", "start"),
    [
        ("out.md", MD_START),
        ("out.markdown", MD_START),
        ("OUT.MD", MD_START),
        ("out.html", HTML_START),
        ("out.htm", HTML_START),
        ("out.txt", HTML_START),
        ("out", HTML_START),
    ],
)
def test_the_format_is_inferred_from_the_output_extension(
    folder, monkeypatch, output, start
):
    run(monkeypatch, "foo.kb", output)
    assert read(folder / output).startswith(start)


def test_an_explicit_format_wins_over_the_extension(folder, monkeypatch):
    run(monkeypatch, "-f", "md", "foo.kb", "out.html")
    assert read(folder / "out.html").startswith(MD_START)


def test_an_explicit_output_in_another_directory(folder, monkeypatch):
    (folder / "site").mkdir()
    run(monkeypatch, "foo.kb", "site/pasta.md")
    assert read(folder / "site" / "pasta.md").startswith(MD_START)


def test_reading_stdin_without_an_output_is_an_error(folder, monkeypatch, capsys):
    stdin(monkeypatch)
    with pytest.raises(SystemExit) as info:
        run(monkeypatch)
    assert info.value.code == 2
    assert "INPUT" in capsys.readouterr().err

    stdin(monkeypatch)
    with pytest.raises(SystemExit) as info:
        run(monkeypatch, "-")
    assert "needs an OUTPUT" in str(info.value.code)
    assert sorted(path.name for path in folder.iterdir()) == ["foo.kb"]


def test_stdin_to_a_file(folder, monkeypatch):
    stdin(monkeypatch)
    run(monkeypatch, "-", "foo.html")
    assert read(folder / "foo.html").startswith(HTML_START)


def test_stdin_to_a_markdown_file_infers_the_format(folder, monkeypatch):
    stdin(monkeypatch)
    run(monkeypatch, "-", "foo.md")
    assert read(folder / "foo.md").startswith(MD_START)


def test_stdin_to_stdout(folder, monkeypatch, capsys):
    stdin(monkeypatch)
    run(monkeypatch, "-f", "md", "-", "-")
    assert capsys.readouterr().out.startswith(MD_START)


def test_stdout_defaults_to_html(folder, monkeypatch, capsys):
    run(monkeypatch, "foo.kb", "-")
    assert capsys.readouterr().out.startswith(HTML_START)


def test_a_file_to_stdout_as_markdown(folder, monkeypatch, capsys):
    run(monkeypatch, "foo.kb", "-", "--format", "md")
    assert capsys.readouterr().out.startswith(MD_START)
    assert sorted(path.name for path in folder.iterdir()) == ["foo.kb"]


def test_the_input_is_never_overwritten(folder, monkeypatch):
    (folder / "recipe.md").write_text(RECIPE)
    for args in [
        ["-f", "md", "recipe.md"],
        ["recipe.md", "recipe.md"],
        ["recipe.md", "./recipe.md"],
        ["foo.kb", "foo.kb"],
    ]:
        with pytest.raises(SystemExit) as info:
            run(monkeypatch, *args)
        assert "refusing to overwrite" in str(info.value.code)
    assert read(folder / "recipe.md") == RECIPE
    assert read(folder / "foo.kb") == RECIPE


def test_syntax_errors_write_nothing(folder, monkeypatch, capsys):
    (folder / "bad.kb").write_text("Add @{oops")
    with pytest.raises(SystemExit) as info:
        run(monkeypatch, "bad.kb")
    assert info.value.code == 1
    assert "error: unclosed brace" in capsys.readouterr().err
    assert not (folder / "bad.html").exists()


def test_syntax_errors_from_stdin_are_named_after_it(folder, monkeypatch, capsys):
    stdin(monkeypatch, "Add @{oops")
    with pytest.raises(SystemExit):
        run(monkeypatch, "-", "-")
    assert "--> <stdin>:1:6" in capsys.readouterr().err


def test_warnings_go_to_stderr_and_the_output_is_still_written(
    folder, monkeypatch, capsys
):
    (folder / "warn.kb").write_text("$! @cheese\n\nStir.")
    run(monkeypatch, "warn.kb")
    assert "warning:" in capsys.readouterr().err
    assert (folder / "warn.html").exists()


def test_a_missing_input_is_reported(folder, monkeypatch):
    with pytest.raises(SystemExit) as info:
        run(monkeypatch, "missing.kb")
    assert "cannot read missing.kb" in str(info.value.code)


def test_an_unwritable_output_is_reported(folder, monkeypatch):
    with pytest.raises(SystemExit) as info:
        run(monkeypatch, "foo.kb", "nowhere/out.html")
    assert "cannot write nowhere/out.html" in str(info.value.code)


def test_the_format_option_rejects_unknown_formats(folder, monkeypatch, capsys):
    with pytest.raises(SystemExit) as info:
        run(monkeypatch, "-f", "pdf", "foo.kb")
    assert info.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_the_config_is_found_from_the_working_directory_for_stdin(
    folder, monkeypatch, capsys
):
    (folder / "kaboa.yaml").write_text("labels:\n  steps: Schritte\n")
    stdin(monkeypatch)
    run(monkeypatch, "-f", "md", "-", "-")
    assert "## Schritte" in capsys.readouterr().out


def test_the_config_is_found_from_the_inputs_directory(folder, monkeypatch, capsys):
    (folder / "kaboa.yaml").write_text("labels:\n  steps: Schritte\n")
    (folder / "recipes").mkdir()
    (folder / "recipes" / "r.kb").write_text(RECIPE)
    run(monkeypatch, "recipes/r.kb", "recipes/r.md")
    assert "## Schritte" in read(folder / "recipes" / "r.md")
