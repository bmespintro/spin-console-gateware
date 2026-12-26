# Sphinx settings, see https://www.sphinx-doc.org/en/master/usage/configuration.html
project = "spin-console-gateware"
author = "Bence Göblyös"
copyright = author
html_title = project
html_theme = "furo"

extensions = ["myst_parser"]  # for pages in Markdown
myst_heading_anchors = 3  # headings can be linked as page.md#heading, as on GitHub
