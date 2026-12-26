

def on_page_markdown(markdown, page, config, files):
    if "<!-- DEFAULT_CONFIG -->" not in markdown:
        return markdown
    from kaboa.config import Config, dump_config
    config_yaml = dump_config(Config())
    replacement = f"```yaml\n{config_yaml}```"
    return markdown.replace("<!-- DEFAULT_CONFIG -->", replacement)
