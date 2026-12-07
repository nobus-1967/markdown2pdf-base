"""Convert Markdown to PDF via markdown2html5-base and pure XeLaTeX (no pandoc)."""

from markdown2pdf_base.converter import convert, convert_file

__version__ = "1.0.0"

__all__ = ["__version__", "convert", "convert_file"]
