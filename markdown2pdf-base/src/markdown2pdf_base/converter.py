"""Convert Markdown to PDF via markdown2html5-base and pure XeLaTeX."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from html import unescape
from html.parser import HTMLParser
from string import Template
from typing import Any, Final
from urllib.parse import unquote

from markdown2html5_base import MarkdownToHTML

DEFAULT_MAIN_FONT: Final[str] = "Noto Serif"
DEFAULT_HEAD_FONT: Final[str] = "Noto Sans"
DEFAULT_MONO_FONT: Final[str] = "Noto Sans Mono"
DEFAULT_SYMBOL_FONT: Final[str] = "Symbola"

DEFAULT_CJK_JP_FONT: Final[str] = "Noto Serif CJK JP"
DEFAULT_CJK_ZH_CN_FONT: Final[str] = "Noto Serif CJK SC"
DEFAULT_CJK_ZH_TW_FONT: Final[str] = "Noto Serif CJK TC"
DEFAULT_CJK_ZH_HK_FONT: Final[str] = "Noto Serif CJK HK"
DEFAULT_CJK_KR_FONT: Final[str] = "Noto Serif CJK KR"

DEFAULT_CJK_MONO_JP_FONT: Final[str] = "Noto Sans Mono CJK JP"
DEFAULT_CJK_MONO_ZH_CN_FONT: Final[str] = "Noto Sans Mono CJK SC"
DEFAULT_CJK_MONO_ZH_TW_FONT: Final[str] = "Noto Sans Mono CJK TC"
DEFAULT_CJK_MONO_ZH_HK_FONT: Final[str] = "Noto Sans Mono CJK HK"
DEFAULT_CJK_MONO_KR_FONT: Final[str] = "Noto Sans Mono CJK KR"

CJK_FONT_KEYS: Final[tuple[str, ...]] = ("ja", "cn", "tw", "hk", "kr")


PAGE_LAYOUTS: Final[tuple[str, ...]] = ("portrait", "landscape")

DEFAULT_PAGE_LAYOUT: Final[str] = "portrait"


PAGE_MARGIN_MM: Final[str] = "25.4mm"


PAGE_PAPER_FORMAT: Final[str] = "a4paper"

CJK_DEFAULT_FONTS: Final[Mapping[str, str]] = {
    "ja": DEFAULT_CJK_JP_FONT,
    "cn": DEFAULT_CJK_ZH_CN_FONT,
    "tw": DEFAULT_CJK_ZH_TW_FONT,
    "hk": DEFAULT_CJK_ZH_HK_FONT,
    "kr": DEFAULT_CJK_KR_FONT,
}

CJK_DEFAULT_MONO_FONTS: Final[Mapping[str, str]] = {
    "ja": DEFAULT_CJK_MONO_JP_FONT,
    "cn": DEFAULT_CJK_MONO_ZH_CN_FONT,
    "tw": DEFAULT_CJK_MONO_ZH_TW_FONT,
    "hk": DEFAULT_CJK_MONO_ZH_HK_FONT,
    "kr": DEFAULT_CJK_MONO_KR_FONT,
}


CJK_FONT_MACROS: Final[Mapping[str, str]] = {
    "ja": "cjkja",
    "cn": "cjkcn",
    "tw": "cjktw",
    "hk": "cjkhk",
    "kr": "cjkkr",
}

CJK_MONO_FONT_MACROS: Final[Mapping[str, str]] = {
    "ja": "cjkmja",
    "cn": "cjkmcn",
    "tw": "cjkmtw",
    "hk": "cjkmhk",
    "kr": "cjkmkr",
}


@dataclass(frozen=True)
class FontConfig:
    """Read-only immutable configuration container for matching document fonts."""

    main: str = DEFAULT_MAIN_FONT
    head: str = DEFAULT_HEAD_FONT
    mono: str = DEFAULT_MONO_FONT
    symbol: str = DEFAULT_SYMBOL_FONT
    cjk: Mapping[str, str] = field(default_factory=lambda: dict(CJK_DEFAULT_FONTS))
    cjk_mono: Mapping[str, str] = field(
        default_factory=lambda: dict(CJK_DEFAULT_MONO_FONTS)
    )

    def __post_init__(self) -> None:
        """Reject CJK font keys that are not part of the supported set."""
        for fonts in (self.cjk, self.cjk_mono):
            invalid_keys = set(fonts.keys()) - set(CJK_FONT_KEYS)
            if invalid_keys:
                raise ValueError(
                    f"Invalid CJK font keys: {invalid_keys}. Valid: {CJK_FONT_KEYS}"
                )


@dataclass(frozen=True)
class DocumentMetadata:
    """Type-safe wrapper for parsed document headers and metadata."""

    title: str | None = None
    author: str | None = None
    description: str | None = None
    keywords: str | None = None
    lang: str | None = None
    published: str | None = None

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DocumentMetadata:
        """Safely build metadata configurations from raw source dictionaries."""
        return cls(
            title=data.get("title"),
            author=data.get("author"),
            description=data.get("description"),
            keywords=data.get("keywords"),
            lang=data.get("lang"),
            published=data.get("published"),
        )


_LATEX_PREAMBLE_TEMPLATE: Final[Template] = Template(
    r"""\usepackage[${geometry_options}]{geometry}
