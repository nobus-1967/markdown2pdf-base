# markdown2pdf-base

Convert Markdown to PDF using [markdown2html5-base](https://github.com/nobus-1967/markdown2html5-base), pure `XeLaTeX`, no `pandoc`.

Version **1.0.0**; requires `markdown2html5-base` >= 1.1.0 (output targets `markdown2html5-base.DOCUMENT_CSS` print CSS3).

## Requirements

- `Python` >=3.10.
- `XeLaTeX` (`TeX Live`; `xelatex` command): `fontspec`, `xeCJK`, `ruby`, `framed`, `fvextra`, `mdframed`, `tcolorbox`, `titlesec`, `longtable`, `xltabular`, `colortbl`, `array`, `ragged2e`, `soul`, `soulpos`, `fancyhdr`, `lastpage`, `geometry`, `hyperref`, `graphicx`, `adjustbox`, `xcolor`, `parskip`, `newunicodechar`.
- `markdown2html5-base >= 1.1.0`.
- `Noto Fonts` (CJK `Noto Serif CJK JP / SC / TC / HK / KR`, `Noto Sans Mono CJK JP / SC / TC / HK / KR`) and `Symbola`.

## CLI Usage

```bash
markdown2pdf-base input.md -o output.pdf
markdown2pdf-base input.md                       # input.pdf
markdown2pdf-base input.md -o output.pdf --page landscape
markdown2pdf-base input.md -o output.pdf --page portrait
markdown2pdf-base input.md -o output.pdf --lang ja
markdown2pdf-base input.md -o output.pdf \
  --main-font "Noto Serif" --head-font "Noto Sans" \
  --mono-font "Noto Sans Mono" --symbol-font "Symbola" \
  --cjk-font "Noto Serif CJK JP" \
  --cjk-ja-font "Noto Serif CJK JP" --cjk-cn-font "Noto Serif CJK SC" \
  --cjk-tw-font "Noto Serif CJK TC" --cjk-hk-font "Noto Serif CJK HK" \
  --cjk-kr-font "Noto Serif CJK KR"
cat input.md | markdown2pdf-base > output.pdf
markdown2pdf-base -v
markdown2pdf-base --version
```

### Options

| Option            | Description                          | Default             |
| ---               | ---                                  | ---                 |
| `input`           | Input Markdown; stdin if omitted     | stdin               |
| `-o`, `--output`  | Output PDF; `<input>.pdf`, or stdout | derived / stdout    |
| `-v`, `--version` | Version                              | `1.0.0`             |
| `--lang`          | BCP 47 language                      | front matter / `en` |
| `--page`          | `portrait`, `landscape`              | `portrait`          |
| `--main-font`     | Main text                            | `Noto Serif`        |
| `--head-font`     | Heading font                         | `Noto Sans`         |
| `--cjk-font`      | CJK override for `lang`              | by `lang`           |
| `--cjk-ja-font`   | Japanese                             | `Noto Serif CJK JP` |
| `--cjk-cn-font`   | Simplified Chinese                   | `Noto Serif CJK SC` |
| `--cjk-tw-font`   | Traditional Chinese (Taiwan)         | `Noto Serif CJK TC` |
| `--cjk-hk-font`   | Hong Kong                            | `Noto Serif CJK HK` |
| `--cjk-kr-font`   | Korean                               | `Noto Serif CJK KR` |
| `--mono-font`     | Monospace + code + `\printlinkurl`   | `Noto Sans Mono`    |
| `--symbol-font`   | Symbol/emoji/checkbox                | `Symbola`           |

Per-language `--cjk-*-font` options can be used simultaneously.

## Python API

```python
from markdown2pdf_base import __version__, convert, convert_file

convert_file("input.md", "output.pdf")
data = convert("# Hello", None) or b""          # PDF bytes
convert("# Hello", "output.pdf")                # write PDF
data = convert("# こんにちは", None, lang="ja") or b""
data = convert("# x", None, page_layout="landscape") or b""
data = convert("# x", None, main_font="Noto Serif", head_font="Noto Sans") or b""
data = convert("# x", None, mono_font="Noto Sans Mono", symbol_font="Symbola") or b""
data = convert("# x", None, cjk_font="Noto Serif CJK JP") or b""
data = convert("# x", None, cjk_fonts={"ja": "Noto Serif CJK JP", "kr": "Noto Serif CJK KR"}) or b""
data = convert("# x", None, source_dir=".") or b""   # relative images
```

```python
convert(markdown_text, output_path=None, *, source_dir=None, lang=None,
        main_font=None, head_font=None, cjk_font=None, cjk_fonts=None,
        mono_font=None, symbol_font=None, page_layout="portrait") -> bytes | None
convert_file(input_path, output_path=None, *, lang=None, main_font=None,
             head_font=None, cjk_font=None, cjk_fonts=None, mono_font=None,
             symbol_font=None, page_layout="portrait") -> bytes | None
```

`page_layout="portrait"` / `"landscape"`; `cjk_fonts` keys `ja`, `cn`, `tw`, `hk`, `kr`. `PAGE_MARGIN_MM="25.4mm"` retained for compatibility.

## Features

- **Headings:** H1–H6 + custom `{#id}` / `id`, `name`, `\label`, `\protect\phantomsection`, `\hyperref`, `h2#toc`, `## … {#toc}`, `h6`. `margin-top=0`; `\RaggedRight`, `\RaggedRightHeading`.
- **Inline:** bold + italic + strikethrough + highlight `\markhl`, `\ul`, `\st`, `\textsubscript`, `\textsuperscript`, `\codehl`, hard breaks, comments + escaping + smart quotes. `my_module_name`. `\mark`, `\markhl`.
- **Code:** fenced + `<pre>`, language `code-lang`, `breaklines`, `Verbatim`, `mdframed`, `tcolorbox`. Black `0.4pt`, `#f5f5f5`, `arc=0`, `left/right=16pt`, `top/bottom=9pt`. `\cjkmja`, `\cjkmcn`, `\cjkmtw`, `\cjkmhk`, `\cjkmkr`.
- **Code-lang:** rounded top + square bottom `arc=3pt`, `sharp corners=south`, `bottomrule=0`, `fit-content`, top-right, `.8em`, `@media print`, `div.code-lang + pre`.
- **Lists:** ordered + unordered + nested + checkbox `\checkboxchecked`, `\checkboxempty`; `dl`, `dt`, `dd`. **item→item in any list = X→X.** No extra inside-list; inside-list paragraphs `\parskip`.
- **Blockquote:** nested `>`, `mdframed`, `#f5f5f5`, **left `0.4pt` matching block-code frame**, inner left/right `15pt`, inner top + bottom `9pt`, `\itshape`, `\RaggedRight`.
- **Tables:** `thead`, `tbody`, `tfoot`, `th`, `td`, `tr`, `align`, `style="text-align..."`, `overflow-wrap`, `word-break`. **Full page width `xltabular{\linewidth}`**, `L/C/R`, `\endhead`, `\endlastfoot`, `\endfirstfoot`, `\hline`, `\rowcolor`, `\rowcolor{black}`, `\rowcolor{shadecolor}`, `\arraystretch`, `\tabcolsep`, `\LTleft`, `\LTright`, `\LTpre`, `\LTpost`. **Table `caption` + `\multicolumn` + `\multirow` are not rendered.**
- **Horizontal rules.** `hr`.
- **Figures + images:** `figure`, `img`, `figcaption`, `alt`, `title`, `![alt](url "Title")`, `<figure>`, `<figcaption>`. In-flow `\includegraphics`, `\noindent`, `\par`. Italic `.9em`, `muted`. No auto `Figure N`. **Image→caption match X→X printed ink**, currently `\vspace{-4pt}`.
  **Original size + `DPI` + `srcsize` + aspect + proportions; no upscaling; scale down only if too wide / too high; if it fits original size.** `max width=\linewidth`, `max height=\dimexpr\textheight-1pt\relax`, `max-width`, `max-height`, `max-width=100%`, `height=auto`, `\linewidth`, `\textheight`, `\paperwidth`, `\paperheight`, `keepaspectratio`. No crop / `\resizebox`. Relative + absolute + spaces + `%20`. Formats + remote/data placeholders according to XeLaTeX. **Real `test_page/mark_editor.png`, `256×256 px`, `srcsize=(256,256)`, `300 DPI`, output `61.44×61.44 pt`, rendered `256×256`.**
- **Links:** `[Text](url)`, `[Text](url "Title")`, `[Text](<url with spaces>)`, `[Text](#anchor)`, `[Text](x.md)`, `[Text](http...)`, `[Text](https...)`, `[Text](mailto...)`, `[Text](url?query#fragment)`. Balanced parens + escaping. `\href`, `\oldhref`, `\hyperref`, `\oldhyperref`, `\nolinkurl`, `\printlinkurl`, `\label`, `\protect\phantomsection`, `\hypersetup`. **Internal + external clickable**; external printed URLs; `@media print`, `a[href^="http"]::after`, `content`, `attr(href)`, `.85em`, `word-break:break-all`, `muted`. Footnote back-references removed.
- **Ruby:** `{日本語|にほんご}`, `{漢字|かんじ}`, `<ruby>`, `<rt>`, `<rp>`, `\ruby`, `\CJKfontspec`. `\renewcommand{\rubysep}{-0.43ex}` reduces reading→kanji printed-ink spacing ~1.5×.
- **CJK + emoji + symbols:** `span[lang]`, block `lang`, `ja`, `ko`, `ko`→`kr`, `zh`, `zh-CN`, `zh-Hans`, `zh-TW`, `zh-Hant`, `zh-MO`, `zh-HK`, `zh-Hant-HK`. `zh`, `zh-CN`, `zh-Hans`→`cn`; `zh-TW`, `zh-Hant`, `zh-MO`→`tw`; `zh-HK`, `zh-Hant-HK`→`hk`. `\setCJKmainfont`, `\newCJKfontfamily`, `\CJKfontspec`, `\setmainfont`, `\setmonofont`, `\newfontfamily`, `\headfont`, `\symbolfont`, `\IfFontExistsTF`, `\cjk*`. `\cjkm*`.
- **Spacing:** `\markdownblockskip=\parskip`. Equal `\mark`, `\vspace`, `\kern`, `\par`, `\addvspace`, `\LT*`, `mdframed`, `tcolorbox`, `\titlespacing`, `\@ssect`, `\item`, `\itemsep`, `\parsep`, `\parskip`, `\topsep`, `\partopsep`, `\baselineskip`, `\RaggedRight`, `\RaggedRightHeading`, `\LTleft`, `\LTright`, `\LTpre`, `\LTpost`. Before + after H1–H6 + lists + block code + `code-lang` + quote + table + figure + HR. **X→X baseline `26.421pt`, printed ink `15.512pt`; `\parskip=6.8pt plus 2pt`, `\baselineskip=19.72pt`, `\parindent=0`.** Verified `X→X`, `X→X→X`, `X→C`, `C→X`, `X→C→X`, `C→C`, `X→H2`, `H2→X`, `X→H2→X`, `H2→H2`, printed + numeric + construct + rendered + printed output. `X→C`, `C→X`, `X→C→X`, printed + numeric + construct + `\mark`, `\vspace`, `\kern`, `\par`, `\addvspace`, `\LT*`, `mdframed`, `tcolorbox`, `\titlespacing`, `\itemsep`, `\parsep`, `\parskip`, `\topsep`, `\partopsep`, `\baselineskip`, `\RaggedRight`, `\RaggedRightHeading`, `\item`, `\LTleft`, `\LTright`, `\LTpre`, `\LTpost`, `\mark`.

## Front matter

```markdown
---
lang: en
title: Test Page
author: nobus-1967
description: A description
keywords: markdown, pdf
published: 2026-11-28
---
# Heading 1
Body text.
```

Recognized `lang`, `title`, `author`, `description`, `keywords`, `published`, `date`; `date` alias `published`. Values used for PDF metadata + `lang` + `published`, **not body**. `lang` selects CJK + `pdflang`.

## Print matching + page

`@page`, `@page landscape`, `@media print`. Print `@page` `size=A4`, `@page` `margin`, `@page landscape` `margin`. **`@bottom-center`; `Page X of Y`, `\pageref{LastPage}`, `\thepage`.** `\pagestyle{fancy}`, `\fancyhdr`, `\fancyhf`, `\fancyhead`, `\fancyfoot`, `\headrulewidth`. **Running `title (author: published)`.** `\hypersetup`, `pdftitle`, `pdfauthor`, `pdfsubject`, `pdfkeywords`, `pdflang`. **Portrait `top=22mm,right=15mm,bottom=20mm,left=25mm`.** **Landscape `top=18mm,right=20mm,bottom=18mm,left=20mm`.** Print `22mm 15mm 20mm 25mm`; landscape `18mm 20mm`. Body `11pt`, `1.45`, `\documentclass[11pt,a4paper]`.

## Development

Built `dist/markdown2pdf_base-1.0.0-py3-none-any.whl`, `dist/markdown2pdf_base-1.0.0.tar.gz`:

```bash
python -m venv venv
. venv/bin/activate
pip install -e '.[test]'
pytest
ruff check .
python -m build
pip check
```

## Test page

Convert test pages from `test_page/` files (`test_page/Test_Page.md`, `test_page/mark_editor.png`):

```bash
markdown2pdf-base test_page/Test_Page.md -o test_page/Test_Page.pdf
markdown2pdf-base test_page/Test_Page.md -o test_page/Test_Page_Landscape.pdf --page landscape
```
