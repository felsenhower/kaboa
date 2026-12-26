def on_page_markdown(markdown, page, config, files):
    def get_default_config(markdown):
        from kaboa.config import Config, dump_config

        config_yaml = dump_config(Config())
        replacement = f"```yaml\n{config_yaml}```"
        return replacement

    def get_default_css(markdown):
        from kaboa.render import _CSS

        replacement = f"```css\n{_CSS}```"
        return replacement

    text_replacements = {
        "DEFAULT_CONFIG": get_default_config,
        "DEFAULT_CSS": get_default_css,
    }

    for k, v in text_replacements.items():
        placeholder = f"<!-- {k} -->"
        if placeholder in markdown:
            markdown = markdown.replace(placeholder, v(markdown))
    return markdown
