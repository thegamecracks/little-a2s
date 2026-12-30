"""Sphinx configuration for the little-a2s documentation."""

# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html
# ruff: noqa: A001, ANN001, D103, FBT001, PLR0913, PLR0917

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information

from docutils import nodes
from sphinx.application import Sphinx
from sphinx_llm.markdown_builder import SphinxLlmMarkdownTranslator
from sphinx_markdown_builder.contexts import IndentContext

import little_a2s

project = "little-a2s"
copyright = "2025, thegamecracks"
author = "thegamecracks"
release = little_a2s.__version__

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.intersphinx",
    "sphinx_autodoc_typehints",
    "sphinx_llm.txt",
]

templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

# https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html#configuration
autodoc_default_options = {
    "inherited-members": True,
    "show-inheritance": True,
    "members": True,
}
autodoc_member_order = "groupwise"
# Inherited stdlib methods like Sequence.count have old-style docstrings that
# look like signatures to autodoc. Prefer the actual signatures instead.
autodoc_docstring_signature = False

# Warn about all missing cross-references so broken links are caught.
nitpicky = True
nitpick_ignore = [
    # Private mixin and protocol appear in annotations or inheritance lines,
    # but are not part of the public API.
    ("py:class", "little_a2s.enums._EnumReprMixin"),
    ("py:class", "little_a2s.cli._query.ClientFactory"),
    # autodoc resolves these to their runtime modules, but Python's inventory
    # exports them under the public asyncio aliases.
    ("py:class", "asyncio.protocols.DatagramProtocol"),
    ("py:class", "asyncio.transports.DatagramTransport"),
]

# https://www.sphinx-doc.org/en/master/usage/extensions/intersphinx.html
intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
}

# https://github.com/tox-dev/sphinx-autodoc-typehints
always_document_param_types = True
always_use_bars_union = True

# sphinx-markdown-builder has no visitor for abbreviation nodes, which Sphinx 9
# uses for the "*" keyword-only parameter separator in signatures. Suppress the
# warning; sphinx-llm still preserves the node's source in the Markdown output.
llms_txt_suppress_unknown_node_warnings = ["abbreviation"]

# Build Markdown after the HTML build so it can reuse the HTML doctrees. The
# default parallel subprocess performs a separate full read, including fetching
# intersphinx inventories again, which makes incremental doc builds much slower.
llms_txt_build_parallel = False


class SphinxLlmAdmonitionTranslator(SphinxLlmMarkdownTranslator):
    """Render generic admonitions as titled Markdown blockquotes."""

    def visit_meta(self, node: nodes.meta) -> None:
        """Skip document metadata nodes in Markdown output."""
        raise nodes.SkipNode

    def visit_admonition(self, node: nodes.admonition) -> None:
        """Start a blockquote for an admonition."""
        self._push_context(IndentContext("> ", empty=True))

    def depart_admonition(self, node: nodes.admonition) -> None:
        """End an admonition blockquote."""
        self._pop_context(node)

    def visit_title(self, node: nodes.title) -> None:
        """Render an admonition title as a bold blockquote paragraph."""
        if isinstance(node.parent, nodes.admonition):
            self.add(f"**{node.astext()}**", prefix_eol=1, suffix_eol=2)
            raise nodes.SkipNode
        super().visit_title(node)

    def depart_title(self, node: nodes.title) -> None:
        """End a non-admonition title section."""
        self._pop_context(node)


# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = "sphinx_book_theme"
html_theme_options = {
    "repository_url": "https://github.com/thegamecracks/little-a2s",
    "repository_branch": "main",
    "use_repository_button": True,
    "use_download_button": False,
    "use_fullscreen_button": False,
}


def skip_init(app: Sphinx, what: str, name: str, obj, skip: bool, options) -> bool | None:
    # https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html#event-autodoc-skip-member
    if what == "method" and name == "__init__":
        return True
    return None


def setup(app: Sphinx) -> None:
    app.set_translator("llms-markdown", SphinxLlmAdmonitionTranslator, override=True)
    app.connect("autodoc-skip-member", skip_init)
