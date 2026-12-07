# markdown2pdf-base

Convert Markdown to PDF using [markdown2html5-base](https://github.com/nobus-1967/markdown2html5-base), pure `XeLaTeX`, no `pandoc` (since version 1.0.0). The generated PDF matches the HTML5 document rendered with `markdown2html5-base`'s built-in styles. See the package [README](./markdown2pdf-base/README.md) for the full documentation.

Version **1.0.0**.

## Features

All `markdown2html5-base` 1.1.0 operations are supported:

- Headings (H1–H6) with custom IDs, including TOC
- Bold, italic, strikethrough, highlight, subscript, superscript, underline
- Inline code and fenced code blocks
- Links and images
- Horizontal rules (`hr`)
- Unordered, ordered, nested, and task lists (checkboxes)
- Blockquotes
- Tables with alignment and footer (`thead` / `tbody` / `tfoot`)
- Definition lists (`dl` / `dt` / `dd`)
- Footnotes with back-references
- Ruby annotations / furigana
- Emoji and typography symbols (like `(c)` and `(tm)`)
- Smart quotes
- Hard line breaks
- Hidden HTML comments
- Backslash escaping
- CJK and symbols fonts
- Portrait or landscape page

Fonts for PDF output can be overridden, including the CJK fonts: see [Font Stacks Documentation](https://github.com/nobus-1967/fonts-stack-cjk/blob/main/Fonts.md) to choose suitable fonts.

## Requirements

- `Python` >=3.10
- `XeLaTeX` (`TeX Live`; `xelatex` command)
- `markdown2html5-base` >= 1.1.0
- `Noto Fonts` (`Noto Serif CJK JP / SC / TC / HK / KR`, `Noto Sans Mono CJK JP / SC / TC / HK / KR`) and `Symbola`

## Use

```bash
markdown2pdf-base input.md -o output.pdf
markdown2pdf-base input.md -o output.pdf --page landscape
markdown2pdf-base input.md -o output.pdf --page portrait
markdown2pdf-base input.md -o output.pdf --lang ja
cat input.md | markdown2pdf-base > output.pdf
markdown2pdf-base -v       # or markdown2pdf-base --version
```

See the [package README](./markdown2pdf-base/README.md) for the full option list.

## How it works

You can compare conversion results: the original [Markdown file](./test_page/Test_Page.md) → the [HTML5 file](./test_page/Test_Page.html) via `markdown2html5-base` → the [PDF file (portrait)](./test_page/Test_Page.pdf) and the [PDF file (landscape)](./test_page/Test_Page_Landscape.pdf) via `markdown2pdf-base`.

```bash
markdown2pdf-base test_page/Test_Page.md -o test_page/Test_Page.pdf
markdown2pdf-base test_page/Test_Page.md -o test_page/Test_Page_Landscape.pdf --page landscape
```
