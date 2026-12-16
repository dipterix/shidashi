"""The installed package: its version and the files it ships."""

from importlib import metadata, resources

import shidashi

# The bslib-bare template's www/ folder, which the build copies from R's
# template (pkg-py/hatch_build.py)
WWW = resources.files("shidashi") / "builtin-templates" / "bslib-bare" / "www"


def test_version_matches_metadata():
    assert shidashi.__version__ == "0.1.0.dev0"
    assert metadata.version("shidashi") == shidashi.__version__


def test_bundled_browser_assets():
    for name in ("shidashi/js/index.js", "shidashi/css/shidashi.css", "favicon.ico"):
        assert WWW.joinpath(*name.split("/")).is_file(), name


def test_bundled_mcp_proxy():
    proxy = resources.files("shidashi") / "mcp-proxy" / "shidashi-proxy.mjs"
    assert proxy.is_file()