\usepackage{graphicx}
\usepackage[export]{adjustbox}
\usepackage{parskip}
\usepackage{fancyhdr}
\usepackage{lastpage}
\usepackage{fontspec}
\usepackage{xcolor}
\usepackage{xeCJK}
\usepackage{newunicodechar}
\usepackage{ruby}
\usepackage{framed}
\usepackage{fvextra}
\usepackage{titlesec}
\usepackage{mdframed}
\usepackage{tcolorbox}
\tcbuselibrary{skins}
\usepackage{colortbl}
\usepackage{longtable}
\setlength{\LTleft}{0pt}
\setlength{\LTright}{\fill}
\setlength{\LTpost}{0pt}
\usepackage{array}
\renewcommand{\arraystretch}{1.5}
\usepackage{xltabular}
\usepackage{ragged2e}
\newcolumntype{L}{>{\RaggedRight\arraybackslash}X}
\newcolumntype{C}{>{\Centering\arraybackslash}X}
\newcolumntype{R}{>{\RaggedLeft\arraybackslash}X}
\definecolor{shadecolor}{RGB}{245,245,245}
\definecolor{codeborder}{RGB}{224,224,224}
\definecolor{muted}{RGB}{82,82,82}
\newcommand{\printlinkurl}[1]{{\footnotesize\ttfamily\color{muted}\nolinkurl{#1}}}
\mdfdefinestyle{codelangbox}{%
  linecolor=black, linewidth=0.6pt,
  frametitlefont=\small\bfseries\ttfamily\color{white},
  frametitlebackgroundcolor=black,
  backgroundcolor=shadecolor,
  innertopmargin=4pt, innerbottommargin=4pt,
  innerleftmargin=6pt, innerrightmargin=6pt,
  skipabove=14pt, skipbelow=0pt,
}
\makeatletter
\newenvironment{ShadedVerbatim}{%
  \VerbatimEnvironment
  \begin{mdframed}[style=codelangbox]\begin{Verbatim}[frame=none, breaklines, breaksymbolleft={}, vspace=0pt]%
}{%
  \end{Verbatim}\end{mdframed}%
}
\let\verbatim\ShadedVerbatim
\let\endverbatim\endShadedVerbatim
\makeatother
\renewenvironment{quote}{%
  \begin{mdframed}[leftline=true, rightline=false, topline=false, bottomline=false,
    linecolor=black, linewidth=0.4pt, backgroundcolor=shadecolor,
    innerleftmargin=15pt, innerrightmargin=15pt,
    innertopmargin=9pt, innerbottommargin=9pt,
    leftmargin=0pt, rightmargin=0pt, skipabove=15.821pt, skipbelow=\markdownblockskip]%
  \RaggedRight\itshape
}{%
  \end{mdframed}%
}

\tolerance=3000
\emergencystretch=1.5em
\hyphenpenalty=10000
\exhyphenpenalty=10000
\RaggedRight
\linespread{1.45}
\newlength{\markdownblockskip}
\setlength{\markdownblockskip}{\parskip}
\setcounter{secnumdepth}{-\maxdimen}
\usepackage[hidelinks]{hyperref}
\usepackage{soul}
\usepackage{soulpos}
\sethlcolor{shadecolor}
\soulregister{\textless}{1}
\soulregister{\textgreater}{1}
\soulregister{\textbackslash}{1}
\soulregister{\textasciitilde}{1}
\soulregister{\textasciicircum}{1}
\soulregister{\slash}{0}
\soulregister{\allowbreak}{0}
\soulregister{\penalty}{1}
\soulregister{\textbf}{1}
\soulregister{\emph}{1}
\soulregister{\textit}{1}
\soulregister{\texttt}{1}
\soulregister{\_}{1}
\soulregister{\%}{1}
\soulregister{\#}{1}
\soulregister{\&}{1}
\soulregister{\$$}{1}
\soulregister{\{}{1}
\soulregister{\}}{1}
\soulregister{\underline}{1}
\newcommand{\markhl}[1]{\sethlcolor{yellow}\hl{#1}\sethlcolor{shadecolor}}
\ulposdef{\codehl}{\mbox{\color{shadecolor}\rule[-.3em]{\ulwidth}{1.2em}}}
\renewcommand{\rubysep}{-0.43ex}
\newunicodechar{^^^^2026}{\ldots}
\newunicodechar{^^^^22ef}{\ldots}

$font_settings
$cjk_font_settings

\newfontfamily{\headfont}{$head_font}
\newcommand{\RaggedRightHeading}{\setlength{\RaggedRightRightskip}{0pt plus 2em}\RaggedRight}
\makeatletter
\def\markdownh6{\@ssect{0pt}{\markdownblockskip}{\markdownblockskip}{\normalfont\fontsize{11}{13}\selectfont\bfseries\itshape\headfont\RaggedRightHeading}}
\makeatother
\titleformat{\section}{\fontsize{20}{25}\selectfont\RaggedRightHeading\bfseries\headfont}{\thesection}{1em}{}
\titleformat{\subsection}{\fontsize{17}{21}\selectfont\RaggedRightHeading\bfseries\headfont}{\thesubsection}{1em}{}
\titleformat{\subsubsection}{\fontsize{14.5}{18}\selectfont\RaggedRightHeading\bfseries\headfont}{\thesubsubsection}{1em}{}
\titleformat{\paragraph}{\fontsize{12.5}{15}\selectfont\RaggedRightHeading\bfseries\headfont}{\theparagraph}{1em}{}
\titleformat{\subparagraph}{\fontsize{11}{13}\selectfont\RaggedRightHeading\bfseries\headfont}{\thesubparagraph}{1em}{}
\titlespacing*{\section}{0pt}{0pt}{\markdownblockskip}
\titlespacing*{\subsection}{0pt}{\markdownblockskip}{\markdownblockskip}
\titlespacing*{\subsubsection}{0pt}{\markdownblockskip}{\markdownblockskip}
\titlespacing*{\paragraph}{0pt}{\markdownblockskip}{\markdownblockskip}
\titlespacing*{\subparagraph}{0pt}{\markdownblockskip}{\markdownblockskip}
\newcommand{\useSymbolFont}[1]{%
  \IfFontExistsTF{#1}{%
    \newfontfamily{\symbolfont}{#1}%
  }{%
    \newfontfamily{\symbolfont}{Symbola}%
  }%
}
\useSymbolFont{$symbol_font}
\makeatletter
\newcommand{\checkboxchecked}{{\symbolfont\fontsize{\dimexpr\f@size pt-2pt\relax}{\f@size}\selectfont\char"2611}}
\newcommand{\checkboxempty}{{\symbolfont\fontsize{\dimexpr\f@size pt-2pt\relax}{\f@size}\selectfont\char"2610}}
\makeatother
\pagestyle{fancy}
\fancyhf{}
\fancyhead[C]{$header_title}
\fancyfoot[C]{Page \thepage\ of \pageref{LastPage}}
\renewcommand{\headrulewidth}{0pt}
\providecommand{\tightlist}{%
  \setlength{\itemsep}{0pt}\setlength{\parskip}{0pt}}%
\AtBeginDocument{%
\ifcsname Shaded\endcsname
  \renewenvironment{Shaded}{\begin{snugshade}}{\end{snugshade}}%
\fi
$document_hooks
\let\oldhref\href
\renewcommand{\href}[2]{\oldhref{#1}{\underline{\textcolor{black}{{#2}}}}}%
\let\oldhyperref\hyperref
\renewcommand{\hyperref}[2][]{\oldhyperref[#1]{\underline{#2}}}%
}
"""
)


def generate_css(config: FontConfig) -> str:
    """Render canonical print CSS3 with configured fonts."""
    raw = MarkdownToHTML.DOCUMENT_CSS
    match = re.search(r"<style>\s*(.*?)</style>", raw, re.DOTALL)
    css = match.group(1) if match else raw
    overrides = (
        ":root {\n"
        f'  --font-serif: "{config.main}", serif;\n'
        f'  --font-sans: "{config.head}", sans-serif;\n'
        f'  --font-mono: "{config.mono}", monospace;\n'
        "}\n"
    )
    return overrides + css


def _geometry_options(page_layout: str | None) -> str:
    """Return the ``geometry`` package options for the requested orientation."""
    layout = (
        (DEFAULT_PAGE_LAYOUT if page_layout is None else page_layout).strip().lower()
    )
    if layout not in PAGE_LAYOUTS:
        raise ValueError(
            f"unknown page layout {page_layout!r}: expected one of "
            + ", ".join(repr(name) for name in PAGE_LAYOUTS)
        )
    if layout == DEFAULT_PAGE_LAYOUT:
        return "top=22mm,right=15mm,bottom=20mm,left=25mm"
    return "top=18mm,right=20mm,bottom=18mm,left=20mm,landscape"


def generate_latex_preamble(
    config: FontConfig,
    header_title: str = "",
    font_settings: str = "",
    cjk_font_settings: str = "",
    document_hooks: str = "",
    page_layout: str | None = DEFAULT_PAGE_LAYOUT,
) -> str:
    """Substitute fonts, page layout and document fragments into the LaTeX preamble."""
    return _LATEX_PREAMBLE_TEMPLATE.substitute(
        head_font=config.head,
        symbol_font=config.symbol,
        header_title=header_title,
        font_settings=font_settings,
        cjk_font_settings=cjk_font_settings,
        document_hooks=document_hooks,
        geometry_options=_geometry_options(page_layout),
    )


_LATEX_REPLACEMENTS: Final[Mapping[str, str]] = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "%": r"\%",
    "#": r"\#",
    "$": r"\$",
    "&": r"\&",
    "_": r"\_",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def _latex_escape_chars(s: str) -> str:
    """Escape LaTeX-special characters in plain text."""
    return "".join(_LATEX_REPLACEMENTS.get(ch, ch) for ch in s)


_latex_escape_text = _latex_escape_chars


def _latex_escape(value: str) -> str:
    """Escape LaTeX-special characters so ``value`` is safe in LaTeX/PDF metadata."""
    if not value:
        return ""
    return _latex_escape_chars(value)


_CODE_ESCAPES: Final[Mapping[str, str]] = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "_": r"\_",
    "%": r"\%",
    "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}",
    "<": "<",
    ">": ">",
}


def _latex_escape_code(text: str) -> str:
    """Escape LaTeX-special characters inside a monospace span (not breakable)."""
    return "".join(_CODE_ESCAPES.get(ch, ch) or ch for ch in text)


_SE_ANY: Final[str] = r"\penalty1000{}"
_SE_PUNCT: Final[str] = r"\penalty500{}"
_ALLOWBREAK: Final[str] = r"\allowbreak{}"

_SEPS: Final[Mapping[str, bool]] = {
    "-": True,
    "/": True,
    "=": True,
    r"\_": True,
    "(": True,
    "[": True,
    r"\{": True,
    r"\textbackslash{}": True,
    ",": True,
    ":": True,
    ";": True,
    ".": True,
    "!": True,
    "?": True,
}


def _tokenize(escaped: str) -> list[str]:
    """Split an escaped LaTeX string into individual tokens / commands."""
    tokens: list[str] = []
    i = 0
    length = len(escaped)
    while i < length:
        tok = ""
        c = escaped[i]
        if c == "\\":
            j = i + 1
            if j < length and escaped[j].isalpha():
                k = j
                while k < length and escaped[k].isalpha():
                    k += 1
                tok = escaped[i:k]
                rest = escaped[k:]
                if rest.startswith("{"):
                    close = rest.find("}", 1)
                    if close != -1:
                        tok += rest[: close + 1]
            else:
                tok = escaped[i : i + 2]
        else:
            tok = c
        tokens.append(tok)
        i += len(tok) if tok else 1
    return tokens


def _is_wide_char(tok: str) -> bool:
    """Return ``True`` when a token starts with a non-ASCII (wide/CJK) character."""
    return bool(tok) and ord(tok[0]) >= 224


def _breakable_text(escaped: str) -> str:
    """Insert break opportunities into escaped plain text."""
    out: list[str] = []
    for tok in _tokenize(escaped):
        if tok == " " or _is_wide_char(tok):
            out.append(tok)
            out.append(_ALLOWBREAK)
        elif tok in _SEPS:
            out.append(tok)
            out.append(_SE_PUNCT)
        else:
            out.append(tok)
    return "".join(out)


def _breakable_heading(escaped: str) -> str:
    """Heading serialization: break at spaces (and wide chars), nowhere else."""
    out: list[str] = []
    for tok in _tokenize(escaped):
        out.append(tok)
        if tok == " " or _is_wide_char(tok):
            out.append(_ALLOWBREAK)
    return "".join(out)


_HEADING_CODE_BREAKS: Final[Mapping[str, bool]] = {
    "-": True,
    "/": True,
    "=": True,
    r"\_": True,
    r"\textbackslash{}": True,
}


def _breaks_at_spaces_only(latex: str) -> str:
    """Remove punctuation/any break penalties, leaving space breaks (H6 titles)."""
    return latex.replace(_SE_PUNCT, "").replace(_SE_ANY, "")


_SYMBOL_BLOCKS: Final[tuple[tuple[int, int], ...]] = (
    (0x2190, 0x21FF),
    (0x2200, 0x22FF),
    (0x2300, 0x23FF),
    (0x25A0, 0x25FF),
    (0x2600, 0x26FF),
    (0x2700, 0x27BF),
    (0x2B00, 0x2BFF),
    (0x1F300, 0x1F5FF),
    (0x1F600, 0x1F64F),
    (0x1F680, 0x1F6FF),
    (0x1F700, 0x1F77F),
    (0x1F900, 0x1F9FF),
)


def _is_symbol(ch: str) -> bool:
    """Return whether character is a symbol."""
    n = ord(ch)
    return any(start <= n <= end for start, end in _SYMBOL_BLOCKS)


def _char_class(ch: str) -> str:
    """Classify ``ch`` as ``latin``, ``symbol``, ``ja`` or ``kr``."""
    n = ord(ch)
    if n < 0x80:
        return "latin"
    if _is_symbol(ch):
        return "symbol"
    if 0x3040 <= n <= 0x30FF or 0x31F0 <= n <= 0x31FF or 0xFF66 <= n <= 0xFF9F:
        return "ja"
    if 0x1100 <= n <= 0x11FF or 0x3130 <= n <= 0x318F or 0xAC00 <= n <= 0xD7A3:
        return "kr"
    return "latin"


def _wrap_scripts(text: str, mode: str = "body") -> str:
    """Escape ``text`` and wrap CJK / symbol runs in their font commands."""
    out: list[str] = []
    buf = ""
    cls = "latin"

    def flush() -> None:
        """Flush buffered content."""
        nonlocal buf
        if not buf:
            return
        if cls == "latin":
            escaped = _latex_escape_chars(buf)
            if mode == "heading":
                piece = _breakable_heading(escaped)
            elif mode == "nobreak":
                piece = escaped
            else:
                piece = _breakable_text(escaped)
            out.append(piece)
        elif cls == "symbol":
            out.append(r"{\symbolfont{" + buf + "}}")
        elif cls == "ja":
            out.append(r"{\cjkja{" + buf + "}}")
        elif cls == "kr":
            out.append(r"{\cjkkr{" + buf + "}}")
        buf = ""

    for ch in text:
        c = _char_class(ch)
        if c != cls:
            flush()
            cls = c
        buf += ch
    flush()
    return "".join(out)


_WS_RE: Final[re.Pattern[str]] = re.compile(r"\s+")


def _render_text_run(text: str, mode: str = "body") -> str:
    """Render one plain-text run according to ``mode``."""
    if not text:
        return ""
    if "\xa0" in text:
        pieces = [_render_text_run(piece, mode) for piece in text.split("\xa0")]
        return r"\nobreakspace{}".join(pieces)
    text = _WS_RE.sub(" ", text)
    if not text:
        return ""
    if text == " ":
        return " "
    return _wrap_scripts(text, mode)


def _soul_escape_code(text: str) -> str:
    """Escape code and protect scanner-fragile commands."""
    escaped = _latex_escape_code(text)
    for command in (r"\_", r"\%", r"\#", r"\&", r"\$", r"\{", r"\}", r"\{}"):
        if command == r"\{}":
            continue
        escaped = escaped.replace(command, command + "{}")
    return escaped


def _render_code_span(text: str, mode: str = "body") -> str:
    """Render inline code with solid gray background and CSS breaks."""
    if mode == "nobreak":
        return r"\texttt{" + _latex_escape_code(text) + "}"
    rendered = r"\codehl{\texttt{" + _soul_escape_code(text) + "}}"
    if mode == "heading":
        return r"\texorpdfstring{" + rendered + "}{" + _latex_escape_chars(text) + "}"
    return rendered


def escape_url(url: str) -> str:
    r"""Escape characters that are special inside a LaTeX ``\href`` target."""
    return url.replace("%", r"\%").replace("#", r"\#")


def _percent_decode(s: str) -> str:
    """Decode ``%20``-style percent escapes in an image source."""
    return unquote(s)


def _image_path(src: str) -> str:
    """Return a LaTeX-safe include path for local image ``src``."""
    decoded = _percent_decode(src)
    return decoded.replace("%", r"\%")


def _render_image(node: _Element) -> str:
    r"""Render one ``<img>`` as an in-flow scaled ``\includegraphics``."""
    src = node.attrs.get("src", "") or ""
    alt = _latex_escape_chars(node.attrs.get("alt", "") or "")
    if not src:
        return ""
    if src.startswith("data:"):
        return r"{\itshape [" + (alt or "image") + "]}"
    if src.startswith(("http://", "https://")):
        return r"{\itshape [" + (alt or "image") + "]}"
    safe_src = _image_path(src)
    return (
        r"\includegraphics[max width=\linewidth,max height=\dimexpr\textheight-1pt\relax,keepaspectratio,alt={"
        + alt
        + "}]{"
        + safe_src
        + "}"
    )


def lang_to_cjk_key(lang: str | None) -> str:
    """Map a BCP 47 language tag to one of the CJK font keys."""
    if not lang:
        return "ja"
    lang = lang.lower()
    if lang.startswith("zh"):
        if lang in ("zh-hk", "zh-hant-hk") or lang.startswith(
            ("zh-hant", "zh-tw", "zh-mo")
        ):
            return "hk" if "hk" in lang else "tw"
        return "cn"
    if lang.startswith("ko"):
        return "kr"
    return "ja"


def _cjk_key_for_lang(lang: str | None) -> str:
    """Map a language code to ``ja``/``cn``/``tw``/``hk``/``kr`` (pandoc-compatible)."""
    return lang_to_cjk_key(lang)


def strict_cjk_key(lang: str | None) -> str | None:
    """Return a CJK mono key only when ``lang`` denotes a supported CJK script."""
    if not lang:
        return None
    lang = lang.lower()
    if lang.startswith("ja"):
        return "ja"
    if lang.startswith("ko"):
        return "kr"
    if lang.startswith("zh"):
        if "hk" in lang:
            return "hk"
        if lang.startswith("zh-hant") or "tw" in lang or "mo" in lang:
            return "tw"
        return "cn"
    return None


def _cjk_mono_wrap(body: str, key: str | None) -> str:
    """Wrap ``body`` in the matching CJK mono font command, if any."""
    if not key:
        return body
    macro = CJK_MONO_FONT_MACROS.get(key, "cjkmja")
    return "{" + "\\" + macro + "{" + body + "}}"


def _cjk_wrap(body: str, key: str | None) -> str:
    """Wrap ``body`` in the matching CJK proportional font command, if any."""
    if not key:
        return body
    macro = CJK_FONT_MACROS.get(key, "cjkja")
    return "{" + "\\" + macro + "{" + body + "}}"


def _make_hypersetup(metadata: DocumentMetadata) -> str:
    r"""Build a ``\hypersetup`` hook from the document's PDF metadata fields."""
    mapping = {
        "title": "pdftitle",
        "author": "pdfauthor",
        "description": "pdfsubject",
        "keywords": "pdfkeywords",
        "lang": "pdflang",
    }
    fields = []
    for attr, option in mapping.items():
        value = getattr(metadata, attr, None)
        if value:
            fields.append(f"{option}={{{_latex_escape(value)}}}")
    return f"\\hypersetup{{{', '.join(fields)}}}" if fields else ""


def _make_running_header(metadata: DocumentMetadata) -> str:
    """Format the title, author and published date into a running-header line."""
    if not (metadata.title or metadata.author or metadata.published):
        return ""
    parts = []
    if metadata.title:
        parts.append(f"\\textbf{{{_latex_escape(metadata.title)}}}")
    suffix = []
    if metadata.author:
        suffix.append(f"\\textit{{{_latex_escape(metadata.author)}}}")
    if metadata.published:
        suffix.append(_latex_escape(metadata.published))
    if suffix:
        parts.append(f"({': '.join(suffix)})")
    return " ".join(parts)


def _build_fallback_chain(
    chain: Sequence[str], cmd_factory: Callable[[str], str]
) -> str:
    r"""Build a nested ``\IfFontExistsTF`` fallback chain over the font names."""
    unique_chain = list(dict.fromkeys(name for name in chain if name))
    if not unique_chain:
        return ""
    if len(unique_chain) == 1:
        return cmd_factory(unique_chain[0])
    parts = [
        f"\\IfFontExistsTF{{{name}}}{{{cmd_factory(name)}}}{{"
        for name in unique_chain[:-1]
    ]
    parts.append(cmd_factory(unique_chain[-1]))
    parts.append("}" * (len(unique_chain) - 1))
    return "".join(parts)


def _guard_font_set(set_command: str, chain: list[str]) -> str:
    r"""Emit a font-setting command guarded by an ``\IfFontExistsTF`` fallback chain."""
    return _build_fallback_chain(chain, lambda name: f"\\{set_command}{{{name}}}")


def _guard_new_cjk_family(family: str, chain: list[str]) -> str:
    r"""Emit a ``\newCJKfontfamily`` declaration guarded by a fallback chain."""
    return _build_fallback_chain(
        chain, lambda name: f"\\newCJKfontfamily{{\\{family}}}{{{name}}}"
    )


def _cjk_family_name(key: str) -> str:
    """Return the LaTeX/HTML family macro name for a CJK key."""
    return f"cjk{key}"


def _cjk_mono_family_name(key: str) -> str:
    """Return the LaTeX family macro name for a CJK mono (code) key."""
    return f"cjkm{key}"


def _make_latex_header(
    config: FontConfig,
    cjk_fonts: Mapping[str, str],
    main_cjk_key: str,
    pdf_metadata: DocumentMetadata | None = None,
    page_layout: str | None = DEFAULT_PAGE_LAYOUT,
) -> str:
    """Assemble the full LaTeX header for XeLaTeX."""
    metadata = pdf_metadata or DocumentMetadata()
    font_settings = (
        f"{_guard_font_set('setmainfont', [config.main])}\n"
        f"{_guard_font_set('setmonofont', [config.mono])}"
    )

    cjk_families = "\n".join(
        _guard_new_cjk_family(
            _cjk_family_name(k), [cjk_fonts[k], config.cjk.get(k, "")]
        )
        for k in CJK_FONT_KEYS
    )
    cjk_mono_families = "\n".join(
        _guard_new_cjk_family(
            _cjk_mono_family_name(k),
            [config.cjk_mono.get(k, cjk_fonts[k]), config.cjk.get(k, "")],
        )
        for k in CJK_FONT_KEYS
    )
    cjk_font_settings = (
        f"{_guard_font_set('setCJKmainfont', [cjk_fonts[main_cjk_key]])}\n"
        f"{cjk_families}\n{cjk_mono_families}"
    )

    return generate_latex_preamble(
        config=config,
        header_title=_make_running_header(metadata),
        font_settings=font_settings,
        cjk_font_settings=cjk_font_settings,
        document_hooks=_make_hypersetup(metadata),
        page_layout=page_layout,
    )


def _make_latex_document(body: str, header: str, page_layout: str | None = None) -> str:
    """Assemble a complete standalone XeLaTeX document."""
    return (
        f"\\documentclass[11pt,{PAGE_PAPER_FORMAT}]{{article}}\n"
        + header
        + "\n\\begin{document}\n"
        + body
        + "\n\\end{document}\n"
    )


_FULL_DOC_RE: Final[re.Pattern[str]] = re.compile(
    r"^\s*<(?:!doctype html|html(?:\s|>))", re.IGNORECASE
)
_HTML_LANG_RE: Final[re.Pattern[str]] = re.compile(
    r'<html[^>]*\blang="([^"]*)"', re.IGNORECASE
)
_TITLE_RE: Final[re.Pattern[str]] = re.compile(
    r"<title>(.*?)</title>", re.DOTALL | re.IGNORECASE
)

_META_RE: Final[Mapping[str, re.Pattern[str]]] = {
    "author": re.compile(
        r'<meta\s+[^>]*name="author"[^>]*content="([^"]*)"[^>]*>', re.IGNORECASE
    ),
    "description": re.compile(
        r'<meta\s+[^>]*name="description"[^>]*content="([^"]*)"[^>]*>', re.IGNORECASE
    ),
    "keywords": re.compile(
        r'<meta\s+[^>]*name="keywords"[^>]*content="([^"]*)"[^>]*>', re.IGNORECASE
    ),
    "published": re.compile(
        r'<meta\s+[^>]*name="published"[^>]*content="([^"]*)"[^>]*>', re.IGNORECASE
    ),
}

_QUOTES_TRANSLATION: Final[Mapping[int, str | None]] = str.maketrans(
    {0x201C: '"', 0x201D: '"', 0x2018: "'", 0x2019: "'", 0xFE0F: None}
)
_VARIATION_SELECTOR_RE: Final[re.Pattern[str]] = re.compile(r"️|&#x[fF][eE]0[fF];")
_RUBY_RE: Final[re.Pattern[str]] = re.compile(
    r"<ruby\b[^>]*>(.*?)</ruby>", re.DOTALL | re.IGNORECASE
)
_RUBY_INNER_RE: Final[re.Pattern[str]] = re.compile(
    r"([^<]+)<rp>\(</rp><rt>([^<]+)</rt><rp>\)</rp>", re.DOTALL | re.IGNORECASE
)


def _resolve_image_src(html: str, source_dir: str) -> str:
    """Resolve relative image ``src`` paths against ``source_dir``, keeping absolute URLs."""

    def _abs(m: re.Match[str]) -> str:
        """Resolve image source path."""
        src = m.group(1)
        if src.startswith(("http://", "https://", "data:", "/")):
            return m.group(0)
        return m.group(0).replace(
            f'src="{src}"', f'src="{os.path.normpath(os.path.join(source_dir, src))}"'
        )

    return re.sub(r'<img\b[^>]*?\bsrc="([^"]+)"', _abs, html)


def _strip_footnote_backref(html: str) -> str:
    """Remove footnote back-reference links from the generated HTML."""
    return re.sub(
        r'\s*<a\b[^>]*class="footnote-backref"[^>]*>.*?</a>', "", html, flags=re.DOTALL
    )


def _strip_image_titles(html: str) -> str:
    """Remove ``title`` attributes from image tags."""
    return re.sub(
        r"(<img\b[^>]*?)\s+title=\"[^\"]*\"([^>]*>)", r"\1\2", html, flags=re.IGNORECASE
    )


def _normalize_quotes(html: str) -> str:
    """Replace fancy typographic quotes with straight ASCII equivalents."""
    parts = re.split(r"(<[^>]+>)", html)
    out: list[str] = []
    for part in parts:
        if part.startswith("<") and part.endswith(">"):
            out.append(part)
            continue
        part = part.replace("&ldquo;", '"').replace("&rdquo;", '"')
        part = part.replace("&lsquo;", "'").replace("&rsquo;", "'")
        out.append(part.translate(_QUOTES_TRANSLATION))
    return "".join(out)


def _strip_variation_selectors(html: str) -> str:
    """Remove Unicode variation selectors (e.g. emoji presentation chars)."""
    return _VARIATION_SELECTOR_RE.sub("", html.translate(_QUOTES_TRANSLATION))


def _ruby_to_span(html: str) -> str:
    """Rewrite ``<ruby>`` ruby markup into a ``<span class="ruby" rt="...">`` form."""

    def _convert_ruby(m: re.Match[str]) -> str:
        """Convert ruby match."""
        match = _RUBY_INNER_RE.match(m.group(1).strip())
        return (
            f'<span class="ruby" rt="{match.group(2)}">{match.group(1)}</span>'
            if match
            else m.group(0)
        )

    return _RUBY_RE.sub(_convert_ruby, html)


_CHECKBOX_INPUT_RE: Final[re.Pattern[str]] = re.compile(
    r"<input\b[^>]*type=\"checkbox\"[^>]*>", re.IGNORECASE
)


def _checkbox_to_span(html: str) -> str:
    """Rewrite task-list ``<input type="checkbox">`` into a lang-safe ``span``."""

    def _convert(m: re.Match[str]) -> str:
        """Convert checkbox match."""
        state = "1" if re.search(r"\bchecked\b", m.group(0), re.IGNORECASE) else "0"
        return f'<span class="task-check" data-checked="{state}">&#xa0;</span>'

    return _CHECKBOX_INPUT_RE.sub(_convert, html)


def _h6_to_bold_italic_para(html: str) -> str:
    """Turn ``<h6>`` headings into a sans bold-italic paragraph via ``class="h6"``."""
    pattern = r"<h6\b([^>]*)>(.*?)</h6>"
    id_pattern = re.compile(r'\bid="([^"]*)"')

    def _convert(m: re.Match[str]) -> str:
        """Convert H6 match."""
        idm = id_pattern.search(m.group(1))
        anchor = f'<a id="{idm.group(1)}"></a>' if idm else ""
        return f'{anchor}<p class="h6">{m.group(2)}</p>'

    return re.sub(pattern, _convert, html, flags=re.DOTALL | re.IGNORECASE)


def _is_html(text: str) -> bool:
    """Return ``True`` if the input looks like raw HTML (starts with ``<``)."""
    return text.strip().startswith("<")


def _is_full_document(html: str) -> bool:
    """Return ``True`` if the input is a complete HTML document."""
    return bool(_FULL_DOC_RE.match(html))


def _strip_metadata_tags(html: str) -> str:
    """Remove ``<title>`` and ``<meta>`` tags from the HTML."""
    html = re.sub(r"<title[^>]*>.*?</title>", "", html, flags=re.DOTALL | re.IGNORECASE)
    return re.sub(r"<meta[^>]*>", "", html, flags=re.IGNORECASE)


def _extract_metadata(html: str) -> DocumentMetadata:
    """Parse the document title and meta fields into a :class:`DocumentMetadata`."""
    raw_metadata: dict[str, str] = {}
    title_match = _TITLE_RE.search(html)
    if title_match:
        raw_metadata["title"] = unescape(title_match.group(1).strip())
    for key, pattern in _META_RE.items():
        match = pattern.search(html)
        if match:
            raw_metadata[key] = unescape(match.group(1).strip())
    return DocumentMetadata.from_dict(raw_metadata)


def _extract_lang(html: str) -> str | None:
    """Read the ``lang`` attribute from the document's ``<html>`` tag, if present."""
    match = _HTML_LANG_RE.search(html)
    return match.group(1).strip() if match else None


def _wrap_html(body: str, lang: str, config: FontConfig) -> str:
    """Wrap a fragment in a minimal HTML document shell."""
    return (
        '<!DOCTYPE html>\n<html lang="'
        + lang
        + '">\n<head>\n<meta charset="utf-8">\n</head>\n<body>\n'
        + body
        + "\n</body>\n</html>"
    )


_BLOCK_LANG_TAGS: Final[set[str]] = {
    "p",
    "li",
    "dt",
    "dd",
    "td",
    "th",
    "figcaption",
    "blockquote",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "div",
    "figure",
}


def _wrap_block_lang(html: str) -> str:
    """Wrap CJK block contents in a ``<span lang>`` so per-block langs survive."""

    class _LangRewriter(HTMLParser):
        """Rewrite per-language blocks."""

        def __init__(self) -> None:
            """Initialize instance."""
            super().__init__(convert_charrefs=False)
            self.out: list[str] = []
            self._stack: list[tuple[str, str | None]] = []
            self._wraps: list[bool] = []

        def handle_starttag(
            self, tag: str, attrs: list[tuple[str, str | None]]
        ) -> None:
            """Handle starttag."""
            self._emit_raw("<", tag, self._attrs_string(attrs), ">")
            if not self._is_void(tag):
                lang = self._attr(attrs)
                if tag.lower() in _BLOCK_LANG_TAGS and _is_cjk(lang):
                    self.out.append(f'<span lang="{lang}">')
                    self._wraps.append(True)
                else:
                    self._wraps.append(False)
                self._stack.append((tag, lang))

        def handle_startendtag(
            self, tag: str, attrs: list[tuple[str, str | None]]
        ) -> None:
            """Handle startendtag."""
            self._emit_raw("<", tag, self._attrs_string(attrs), "/>")

        def handle_endtag(self, tag: str) -> None:
            """Handle endtag."""
            if self._stack:
                pop_tag, _ = self._stack.pop()
                wrapped = self._wraps.pop() if self._wraps else False
                while pop_tag != tag and self._stack:
                    pop_tag, _ = self._stack.pop()
                    was_wrapped = self._wraps.pop() if self._wraps else False
                    if was_wrapped:
                        self.out.append("</span>")
                    if pop_tag == tag:
                        break
                if wrapped:
                    self.out.append("</span>")
            self.out.append(f"</{tag}>")

        def handle_data(self, data: str) -> None:
            """Handle data."""
            self.out.append(data)

        def handle_entityref(self, name: str) -> None:
            """Handle entityref."""
            self.out.append(f"&{name};")

        def handle_charref(self, name: str) -> None:
            """Handle charref."""
            self.out.append(f"&#{name};")

        def handle_comment(self, data: str) -> None:
            """Handle comment."""
            self.out.append(f"<!--{data}-->")

        def handle_decl(self, decl: str) -> None:
            """Handle decl."""
            self.out.append(f"<!{decl}>")

        @staticmethod
        def _attr(attrs: list[tuple[str, str | None]]) -> str | None:
            """Return attr."""
            for k, v in attrs:
                if k == "lang":
                    return v
            return None

        @staticmethod
        def _is_void(tag: str) -> bool:
            """Return whether void."""
            return tag in _VOID_TAGS

        @staticmethod
        def _attrs_string(attrs: list[tuple[str, str | None]]) -> str:
            """Return attrs string."""
            parts = []
            for k, v in attrs:
                if v is None:
                    parts.append(k)
                else:
                    parts.append(f'{k}="{v}"')
            return (" " + " ".join(parts)) if parts else ""

        def _emit_raw(self, *parts: str) -> None:
            """Return emit raw."""
            self.out.append("".join(parts))

    rewriter = _LangRewriter()
    rewriter.feed(html)
    rewriter.close()
    return "".join(rewriter.out)


def _is_cjk(lang: str | None) -> bool:
    """Return ``True`` if the language code selects a CJK script."""
    if not lang:
        return False
    lowered = lang.lower()
    if lowered.startswith(("ja", "ko")):
        return True
    return lowered.startswith("zh")


_HTML_TRANSFORMS: Final[tuple[Callable[[str], str], ...]] = (
    _normalize_quotes,
    _strip_footnote_backref,
    _strip_image_titles,
    _strip_variation_selectors,
    _ruby_to_span,
    _wrap_block_lang,
    _checkbox_to_span,
    _h6_to_bold_italic_para,
)


def _process_html(
    html_body: str, source_dir: str | None, lang: str, config: FontConfig
) -> tuple[str, DocumentMetadata]:
    """Run the HTML post-processing pipeline and return document + metadata."""
    if _is_full_document(html_body):
        metadata = _extract_metadata(html_body)
        full = _strip_metadata_tags(html_body)
    else:
        metadata = DocumentMetadata()
        full = _wrap_html(html_body, lang, config)

    if source_dir:
        full = _resolve_image_src(full, source_dir)
    for transform in _HTML_TRANSFORMS:
        full = transform(full)
    return full, metadata


_VOID_TAGS: Final[set[str]] = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}

_IGNORED_TAGS: Final[set[str]] = {
    "head",
    "style",
    "script",
    "title",
    "meta",
    "link",
    "template",
}


@dataclass
class _Element:
    """A lightweight HTML element node."""

    tag: str
    attrs: dict[str, str]
    children: list[_Element | str]


class _TreeBuilder(HTMLParser):
    """Build a lightweight DOM tree from an HTML fragment/document."""

    def __init__(self) -> None:
        """Initialize instance."""
        super().__init__(convert_charrefs=True)
        self.root = _Element("", {}, [])
        self._stack: list[_Element] = [self.root]

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Handle starttag."""
        attrs_dict = {k: (v if v is not None else "") for k, v in attrs}
        node = _Element(tag.lower(), attrs_dict, [])
        self._stack[-1].children.append(node)
        if tag.lower() not in _VOID_TAGS:
            self._stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Handle startendtag."""
        attrs_dict = {k: (v if v is not None else "") for k, v in attrs}
        self._stack[-1].children.append(_Element(tag.lower(), attrs_dict, []))

    def handle_endtag(self, tag: str) -> None:
        """Handle endtag."""
        tag = tag.lower()
        for idx in range(len(self._stack) - 1, 0, -1):
            if self._stack[idx].tag == tag:
                del self._stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        """Handle data."""
        if data:
            self._stack[-1].children.append(data)

    def handle_comment(self, data: str) -> None:
        """Handle comment."""

    def handle_entityref(self, name: str) -> None:
        """Handle entityref."""
        self._stack[-1].children.append(unescape(f"&{name};"))

    def handle_charref(self, name: str) -> None:
        """Handle charref."""
        self._stack[-1].children.append(unescape(f"&#{name};"))


def _find_first(node: _Element, tag: str) -> _Element | None:
    """Find first matching element."""
    if node.tag == tag:
        return node
    for child in node.children:
        if isinstance(child, _Element):
            found = _find_first(child, tag)
            if found is not None:
                return found
    return None


def _child_elements(
    children: list[_Element | str], tag: str | None = None
) -> list[_Element]:
    """Return matching child elements."""
    out = [c for c in children if isinstance(c, _Element)]
    if tag is not None:
        out = [c for c in out if c.tag == tag]
    return out


def _plain_text(node: _Element | str) -> str:
    """Return plain text."""
    if isinstance(node, str):
        return node
    if node.tag in _IGNORED_TAGS:
        return ""
    return "".join(_plain_text(c) for c in node.children)


def _trim_rendered(s: str) -> str:
    """Trim rendered output."""
    return s.strip()


def _render_inlines(children: list[_Element | str], mode: str = "body") -> str:
    """Render inline content. ``mode``: body | heading | h6 | nobreak."""
    out: list[str] = []
    for node in children:
        if isinstance(node, str):
            out.append(_render_text_run(node, mode if mode != "h6" else "heading"))
        else:
            out.append(_render_inline_node(node, mode))
    return "".join(out)


def _render_inline_node(node: _Element, mode: str = "body") -> str:
    """Render one inline node."""
    tag = node.tag
    if tag in _IGNORED_TAGS:
        return ""
    if tag in ("strong", "b"):
        return r"\textbf{" + _render_inlines(node.children, mode) + "}"
    if tag in ("em", "i"):
        return r"\emph{" + _render_inlines(node.children, mode) + "}"
    if tag == "u":
        return r"\ul{" + _render_inlines(node.children, "nobreak") + "}"
    if tag in ("s", "del", "strike"):
        return r"\st{" + _render_inlines(node.children, "nobreak") + "}"
    if tag == "mark":
        return r"\markhl{" + _render_inlines(node.children, "nobreak") + "}"
    if tag == "sup":
        return r"\textsuperscript{" + _render_inlines(node.children, mode) + "}"
    if tag == "sub":
        return r"\textsubscript{" + _render_inlines(node.children, mode) + "}"
    if tag == "code":
        return _render_code_span(_plain_text(node), mode if mode != "h6" else "h6")
    if tag == "br":
        return r"\newline "
    if tag == "img":
        return _render_image(node)
    if tag == "a":
        return _render_link(node, mode)
    if tag == "span":
        return _render_span(node, mode)
    if tag == "ruby":
        return _render_ruby(node, mode)
    if tag == "rt" or tag == "rp":
        return ""
    if tag == "kbd" or tag == "samp" or tag == "var":
        return _render_inlines(node.children, mode)
    if tag == "small":
        return _render_inlines(node.children, mode)
    if tag == "abbr":
        return _render_inlines(node.children, mode)
    if tag == "cite":
        return r"\emph{" + _render_inlines(node.children, mode) + "}"
    if tag == "q":
        return '"' + _render_inlines(node.children, mode) + '"'
    if tag == "figure":
        return _render_figure(node)

    return _render_inlines(node.children, mode)


def _render_ruby(node: _Element, mode: str = "body") -> str:
    """Render ruby."""
    base_parts: list[str] = []
    reading = ""
    for child in node.children:
        if isinstance(child, _Element) and child.tag == "rt":
            reading = _plain_text(child).strip()
        elif isinstance(child, _Element) and child.tag == "rp":
            continue
        else:
            base_parts.append(_plain_text(child))
    base = "".join(base_parts).strip()
    if not reading:
        return _render_inlines(node.children, mode)
    return (
        r"{\CJKfontspec{"
        + _cjk_mono_fonts_ruby()
        + r"}\ruby{"
        + _latex_escape_chars(base)
        + "}{"
        + _latex_escape_chars(reading)
        + "}}"
    )


_RUBY_CJK_FONT: str = DEFAULT_CJK_JP_FONT


def _cjk_mono_fonts_ruby() -> str:
    """Return ruby CJK font."""
    return _RUBY_CJK_FONT


def _set_ruby_cjk_font(name: str) -> None:
    """Set ruby CJK font."""
    global _RUBY_CJK_FONT
    _RUBY_CJK_FONT = name


def _render_span(node: _Element, mode: str = "body") -> str:
    """Render span."""
    classes = (node.attrs.get("class", "") or "").split()
    lang = node.attrs.get("lang")
    rt = node.attrs.get("rt")

    if rt:
        base = _plain_text(node).strip()
        reading = rt
        cjk_font = _cjk_mono_fonts_ruby()
        return (
            r"{\CJKfontspec{"
            + cjk_font
            + r"}\ruby{"
            + _latex_escape_chars(base)
            + "}{"
            + _latex_escape_chars(reading)
            + "}}"
        )

    if "task-check" in classes:
        checked = node.attrs.get("data-checked") == "1"
        return r"\checkboxchecked{}" if checked else r"\checkboxempty{}"

    if "mark" in classes:
        return r"\markhl{" + _render_inlines(node.children, "nobreak") + "}"

    inner = _render_inlines(node.children, mode)
    if lang and _is_cjk(lang):
        key = lang_to_cjk_key(lang)
        macro = CJK_FONT_MACROS.get(key, "cjkja")
        open_token = "{" + "\\" + macro + "{"
        if not inner.startswith(open_token):
            inner = "{" + "\\" + macro + "{" + inner + "}}"

    return inner


def _render_link(node: _Element, mode: str = "body") -> str:
    """Render link."""
    inner = _render_inlines(node.children, mode)
    url = node.attrs.get("href")
    anchor_id = node.attrs.get("id") or node.attrs.get("name")
    id_latex = ""
    if anchor_id:
        id_latex = r"\protect\phantomsection\label{" + anchor_id + "}"

    if not url:
        if anchor_id:
            if inner:
                return id_latex + inner
            return id_latex + "{}"
        return inner

    lang = node.attrs.get("lang")
    if lang and _is_cjk(lang):
        key = lang_to_cjk_key(lang)
        macro = CJK_FONT_MACROS.get(key, "cjkja")
        open_token = "{" + "\\" + macro + "{"
        if not inner.startswith(open_token):
            inner = "{" + "\\" + macro + "{" + inner + "}}"

    if url.startswith("#"):
        target = url[1:]
        link = r"\hyperref[" + target + "]{" + inner + "}"
    else:
        link_inner = inner
        if url.startswith(("http://", "https://")):
            suffix = r" \printlinkurl{" + escape_url(url) + "}"
            link_inner = inner + suffix
        link = r"\href{" + escape_url(url) + "}{" + link_inner + "}"

    return id_latex + link


def _render_figure(node: _Element) -> str:
    """Render figure."""
    imgs: list[_Element] = []

    def scan(n: _Element) -> None:
        """Scan nested elements."""
        if n.tag == "img":
            imgs.append(n)
        for c in n.children:
            if isinstance(c, _Element):
                scan(c)

    scan(node)
    parts: list[str] = [r"\vspace{\markdownblockskip}", r"\noindent"]
    if imgs:
        parts.append("\n".join(_render_image(im) for im in imgs if _render_image(im)))
    else:
        parts.append(_render_inlines(node.children))
    parts.append("\n")
    caption_nodes = [c for c in _child_elements(node.children, "figcaption")]
    caption = ""
    if caption_nodes:
        caption = _render_inlines(caption_nodes[0].children).strip()
    if caption:
        parts.append(
            r"\par\vspace{-4pt}"
            + "\n"
            + r"{\itshape\fontsize{9.9pt}{11.88pt}\selectfont\color{muted} "
            + caption
            + "}"
        )
    parts.append("\n\\par\n\\vspace{\\markdownblockskip}\n")
    return "".join(parts)


_HEADING_CMDS: Final[Mapping[str, str]] = {
    "h1": "section",
    "h2": "subsection",
    "h3": "subsubsection",
    "h4": "paragraph",
    "h5": "subparagraph",
}


def _render_heading(node: _Element, level: int) -> str:
    """Render heading."""
    cmd = _HEADING_CMDS[node.tag]
    inner = _render_inlines(node.children, "heading").strip()
    id_attr = node.attrs.get("id") or node.attrs.get("name")
    label = r"\label{" + id_attr + "}" if id_attr else ""
    if level == 2 and id_attr == "toc":
        inner = r"\textit{" + inner + "}"
    return "\n\\" + cmd + "{" + inner + "}" + label + "\n"


def _render_h6_spaces_only(latex: str) -> str:
    """Prepare H6 breaks at spaces."""
    return _breaks_at_spaces_only(latex)


def _render_paragraph(node: _Element) -> str:
    """Render paragraph."""
    classes = (node.attrs.get("class", "") or "").split()
    id_attr = node.attrs.get("id") or node.attrs.get("name")
    anchor = ""
    if id_attr:
        anchor = r"\protect\phantomsection\label{" + id_attr + "}{}"

    if "h6" in classes:
        body = _render_inlines(node.children, "h6").strip()
        return (
            "\n\n"
            + anchor
            + r"\markdownh6{"
            + _render_h6_spaces_only(body)
            + "}"
            + "\n\n"
        )

    children = node.children
    if any(isinstance(c, _Element) and c.tag == "figure" for c in children):
        outputs: list[str] = []
        buf: list[_Element | str] = []

        def flush() -> None:
            """Flush buffered content."""
            if buf:
                rendered = _render_inlines(list(buf)).strip()
                if rendered:
                    outputs.append("\n\n" + anchor + rendered + "\n\n")
                buf.clear()

        for child in children:
            if isinstance(child, _Element) and child.tag == "figure":
                flush()
                outputs.append(_render_figure(child))
            else:
                buf.append(child)
        flush()
        return "".join(outputs)

    inner = _render_inlines(children).strip()
    if not inner:
        return ""
    return "\n\n" + anchor + inner + "\n\n"


def _render_list(node: _Element, ordered: bool, nested: bool = False) -> str:
    """Render list."""
    env = "enumerate" if ordered else "itemize"
    items = _child_elements(node.children, "li")
    parts: list[str] = []
    if not nested:
        parts.append("\\vspace{\\markdownblockskip}\n")
    parts.append(f"\\begin{{{env}}}\n")
    for li in items:
        parts.append(_render_li(li, ordered))
    parts.append(f"\\end{{{env}}}\n")
    if not nested:
        parts.append("\\vspace{\\markdownblockskip}\n")
    return "".join(parts)


def _render_li(li: _Element, ordered: bool) -> str:
    """Render li."""
    id_attr = li.attrs.get("id") or li.attrs.get("name")
    id_latex = r"\label{" + id_attr + "}" if id_attr else ""

    outputs: list[str] = []
    buf: list[_Element | str] = []

    def flush() -> None:
        """Flush buffered content."""
        if buf:
            rendered = _render_inlines(list(buf)).strip()
            if rendered:
                outputs.append(rendered)
            buf.clear()

    for child in li.children:
        if isinstance(child, str):
            buf.append(child)
        elif child.tag in ("ul", "ol"):
            flush()
            outputs.append("\n" + _render_list(child, child.tag == "ol", nested=True))
        elif child.tag == "p":
            flush()
            rendered = _render_inlines(child.children).strip()
            if rendered:
                outputs.append(rendered)
        elif child.tag == "dl":
            flush()
            outputs.append(_render_definition_lists([child]))
        elif child.tag == "blockquote":
            flush()
            outputs.append(_render_blockquote(child))
        elif child.tag == "pre":
            flush()
            outputs.append(_render_code_block(child))
        elif child.tag == "table":
            flush()
            outputs.append(_render_table(child))
        elif child.tag == "figure":
            flush()
            outputs.append(_render_figure(child))
        else:
            buf.append(child)
    flush()
    body = "\n\n".join(part for part in outputs if part.strip())
    return "\\item " + id_latex + body + "\n"


def _render_blockquote(node: _Element) -> str:
    """Render blockquote."""
    inner = _render_blocks(list(node.children)).strip()
    id_attr = node.attrs.get("id") or node.attrs.get("name")
    anchor = r"\protect\phantomsection\label{" + id_attr + "}{}" if id_attr else ""
    return (
        "\n\\begin{quote}\n" + anchor + inner + "\n\\end{quote}\n\\vspace{-0.168pt}\n"
    )


def _render_code_block(node: _Element) -> str:
    """Render a ``<pre>`` block (optionally preceded by a code-lang label)."""
    code_nodes = _child_elements(node.children, "code")
    if code_nodes:
        code_text = "".join(_plain_text(c) for c in code_nodes)
    else:
        code_text = _plain_text(node)

    code_text = code_text.removesuffix("\n")
    return _code_box(code_text, None, None)


def _code_box(code: str, title: str | None, lang: str | None) -> str:
    """Emit a tcolorbox + Verbatim code block, optionally titled."""
    options = [
        "enhanced",
        "colback=shadecolor",
        "colframe=black",
        "coltitle=white",
        "colbacktitle=black",
        "boxrule=0.4pt",
        "arc=0pt",
        "left=16pt",
        "right=16pt",
        "top=9pt",
        "bottom=9pt",
        "titlerule=0pt",
        "before skip=" + ("-3.54pt" if title else "15.822pt"),
        "after skip=9.522pt",
        r"fonttitle=\fontsize{8.8pt}{10.56pt}\selectfont\ttfamily",
    ]
    if title:
        options.extend(
            [
                "title={" + _latex_escape_chars(title) + "}",
                r"attach boxed title to top right={xshift=-17pt,yshift=0pt}",
                r"boxed title style={boxrule=0.4pt,arc=3pt,sharp corners=south,left=7.5pt,right=7.5pt,top=2.25pt,bottom=2.25pt,bottomrule=0pt,colback=black,colframe=black}",
            ]
        )
    body = (
        "\n\\begin{tcolorbox}["
        + ",\n  ".join(options)
        + "]\n"
        + "\\begin{Verbatim}[frame=none, breaklines, breaksymbolleft={}, vspace=0pt]\n"
        + code
        + "\n\\end{Verbatim}\n\\end{tcolorbox}\n"
    )
    return _cjk_mono_wrap(body, strict_cjk_key(lang))


def _render_table(node: _Element) -> str:
    """Render a full-width HTML table as ``xltabular``."""
    header_rows: list[list[_Element]] = []
    body_rows: list[list[_Element]] = []
    footer_rows: list[list[_Element]] = []

    def collect(section_tag: str, out: list[list[_Element]]) -> None:
        """Collect table rows."""
        for section in _child_elements(node.children, section_tag):
            for tr in _child_elements(section.children, "tr"):
                cells = [
                    c for c in _child_elements(tr.children) if c.tag in ("th", "td")
                ]
                if cells:
                    out.append(cells)

    for tr in _child_elements(node.children, "tr"):
        cells = [c for c in _child_elements(tr.children) if c.tag in ("th", "td")]
        if cells:
            body_rows.append(cells)

    if node.tag == "table":
        collect("thead", header_rows)
        collect("tbody", body_rows)
        collect("tfoot", footer_rows)

    all_rows = header_rows + body_rows + footer_rows
    if not all_rows:
        return ""

    col_count = max(len(row) for row in all_rows)

    def render_cell(cell: _Element, header: bool = False) -> str:
        """Render one table cell."""
        content = _render_inlines(cell.children).strip()
        return content

    rendered_rows: list[list[str]] = []
    for row in header_rows:
        rendered_rows.append([render_cell(c, True) for c in row])
    rendered_head_n = len(rendered_rows)
    rendered_body: list[list[str]] = [
        [render_cell(c) for c in row] for row in body_rows
    ]
    rendered_foot: list[list[str]] = [
        [render_cell(c) for c in row] for row in footer_rows
    ]

    def cell_align(cell: _Element | None) -> str:
        """Return cell alignment."""
        if cell is None:
            return "l"
        style = cell.attrs.get("style", "") or ""
        m = re.search(r"text-align\s*:\s*(left|center|right)", style, re.IGNORECASE)
        if m:
            val = m.group(1).lower()
            return {"left": "l", "center": "c", "right": "r"}[val]
        attr = (cell.attrs.get("align") or "").lower()
        if attr in ("center", "c"):
            return "c"
        if attr in ("right", "r"):
            return "r"
        return "l"

    aligns = ["l"] * col_count
    source_row = (header_rows or body_rows or [[]])[0]
    for idx, cell in enumerate(source_row[:col_count]):
        aligns[idx] = cell_align(cell)
    if header_rows:
        for idx in range(min(len(header_rows[0]), col_count)):
            a = cell_align(header_rows[0][idx])
            if a != "l":
                aligns[idx] = a

    xchar = {"c": "C", "r": "R", "l": "L"}
    colspecs = ["|" + xchar[aligns[i]] for i in range(col_count)] + ["|"]
    colspec = "".join(colspecs)
    begin = "\\begin{xltabular}{\\linewidth}{" + colspec + "}"
    end = "\\end{xltabular}"

    out: list[str] = [begin]

    def pad(row: list[str]) -> list[str]:
        """Pad row to column count."""
        return row + [""] * (col_count - len(row))

    if rendered_head_n:
        for i, rendered in enumerate(rendered_rows[:rendered_head_n]):
            pre = "\\hline\\rowcolor{black}" if i == 0 else ""
            cells = pad(rendered)[:col_count]
            cells = [r"\textcolor{white}{\bfseries " + c + "}" for c in cells]
            out.append(pre + " & ".join(cells) + r" \\")
        out.append("\\hline\\endhead")

    if rendered_foot:
        for rendered in rendered_foot:
            cells = pad(rendered)[:col_count]
            cells = [r"\textit{" + c + "}" if c else "" for c in cells]
            out.append("\\hline\\rowcolor{shadecolor}" + " & ".join(cells) + r" \\")
        out.append("\\hline\\endlastfoot")

    for i, rendered in enumerate(rendered_body):
        pre = "" if i == 0 and rendered_head_n else "\\hline "
        cells = pad(rendered)[:col_count]
        out.append(pre + " & ".join(cells) + r" \\")

    if not rendered_foot and out:
        out[-1] = out[-1] + r"\hline"
    out.append(end)
    return (
        "\n\\vspace{\\markdownblockskip}"
        + "\n".join(out)
        + "\n\\vspace{\\markdownblockskip}\n"
    )


def _render_code_lang_block(label: str, code: str, lang: str | None = None) -> str:
    """Render a ``div.code-lang`` + following code block."""
    effective_lang = lang
    if not effective_lang:
        n = label.replace("/", "")
        if n:
            effective_lang = n
    return _code_box(code, label or None, effective_lang)


def _render_definition_lists(dl_nodes: Sequence[_Element]) -> str:
    """Render one or more adjacent ``<dl>`` blocks (merged), ported layout."""
    items: list[tuple[list[_Element | str], list[list[_Element | str]]]] = []

    for dl in dl_nodes:
        current_term: list[_Element | str] | None = None
        current_defs: list[list[_Element | str]] = []

        def close_item() -> None:
            """Close current definition item."""
            nonlocal current_term, current_defs
            if current_term is not None:
                items.append((list(current_term), [list(d) for d in current_defs]))
            current_term = None
            current_defs = []

        for child in dl.children:
            if isinstance(child, _Element) and child.tag == "dt":
                close_item()
                current_term = list(child.children)
                current_defs = []
            elif isinstance(child, _Element) and child.tag == "dd":
                if current_term is None:
                    current_term = []
                current_defs.append(list(child.children))
            elif (isinstance(child, _Element) and child.tag in ("p",)) or (
                isinstance(child, str) and not child.strip()
            ):
                pass
        close_item()

    if not items:
        return ""

    def render_def_content(def_children: list[_Element | str]) -> str:
        """Render definition content."""
        parts: list[str] = []
        for blk in def_children:
            if isinstance(blk, str):
                if blk.strip():
                    parts.append(_render_inlines([blk]))
            elif blk.tag == "p":
                parts.append(_render_inlines(blk.children))
            else:
                rendered = _render_inlines(blk.children if blk.children else [])
                if rendered.strip():
                    parts.append(rendered)
        return " ".join(part for part in parts if part.strip())

    chunks: list[str] = []
    head_defs = ""

    def render_defs(defs: list[list[_Element | str]]) -> str:
        """Render definitions."""
        rendered_defs = [
            r"\hspace*{1.5em}{\itshape " + render_def_content(d) + r"}\par"
            for d in defs
        ]
        return " ".join(rendered_defs)

    for idx, (term_children, defs) in enumerate(items):
        term = _render_inlines(term_children).strip()
        rendered = render_defs(defs)
        if idx == 0:
            chunks.insert(0, r"\textbf{" + term + r"}\par")
            head_defs = rendered
        else:
            chunks.append(r"\textbf{" + term + r"}\par" + rendered)

    if len(chunks) == 1:
        return (
            r"\vspace{\markdownblockskip}"
            + chunks[0]
            + r"\begingroup "
            + head_defs
            + r"\endgroup\vspace{\markdownblockskip}"
        )
    return (
        r"\vspace{\markdownblockskip}"
        + chunks[0]
        + r"\begingroup "
        + head_defs
        + " "
        + " ".join(chunks[1:])
        + r"\endgroup\vspace{\markdownblockskip}"
    )


def _render_blocks(children: list[_Element | str]) -> str:
    """Render a sequence of block-level nodes into LaTeX."""
    outputs: list[str] = []
    i = 0
    n = len(children)
    while i < n:
        node = children[i]
        if isinstance(node, str):
            if node.strip():
                outputs.append(_render_inlines([node]))
            i += 1
            continue

        tag = node.tag
        if tag in _IGNORED_TAGS:
            i += 1
            continue

        if tag in ("h1", "h2", "h3", "h4", "h5"):
            outputs.append(_render_heading(node, int(tag[1])))
            i += 1
            continue
        if tag == "h6":
            id_attr = node.attrs.get("id") or node.attrs.get("name")
            if id_attr:
                outputs.append(r"\protect\phantomsection\label{" + id_attr + "}{}")
            body = _render_inlines(node.children, "h6").strip()
            outputs.append(r"\markdownh6{" + _render_h6_spaces_only(body) + "}")
            i += 1
            continue
        if tag == "p":
            outputs.append(_render_paragraph(node))
            i += 1
            continue
        if tag == "hr":
            outputs.append(
                "\n\\vspace{\\markdownblockskip}\\noindent\\rule{\\linewidth}{1.2pt}\\par\\vspace{\\markdownblockskip}\n"
            )
            i += 1
            continue
        if tag == "blockquote":
            outputs.append(_render_blockquote(node))
            i += 1
            continue
        if tag in ("ul", "ol"):
            outputs.append(_render_list(node, ordered=(tag == "ol")))
            i += 1
            continue
        if tag == "dl":
            group = [node]
            j = i + 1
            while j < n:
                nxt = children[j]
                if isinstance(nxt, _Element) and nxt.tag == "dl":
                    group.append(nxt)
                    j += 1
                elif isinstance(nxt, str) and not nxt.strip():
                    j += 1
                else:
                    break
            outputs.append(_render_definition_lists(group))
            i = j
            continue
        if tag == "pre":
            outputs.append(_render_code_block(node))
            i += 1
            continue
        if tag == "table":
            outputs.append(_render_table(node))
            i += 1
            continue
        if tag == "figure":
            outputs.append(_render_figure(node))
            i += 1
            continue
        if tag == "figcaption":
            outputs.append(r"{\itshape " + _render_inlines(node.children).strip() + "}")
            i += 1
            continue
        if tag == "div":
            classes = (node.attrs.get("class", "") or "").split()
            if "code-lang" in classes:
                label = _plain_text(node).strip()

                nxt = children[i + 1] if i + 1 < n else None

                j = i + 1
                while (
                    j < n and isinstance(children[j], str) and not children[j].strip()
                ):
                    j += 1
                nxt = children[j] if j < n else None
                if isinstance(nxt, _Element) and nxt.tag == "pre":
                    code_nodes = _child_elements(nxt.children, "code")
                    code_text = (
                        "".join(_plain_text(c) for c in code_nodes)
                        if code_nodes
                        else _plain_text(nxt)
                    )
                    code_text = code_text.removesuffix("\n")

                    code_lang = None
                    if code_nodes:
                        code_lang = (
                            code_nodes[0]
                            .attrs.get("class", "")
                            .replace("language-", "")
                            or None
                        )
                    outputs.append(_render_code_lang_block(label, code_text, code_lang))
                    i = j + 1
                    continue
                if label:
                    outputs.append(
                        r"\noindent{\small\texttt{"
                        + _latex_escape_chars(label)
                        + r"}}\par"
                    )
                    i += 1
                    continue
            if "footnotes" in classes or classes == ["footnotes"]:
                outputs.append(_render_blocks(list(node.children)))
                i += 1
                continue

            outputs.append(_render_blocks(list(node.children)))
            i += 1
            continue
        if tag in ("section", "article", "main", "header", "footer", "aside"):
            outputs.append(_render_blocks(list(node.children)))
            i += 1
            continue
        if tag in (
            "span",
            "a",
            "em",
            "strong",
            "b",
            "i",
            "code",
            "mark",
            "sup",
            "sub",
            "u",
            "s",
        ):
            outputs.append(_render_inlines([node]))
            i += 1
            continue
        if tag == "img":
            outputs.append(r"\noindent" + _render_image(node))
            i += 1
            continue

        if any(
            isinstance(c, _Element) and c.tag in _HEADING_CMDS for c in node.children
        ):
            outputs.append(_render_blocks(list(node.children)))
        else:
            inner = _render_inlines(list(node.children)).strip()
            if inner:
                outputs.append(inner)
        i += 1
    return "\n".join(part for part in outputs if part.strip())


def _html_to_latex_body(html_doc: str) -> str:
    """Convert an HTML document/fragment into a LaTeX body via the parser."""
    parser = _TreeBuilder()
    parser.feed(html_doc)
    parser.close()
    root = parser.root
    body = _find_first(root, "body") or root
    return _render_blocks(list(body.children))


def _html_to_latex(html_doc: str) -> str:
    """Return html to latex."""
    return _html_to_latex_body(html_doc)


_XELATEX_ERROR_RE: Final[re.Pattern[str]] = re.compile(r"^!", re.MULTILINE)


def _find_xelatex() -> str:
    """Locate the ``xelatex`` binary or raise a clear error."""
    found = shutil.which("xelatex")
    if not found:
        raise RuntimeError(
            "xelatex was not found on PATH; install XeLaTeX (TeX Live) "
            "with fontspec, xeCJK, mdframed, fvextra, titlesec, longtable, "
            "xltabular, colortbl, ruby, soul, framed, fancyhdr, lastpage, "
            "geometry, hyperref and ragged2e, plus the Noto and Symbola fonts."
        )
    return found


def _latex_to_pdf(tex_path: str, pdf_path: str) -> None:
    """Compile ``tex_path`` with XeLaTeX (twice) and move the PDF to ``pdf_path``."""
    xelatex = _find_xelatex()
    workdir = os.path.dirname(os.path.abspath(tex_path)) or "."
    base, _ = os.path.splitext(os.path.basename(tex_path))
    generated = os.path.join(workdir, base + ".pdf")

    last_output = ""
    for _ in range(2):
        result = subprocess.run(
            [
                xelatex,
                "-interaction=nonstopmode",
                "-halt-on-error",
                os.path.abspath(tex_path),
            ],
            capture_output=True,
            text=True,
            check=False,
            cwd=workdir,
        )
        last_output = (result.stdout or "") + (result.stderr or "")
        if result.returncode != 0:
            log_path = os.path.join(workdir, base + ".log")
            log_text = ""
            if os.path.exists(log_path):
                with open(log_path, encoding="utf-8", errors="replace") as f:
                    log_text = f.read()
            msg = last_output.strip() or log_text.strip() or "compilation failed"

            errors = [ln for ln in log_text.splitlines() if ln.startswith("!")]
            if errors:
                context = "\n".join(errors[:10])
                msg = context + "\n---\n" + msg[-2000:]
            raise RuntimeError(f"xelatex failed: {msg[-4000:]}")

    if not os.path.exists(generated):
        raise RuntimeError(
            "xelatex did not produce a PDF output; log tail:\n" + last_output[-3000:]
        )
    out_abs = os.path.abspath(pdf_path)
    out_dir = os.path.dirname(out_abs)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    shutil.move(generated, out_abs)


def _render_document_body(body_html: str, lang: str, config: FontConfig) -> str:
    """Render document body."""
    return _html_to_latex_body(body_html)


def _set_ruby_cjk_font(name: str) -> None:
    """Set ruby CJK font."""
    global _RUBY_CJK_FONT
    _RUBY_CJK_FONT = name


def convert(
    markdown_text: str,
    output_path: str | None = None,
    *,
    source_dir: str | None = None,
    lang: str | None = None,
    main_font: str | None = None,
    head_font: str | None = None,
    cjk_font: str | None = None,
    cjk_fonts: Mapping[str, str] | None = None,
    mono_font: str | None = None,
    symbol_font: str | None = None,
    page_layout: str | None = DEFAULT_PAGE_LAYOUT,
) -> bytes | None:
    """Convert Markdown (or raw HTML) text into a compiled PDF."""
    _geometry_options(page_layout)

    html_body = (
        markdown_text
        if _is_html(markdown_text)
        else MarkdownToHTML().convert(markdown_text)
    )
    doc_lang = lang or _extract_lang(html_body) or "en"
    main_cjk_key = _cjk_key_for_lang(doc_lang)

    base_cjk = dict(CJK_DEFAULT_FONTS)
    base_cjk.update({k: v for k, v in (cjk_fonts or {}).items() if v})
    if cjk_font:
        base_cjk[main_cjk_key] = cjk_font

    config = FontConfig(
        main=main_font or DEFAULT_MAIN_FONT,
        head=head_font or DEFAULT_HEAD_FONT,
        mono=mono_font or DEFAULT_MONO_FONT,
        symbol=symbol_font or DEFAULT_SYMBOL_FONT,
        cjk=dict(base_cjk),
    )

    full_html, metadata = _process_html(html_body, source_dir, doc_lang, config)
    if not metadata.lang:
        metadata = replace(metadata, lang=doc_lang)

    _set_ruby_cjk_font(config.cjk.get(main_cjk_key, DEFAULT_CJK_JP_FONT))

    body = _html_to_latex_body(full_html)

    header = _make_latex_header(
        config=config,
        cjk_fonts=config.cjk,
        main_cjk_key=main_cjk_key,
        pdf_metadata=metadata,
        page_layout=page_layout,
    )
    document = _make_latex_document(body, header, page_layout)

    output_tmp_pdf: str | None = None
    with tempfile.TemporaryDirectory(prefix="markdown2pdf_base_") as tmpdir:
        tex_path = os.path.join(tmpdir, "document.tex")
        with open(tex_path, "w", encoding="utf-8") as f:
            f.write(document)

        if output_path:
            _latex_to_pdf(tex_path, output_path)
            return None

        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            output_tmp_pdf = tmp.name
        try:
            _latex_to_pdf(tex_path, output_tmp_pdf)
            with open(output_tmp_pdf, "rb") as pdf_file:
                return pdf_file.read()
        finally:
            if output_tmp_pdf and os.path.exists(output_tmp_pdf):
                os.unlink(output_tmp_pdf)


def convert_file(
    input_path: str,
    output_path: str | None = None,
    *,
    lang: str | None = None,
    main_font: str | None = None,
    head_font: str | None = None,
    cjk_font: str | None = None,
    cjk_fonts: Mapping[str, str] | None = None,
    mono_font: str | None = None,
    symbol_font: str | None = None,
    page_layout: str | None = DEFAULT_PAGE_LAYOUT,
) -> bytes | None:
    """Read the file at ``input_path`` and convert its contents to a PDF."""
    _geometry_options(page_layout)
    with open(input_path, encoding="utf-8") as f:
        text = f.read()

    return convert(
        text,
        output_path,
        source_dir=os.path.dirname(os.path.abspath(input_path)),
        lang=lang,
        main_font=main_font,
        head_font=head_font,
        cjk_font=cjk_font,
        cjk_fonts=cjk_fonts,
        mono_font=mono_font,
        symbol_font=symbol_font,
        page_layout=page_layout,
    )


__all__ = [
    "CJK_DEFAULT_FONTS",
    "CJK_DEFAULT_MONO_FONTS",
    "CJK_FONT_KEYS",
    "DEFAULT_CJK_JP_FONT",
    "DEFAULT_CJK_KR_FONT",
    "DEFAULT_CJK_ZH_CN_FONT",
    "DEFAULT_CJK_ZH_HK_FONT",
    "DEFAULT_CJK_ZH_TW_FONT",
    "DEFAULT_HEAD_FONT",
    "DEFAULT_MAIN_FONT",
    "DEFAULT_MONO_FONT",
    "DEFAULT_PAGE_LAYOUT",
    "DEFAULT_SYMBOL_FONT",
    "PAGE_LAYOUTS",
    "PAGE_MARGIN_MM",
    "PAGE_PAPER_FORMAT",
    "DocumentMetadata",
    "FontConfig",
    "_geometry_options",
    "_make_latex_header",
    "_process_html",
    "convert",
    "convert_file",
    "generate_css",
    "generate_latex_preamble",
]
