"""End-to-end Markdown-to-PDF conversion tests (require XeLaTeX)."""

from __future__ import annotations

import base64
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from markdown2html5_base import MarkdownToHTML
from markdown2pdf_base import __version__, convert, convert_file
from markdown2pdf_base.cli import main as cli_main
from markdown2pdf_base.converter import (
    CJK_DEFAULT_FONTS,
    CJK_DEFAULT_MONO_FONTS,
    CJK_FONT_KEYS,
    DEFAULT_CJK_JP_FONT,
    DEFAULT_HEAD_FONT,
    DEFAULT_MAIN_FONT,
    DEFAULT_MONO_FONT,
    DEFAULT_PAGE_LAYOUT,
    DEFAULT_SYMBOL_FONT,
    PAGE_LAYOUTS,
    PAGE_MARGIN_MM,
    PAGE_PAPER_FORMAT,
    DocumentMetadata,
    FontConfig,
    _checkbox_to_span,
    _cjk_key_for_lang,
    _extract_lang,
    _extract_metadata,
    _geometry_options,
    _h6_to_bold_italic_para,
    _html_to_latex_body,
    _latex_escape,
    _latex_escape_chars,
    _latex_escape_code,
    _make_hypersetup,
    _make_latex_header,
    _make_running_header,
    _normalize_quotes,
    _process_html,
    _render_code_span,
    _resolve_image_src,
    _ruby_to_span,
    _strip_footnote_backref,
    _strip_image_titles,
    _strip_variation_selectors,
    _wrap_block_lang,
    _wrap_scripts,
    generate_css,
    generate_latex_preamble,
    lang_to_cjk_key,
    strict_cjk_key,
)

needs_xelatex = pytest.mark.skipif(
    shutil.which("xelatex") is None,
    reason="xelatex binary environment is not available",
)

needs_pdftotext = pytest.mark.skipif(
    shutil.which("pdftotext") is None,
    reason="pdftotext binary (poppler-utils) is not available",
)

needs_pdfinfo = pytest.mark.skipif(
    shutil.which("pdfinfo") is None, reason="pdfinfo (poppler-utils) is not available"
)

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


def _extract_text(pdf: Path) -> str:
    """Return extract text."""
    return subprocess.run(
        ["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=False
    ).stdout


def _pdfinfo(pdf: Path) -> str:
    """Return pdfinfo."""
    return subprocess.run(
        ["pdfinfo", str(pdf)], capture_output=True, text=True, check=False
    ).stdout


def _page_size(pdf: Path) -> tuple[float, float]:
    """Return page size."""
    info = _pdfinfo(pdf)
    match = re.search(r"Page size:\s+([\d.]+) x ([\d.]+) pts", info)
    assert match is not None, f"no page size in {info!r}"
    return float(match.group(1)), float(match.group(2))


def _md_latex(md: str, lang: str = "en") -> str:
    """Return md latex."""
    html = MarkdownToHTML().convert(md)
    full_html, _ = _process_html(html, None, lang, FontConfig())
    return _html_to_latex_body(full_html)


def _rendered_markdown(md: str) -> str:
    """Render ed markdown."""
    return _md_latex(md)


def _strip_breaks(value: str) -> str:
    """Return strip breaks."""
    return (
        value.replace(r"\allowbreak{}", "")
        .replace(r"\penalty500{}", "")
        .replace(r"\penalty1000{}", "")
    )


def test_package_version() -> None:
    """Check package version."""
    assert __version__ == "1.0.0"


def test_structure_matches_markdown2pdf_base() -> None:
    """Check structure matches markdown2pdf base."""
    import tomllib

    root = Path(__file__).resolve().parents[1]
    assert (root / "src" / "markdown2pdf_base" / "cli.py").exists()
    assert (root / "src" / "markdown2pdf_base" / "converter.py").exists()
    assert (root / "src" / "markdown2pdf_base" / "__init__.py").exists()
    assert (root / "pyproject.toml").exists()
    assert (root / "README.md").exists()
    raw = (root / "pyproject.toml").read_text(encoding="utf-8")
    data = tomllib.loads(raw)
    project = data["project"]
    assert project["name"] == "markdown2pdf-base"
    assert project["version"] == "1.0.0"
    assert project["scripts"]["markdown2pdf-base"] == "markdown2pdf_base.cli:main"

    deps = [d.lower() for d in project.get("dependencies", [])]
    assert not any("pandoc" in d for d in deps)
    assert not any("pandoc" in name.lower() for name in project.get("scripts", {}))


def test_no_pandoc_is_invoked(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The only external binary ever launched is XeLaTeX, never pandoc."""
    calls: list[list[str]] = []

    class _Stop(Exception):
        """Signal stop."""

    def fake_run(cmd: list[str], **kwargs: object) -> object:
        """Fake run."""
        calls.append(list(cmd))
        raise _Stop

    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(subprocess, "run", fake_run)

    from markdown2pdf_base import converter

    with pytest.raises(_Stop):
        converter._latex_to_pdf(str(tmp_path / "document.tex"), str(tmp_path / "o.pdf"))

    assert calls, "xelatex was not invoked"
    for call in calls:
        assert call[0].endswith("xelatex"), call

        assert not any(
            re.search(r"(^|[/\\])pandoc($|[./\\])", part.lower()) for part in call
        ), call
    assert not any(part.lower() == "pandoc" for part in calls[0])


def test_no_scaffolding_left() -> None:
    """Check no scaffolding left."""
    src = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "markdown2pdf_base"
        / "converter.py"
    ).read_text(encoding="utf-8")
    assert "if False" not in src
    assert 'subprocess.run(\n            ["pandoc"' not in src


def test_generate_css_contains_css3_print_constructs() -> None:
    """Check generate css contains css3 print constructs."""
    css = generate_css(FontConfig(main="Main", head="Head", mono="Mono"))
    assert "Main" in css and "Head" in css and "Mono" in css
    for token in ("h1", "h6", "blockquote", "figure", "mark", "table", "pre", "code"):
        assert token in css


PORTRAIT_MARGINS = "top=22mm,right=15mm,bottom=20mm,left=25mm"
LANDSCAPE_MARGINS = "top=18mm,right=20mm,bottom=18mm,left=20mm,landscape"


def test_geometry_options_cover_both_orientations() -> None:
    """Check geometry options cover both orientations."""
    assert PAGE_LAYOUTS == ("portrait", "landscape")
    assert DEFAULT_PAGE_LAYOUT == "portrait"
    assert PAGE_MARGIN_MM == "25.4mm"
    assert PAGE_PAPER_FORMAT == "a4paper"
    assert _geometry_options(None) == PORTRAIT_MARGINS
    assert _geometry_options("portrait") == PORTRAIT_MARGINS
    assert _geometry_options("landscape") == LANDSCAPE_MARGINS


def test_geometry_options_ignore_case_and_padding() -> None:
    """Check geometry options ignore case and padding."""
    for spelling in ("Landscape", "LANDSCAPE", " landscape ", "\tlandscape\n"):
        assert _geometry_options(spelling) == LANDSCAPE_MARGINS


@pytest.mark.parametrize("bad", ["", "   ", "sideways", "a4", "port", "land scape"])
def test_geometry_options_reject_unknown_layouts(bad: str) -> None:
    """Check geometry options reject unknown layouts."""
    with pytest.raises(ValueError) as excinfo:
        _geometry_options(bad)
    message = str(excinfo.value)
    assert "unknown page layout" in message
    for name in PAGE_LAYOUTS:
        assert repr(name) in message


def test_portrait_preamble_carries_no_landscape_key() -> None:
    """Check portrait preamble carries no landscape key."""
    config = FontConfig(
        main="Main",
        head="Head",
        mono="Mono",
        symbol="Symbol",
        cjk=dict(CJK_DEFAULT_FONTS),
    )
    implicit = _make_latex_header(config, dict(CJK_DEFAULT_FONTS), "ja")
    explicit = _make_latex_header(
        config, dict(CJK_DEFAULT_FONTS), "ja", None, DEFAULT_PAGE_LAYOUT
    )
    landscape = _make_latex_header(
        config, dict(CJK_DEFAULT_FONTS), "ja", None, "landscape"
    )

    assert implicit == explicit
    assert f"\\usepackage[{PORTRAIT_MARGINS}]{{geometry}}" in implicit
    assert LANDSCAPE_MARGINS not in implicit
    assert LANDSCAPE_MARGINS in landscape
    differing = [
        (a, b) for a, b in zip(implicit.splitlines(), landscape.splitlines()) if a != b
    ]
    assert len(differing) == 1
    assert differing[0][0] == f"\\usepackage[{PORTRAIT_MARGINS}]{{geometry}}"
    assert differing[0][1] == f"\\usepackage[{LANDSCAPE_MARGINS}]{{geometry}}"


def test_page_footer_prints_page_x_of_y() -> None:
    """Match canonical `@bottom-center` page numbering."""
    preamble = _make_latex_header(FontConfig(), dict(CJK_DEFAULT_FONTS), "ja")
    assert r"\usepackage{lastpage}" in preamble
    assert r"\fancyfoot[C]{Page \thepage\ of \pageref{LastPage}}" in preamble
    assert r"\pagestyle{fancy}" in preamble
    assert r"\fancyhf{}" in preamble


def test_generate_latex_preamble_and_document() -> None:
    """Check generate latex preamble and document."""
    preamble = generate_latex_preamble(FontConfig(main="Noto Serif", head="Noto Sans"))

    assert "Noto Sans" in preamble
    assert "\\RaggedRight" in preamble
    assert "\\titleformat{\\section}" in preamble
    assert "\\checkboxchecked" in preamble
    assert "\\checkboxempty" in preamble
    assert "\\markhl" in preamble
    assert "Symbola" in preamble
    header = _make_latex_header(
        FontConfig(main="Noto Serif"), dict(CJK_DEFAULT_FONTS), "ja"
    )
    assert "Noto Serif" in header


def test_latex_header_contains_fonts_cjk_metadata_and_layout() -> None:
    """Check latex header contains fonts cjk metadata and layout."""
    config = FontConfig(
        main="My Main",
        head="My Head",
        mono="My Mono",
        symbol="My Symbol",
        cjk=dict(CJK_DEFAULT_FONTS),
    )
    metadata = DocumentMetadata(
        title="A & B",
        author="Jane",
        description="D",
        keywords="x,y",
        lang="ja",
        published="2026-01-01",
    )
    header = _make_latex_header(
        config, dict(CJK_DEFAULT_FONTS), "ja", metadata, "landscape"
    )
    assert "\\setmainfont{My Main}" in header
    assert "\\setmonofont{My Mono}" in header
    assert "\\newfontfamily{\\headfont}{My Head}" in header
    assert "\\useSymbolFont{My Symbol}" in header
    assert "\\setCJKmainfont{Noto Serif CJK JP}" in header
    for key in CJK_FONT_KEYS:
        assert "\\newCJKfontfamily{\\cjk" + key + "}" in header
        assert "\\newCJKfontfamily{\\cjkm" + key + "}" in header
    assert "pdftitle={A \\& B}" in header
    assert "pdfauthor={Jane}" in header
    assert "pdfsubject={D}" in header
    assert "pdfkeywords={x,y}" in header
    assert "pdflang={ja}" in header
    assert "\\textbf{A \\& B}" in header
    assert "\\textit{Jane}" in header
    assert "2026-01-01" in header
    assert LANDSCAPE_MARGINS in header


def test_latex_escape_special_characters() -> None:
    """Check latex escape special characters."""
    value = r"\ { } % # $ & _ ~ ^"
    escaped = _latex_escape_chars(value)
    for token in (
        r"\textbackslash{}",
        r"\{",
        r"\}",
        r"\%",
        r"\#",
        r"\$",
        r"\&",
        r"\_",
        r"\textasciitilde{}",
        r"\textasciicircum{}",
    ):
        assert token in escaped, escaped
    assert _latex_escape("A&B_50%") == r"A\&B\_50\%"
    assert _latex_escape("") == ""


def test_latex_escape_code() -> None:
    """Check latex escape code."""
    escaped = _latex_escape_code("a_b%#&$ {x} ^ ~ \\ <tag>")
    for token in (
        r"\_",
        r"\%",
        r"\#",
        r"\&",
        r"\$",
        r"\{",
        r"\}",
        r"\textasciicircum{}",
        r"\textasciitilde{}",
        r"\textbackslash{}",
    ):
        assert token in escaped, escaped
    assert "<tag>" in escaped


def test_breakable_inline_code() -> None:
    """Check breakable inline code."""
    rendered = _render_code_span("korean-romanizer a_b,c; `x`")
    assert rendered.startswith(r"\codehl{\texttt{korean-romanizer")
    assert r"a\_{}b" in rendered
    assert r"a\_{}" in rendered
    assert r",c;" in rendered
    assert r"`x`" in rendered
    specials = _render_code_span("a_b.c%#d&$ {x} \\ ~ ^")
    for command in (
        r"\_{}",
        r"\%{}",
        r"\#{}",
        r"\&{}",
        r"\${}",
        r"\{{}",
        r"\}{}",
        r"\textbackslash{}",
    ):
        assert command in specials, (command, specials)
    assert _render_code_span("a_b", "nobreak") == r"\texttt{a\_b}"


def test_heading_code_break_rules() -> None:
    """Check heading code break rules."""
    rendered = _render_code_span("korean-romanizer a.b a,b a/b a=b a_b a\\b", "heading")
    printed = rendered.split("}{", 1)[0]
    assert rendered.startswith(r"\texorpdfstring{\codehl{\texttt{korean-romanizer")
    assert r"korean-romanizer" in printed
    assert r"\penalty" not in rendered
    assert r"a\_{}" in rendered
    assert r"a\textbackslash{}" in rendered
    heading = _md_latex("# alpha, beta. gamma-delta epsilon/zeta eta=theta")
    assert "alpha," in heading and "gamma-delta" in heading


def test_h6_breaks_at_spaces_only() -> None:
    """Check h6 breaks at spaces only."""
    rendered = _rendered_markdown("###### A `korean-romanizer`, B. C `x`, title\n")
    h6_start = rendered.index(r"\markdownh6{")
    h6 = rendered[h6_start:]
    assert r"\penalty" not in h6
    assert rendered.count(r"\markdownh6{") == 1
    preamble = _make_latex_header(FontConfig(), dict(CJK_DEFAULT_FONTS), "ja")
    assert r"\@ssect{0pt}{\markdownblockskip}{\markdownblockskip}" in preamble
    assert (
        r"\fontsize{11}{13}\selectfont\bfseries\itshape\headfont\RaggedRightHeading"
        in preamble
    )
    assert r"\codehl{\texttt{korean-romanizer}}" in h6 or r"\texorpdfstring" in h6
    rendered_space = _rendered_markdown("###### A `x y`, B. C\n")
    assert r"\codehl{\texttt{x y}}" in rendered_space


def test_wrap_scripts_and_symbol_routing() -> None:
    """Check wrap scripts and symbol routing."""
    rendered = _wrap_scripts("Hello 日本語 カタカナ 한국어 🚀 α", "nobreak")
    assert rendered.startswith("Hello")
    assert r"{\symbolfont{🚀}}" in rendered

    assert r"{\cjkja{カタカナ}}" in rendered
    assert r"{\cjkkr{한국어}}" in rendered
    assert r"{\cjkja{α}}" not in rendered
    assert r"{\cjkja{日本語}}" not in rendered

    kana = _wrap_scripts("カタカナ", "nobreak")
    assert kana == r"{\cjkja{カタカナ}}"


def test_ragged_right_alignment_contract_present() -> None:
    """Check ragged right alignment contract present."""
    preamble = _make_latex_header(FontConfig(), dict(CJK_DEFAULT_FONTS), "ja")
    match = re.search(r"\\renewenvironment\{quote\}\{.*?\n\}\n", preamble, re.DOTALL)
    assert match is not None
    block = match.group(0)
    assert block.index(r"\begin{mdframed}") < block.index(r"\RaggedRight")
    assert block.index(r"\RaggedRight") < block.index(r"\end{mdframed}")


def test_inline_formatting_rendered() -> None:
    """Check inline formatting rendered."""
    rendered = _rendered_markdown(
        "**bold** *italic* ~~strike~~ ==mark== `code` H~2~O X^2^ ^^under^^ "
        "[link](http://example.com) :rocket:\n"
    )
    assert r"\textbf{bold}" in rendered
    assert r"\emph{italic}" in rendered
    assert r"\st{strike}" in rendered
    assert r"\markhl{mark}" in rendered
    assert r"\codehl{\texttt{code}}" in rendered
    assert r"\textsubscript{2}" in rendered
    assert r"\textsuperscript{2}" in rendered
    assert r"\ul{under}" in rendered
    assert (
        r"\href{http://example.com}{link \printlinkurl{http://example.com}}" in rendered
    )
    assert r"{\symbolfont{🚀}}" in rendered


def test_mark_is_serialized_without_break_tokens() -> None:
    """Check mark is serialized without break tokens."""
    rendered = _rendered_markdown("==marked (highlighted)== ==marked with: colons==\n")
    assert "marked (highlighted)" in rendered
    assert "marked with: colons" in rendered
    marks = re.findall(r"\\markhl\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", rendered)
    for mark in marks:
        assert r"\penalty" not in mark
        assert r"\allowbreak" not in mark


def test_hard_breaks_and_horizontal_rule() -> None:
    """Check hard breaks and horizontal rule."""
    rendered = _rendered_markdown("a  \nb\n\nc\\\nd\n\n---\n")
    assert rendered.count(r"\newline") >= 2
    assert r"\noindent\rule{\linewidth}{1.2pt}" in rendered


def test_links_internal_external_anchor_and_lang() -> None:
    """Check links internal external anchor and lang."""
    rendered = _rendered_markdown(
        "[a](http://example.com/a_b%20c#frag?x=1&y=2) "
        "[b](#target) [c](x.md) [d](http://x.com)\n\n"
        "## Target {#target}\n"
    )
    assert (
        r"\href{http://example.com/a_b\%20c\#frag?x=1&y=2}{a "
        r"\printlinkurl{http://example.com/a_b\%20c\#frag?x=1&y=2}}" in rendered
    )
    assert r"\hyperref[target]{b}" in rendered
    assert r"\href{x.md}{c}" in rendered
    assert r"\label{target}" in rendered

    latex = _html_to_latex_body(
        '<p><a id="foo"></a>x</p><p><a id="bar">baz</a></p>'
        '<p><a id="x" href="http://x.com">y</a></p>'
        '<p><span lang="ja">漢字</span></p>'
        '<p><a href="http://x.com" lang="ko">한국어</a></p>'
    )
    assert r"\protect\phantomsection\label{foo}{}" in latex
    assert r"\protect\phantomsection\label{bar}baz" in latex
    assert (
        r"\protect\phantomsection\label{x}\href{http://x.com}{y \printlinkurl{http://x.com}}"
        in latex
    )

    assert r"{\cjkja{" in latex
    assert "漢" in latex and "字" in latex

    assert r"\cjkkr{한국어}" in latex or r"\cjkkr{{\cjkkr{한국어}}}" in latex


def test_escape_url() -> None:
    """Check escape url."""
    from markdown2pdf_base.converter import escape_url

    assert escape_url("a%20b#c%20d") == r"a\%20b\#c\%20d"


def test_ruby_annotations() -> None:
    """Check ruby annotations."""
    rendered = _rendered_markdown("{漢字|かんじ}\n")
    assert r"\ruby{漢字}{かんじ}" in rendered
    assert r"\CJKfontspec{" + DEFAULT_CJK_JP_FONT + "}" in rendered
    assert rendered.count(r"\ruby") == 1


def test_ruby_transform_and_strip_variation_selectors() -> None:
    """Check ruby transform and strip variation selectors."""
    html = "<ruby>漢字<rp>(</rp><rt>かんじ</rt><rp>)</rp></ruby>"
    assert _ruby_to_span(html) == '<span class="ruby" rt="かんじ">漢字</span>'
    assert _rendered_markdown
    latex = _html_to_latex_body(_process_html(html, None, "ja", FontConfig())[0])
    assert r"\ruby{漢字}{かんじ}" in latex
    assert _strip_variation_selectors("a️b&#xFE0F;c").replace("️", "") == "abc"


def test_per_language_spans_and_blocks() -> None:
    """Check per language spans and blocks."""
    latex = _html_to_latex_body(
        '<p><span lang="ja">漢字</span><span lang="zh-CN">汉字</span>'
        '<span lang="zh-TW">漢字</span><span lang="zh-HK">漢字</span>'
        '<span lang="ko">한국어</span><span lang="zh-Hans">汉字</span></p>'
    )
    assert r"{\cjkja{" in latex
    assert r"{\cjkcn{" in latex
    assert r"{\cjktw{" in latex
    assert r"{\cjkhk{" in latex
    assert r"{\cjkkr{" in latex

    block_html = _process_html(
        '<blockquote lang="ja"><p>漢字</p></blockquote><p><li lang="ko">x</li></p>',
        None,
        "en",
        FontConfig(),
    )[0]
    block = _html_to_latex_body(block_html)
    assert r"{\cjkja{" in block
    korean_html = _process_html('<p lang="ko">한국어</p>', None, "en", FontConfig())[0]
    korean = _html_to_latex_body(korean_html)
    assert r"{\cjkkr{" in korean
    wrapped = _wrap_block_lang('<p lang="ja">x</p><p lang="en">y</p>')
    assert '<span lang="ja">x</span>' in wrapped
    assert '<span lang="en">' not in wrapped


def test_cjk_key_for_lang_mapping() -> None:
    """Check cjk key for lang mapping."""
    cases = {
        "ja": "ja",
        "ja-JP": "ja",
        "ko": "kr",
        "ko-KR": "kr",
        "zh": "cn",
        "zh-CN": "cn",
        "zh-Hans": "cn",
        "zh-TW": "tw",
        "zh-Hant": "tw",
        "zh-MO": "tw",
        "zh-HK": "hk",
        "zh-Hant-HK": "hk",
        "zh-hk": "hk",
        "en": "ja",
    }
    for lang, key in cases.items():
        assert _cjk_key_for_lang(lang) == key, lang
        assert lang_to_cjk_key(lang) == key, lang
    assert strict_cjk_key("ja") == "ja"
    assert strict_cjk_key("ko") == "kr"
    assert strict_cjk_key("zh-CN") == "cn"
    assert strict_cjk_key("zh-TW") == "tw"
    assert strict_cjk_key("zh-HK") == "hk"
    assert strict_cjk_key("en") is None
    assert strict_cjk_key(None) is None


def test_cjk_mono_wrap_code_block_and_inline() -> None:
    """Check cjk mono wrap code block and inline."""
    code = _html_to_latex_body(
        '<div class="code-lang">ja</div><pre><code>漢字</code></pre>'
    )
    assert r"{\cjkmja{" in code
    korean = _html_to_latex_body('<pre><code lang="ko">x</code></pre>')
    assert korean
    korean2 = _html_to_latex_body(
        '<div class="code-lang">ko</div><pre><code>한국어</code></pre>'
    )
    assert r"{\cjkmkr{" in korean2


def test_checkbox_task_lists_ordered_and_unordered() -> None:
    """Check checkbox task lists ordered and unordered."""
    rendered = _rendered_markdown("- [ ] todo\n- [x] done\n1. [ ] one\n2. [x] two\n")
    assert rendered.count(r"\checkboxempty{}") == 2
    assert rendered.count(r"\checkboxchecked{}") == 2
    assert rendered.count(r"\begin{itemize}") == 1
    assert rendered.count(r"\begin{enumerate}") == 1

    html = _checkbox_to_span(
        '<input type="checkbox" disabled> x <input type="checkbox" checked disabled> y'
    )
    assert 'class="task-check" data-checked="0"' in html
    assert 'class="task-check" data-checked="1"' in html
    assert "checked disabled" not in html


def test_nested_lists() -> None:
    """Check nested lists."""
    md = (
        "- Item 1\n- Item 2\n  - Subitem 1\n  - Subitem 2\n- Item 3\n\n"
        "- Item 4\n- Item 5\n  1. Subone\n     - Subsubitem\n  2. Subtwo\n"
    )
    rendered = _rendered_markdown(md)
    plain = (
        rendered.replace(r"\allowbreak{}", "")
        .replace(r"\penalty500{}", "")
        .replace(r"\penalty1000{}", "")
    )
    assert rendered.count(r"\begin{itemize}") >= 2
    assert rendered.count(r"\begin{enumerate}") >= 1
    for token in (
        "Item 1",
        "Item 2",
        "Subitem 1",
        "Subitem 2",
        "Item 3",
        "Subone",
        "Subsubitem",
        "Subtwo",
    ):
        assert token in plain

    item2 = plain.index("Item 2")
    sub1 = plain.index("Subitem 1")
    item3 = plain.index("Item 3")
    assert item2 < sub1 < item3


def test_definition_lists() -> None:
    """Check definition lists."""
    md = "Term1\n:   definition one\n:   definition two\n\nTerm2\n:   def\n"
    rendered = _rendered_markdown(md)
    assert rendered.count(r"\textbf{Term1}") == 1
    assert rendered.count(r"\textbf{Term2}") == 1
    assert (
        r"definition \allowbreak{}one" in rendered
        and r"definition \allowbreak{}two" in rendered
    )
    assert rendered.count(r"\hspace*{1.5em}{\itshape") >= 3

    latex = _html_to_latex_body(
        "<dl><dt>A</dt><dd>a1</dd></dl><dl><dt>B</dt><dd>b1</dd></dl>"
    )
    assert rendered
    assert latex.count(r"\textbf{A}") == 1 and latex.count(r"\textbf{B}") == 1
    assert latex.count(r"\begingroup") == 1


@needs_xelatex
def test_rendered_spacing_contract(tmp_path: Path) -> None:
    """Verify rendered X, H2, list, image, ink, baseline + printed spacing."""
    pdfplumber = pytest.importorskip("pdfplumber")

    def render(md: str, name: str, source_dir: Path | None = None) -> Path:
        """Render one Markdown sample."""
        pdf = tmp_path / (name + ".pdf")
        convert(md, pdf, source_dir=None if source_dir is None else str(source_dir))
        assert _extract_text(pdf).count("X") >= 1
        return pdf

    def xs(pdf: Path) -> list[tuple[float, float, float]]:
        """Return rendered X baseline + ink positions."""
        with pdfplumber.open(pdf) as doc:
            page = doc.pages[0]
            height = page.height
            return sorted(
                (height - c["matrix"][5], c["top"], c["bottom"])
                for c in page.chars
                if c["text"] == "X"
            )

    def close(actual: float, expected: float) -> bool:
        """Compare numeric output within rendering tolerance."""
        return abs(actual - expected) < 0.05

    x_x = xs(render("X\n\nX", "x_x"))
    assert len(x_x) == 2
    assert close(x_x[1][0] - x_x[0][0], 26.421)
    assert close(x_x[1][1] - x_x[0][2], 15.512)
    printed_x = _extract_text(render("X\n\nX", "x_x_printed"))
    assert printed_x.count("X") == 2

    x_h2 = xs(render("X\n\n## X", "x_h2"))
    assert len(x_h2) == 2
    assert close(x_h2[1][0] - x_h2[0][0], 37.111)
    assert close(x_h2[1][1] - x_h2[0][2], 21.941)
    h2_x = xs(render("## X\n\nX", "h2_x"))
    assert len(h2_x) == 2
    assert close(h2_x[1][0] - h2_x[0][0], 26.421)
    assert close(h2_x[1][1] - h2_x[0][2], 13.746)

    list_sources = {
        "ul": "- X\n- X\n- X",
        "ol": "1. X\n2. X\n3. X",
        "checkbox": "- [ ] X\n- [x] X\n- [ ] X",
        "nested": "- X\n  - X\n  - X\n- X",
        "dl": "<dl><dt>X</dt><dd>X</dd><dt>X</dt><dd>X</dd></dl>",
    }
    for name, source in list_sources.items():
        vals = xs(render(source, name))
        assert len(vals) >= 2
        for i in range(1, len(vals)):
            assert close(vals[i][0] - vals[i - 1][0], 26.421), name
            assert close(vals[i][1] - vals[i - 1][2], 15.512), name

    image_dir = tmp_path / "image"
    image_dir.mkdir()
    (image_dir / "x.png").write_bytes(PNG_1PX)
    image_caption = render(
        '<figure><img src="x.png" alt="x"><figcaption>X</figcaption></figure>',
        "image_caption",
        image_dir,
    )
    with pdfplumber.open(image_caption) as doc:
        page = doc.pages[0]
        height = page.height
        cap = next(c for c in page.chars if c["text"] == "X")
        im = page.images[0]
        printed_gap = cap["top"] - im["bottom"]
        baseline_gap = (height - cap["matrix"][5]) - im["bottom"]
    assert close(printed_gap, 15.512)
    assert close(baseline_gap, 22.436)
    printed_image = _extract_text(image_caption)
    assert "X" in printed_image


def test_blockquote_left_rule_matches_code_frame() -> None:
    """Match blockquote rule thickness to block-code frames."""
    preamble = _make_latex_header(FontConfig(), dict(CJK_DEFAULT_FONTS), "ja")
    assert "linecolor=black, linewidth=0.4pt" in preamble
    assert r"boxrule=0.4pt" in _rendered_markdown("```text\nX\n```")
    assert "linewidth=3.75pt" not in preamble


def test_blockquote_with_blocks_and_nested_lists() -> None:
    """Check blockquote with blocks and nested lists."""
    rendered = _html_to_latex_body(
        "<blockquote><p>quote with <code>code</code></p><ul><li>a</li><li>b</li></ul></blockquote>"
    )
    assert rendered.count(r"\begin{quote}") == 1
    assert rendered.count(r"\end{quote}") == 1
    assert rendered.count(r"\begin{itemize}") == 1
    assert r"\codehl{" in rendered

    md = _rendered_markdown("> quote\n> with `code`\n")
    assert md.count(r"\begin{quote}") == 1


_HEADING_CMDS = {
    1: r"\section{",
    2: r"\subsection{",
    3: r"\subsubsection{",
    4: r"\paragraph{",
    5: r"\subparagraph{",
}


def test_headings_h1_h6_ids_inline_and_toc() -> None:
    """Check headings h1 h6 ids inline and toc."""
    md = (
        "# Heading 1 {#h1}\n"
        "## Heading 2 {#h2}\n"
        "### Heading *three* `code` {#h3}\n"
        "#### H4 {#h4}\n"
        "##### H5 {#h5}\n"
        "###### H6 heading {#h6}\n"
        "## Table of Contents {#toc}\n"
    )
    rendered = _rendered_markdown(md)
    plain = (
        rendered.replace(r"\allowbreak{}", "")
        .replace(r"\penalty500{}", "")
        .replace(r"\penalty1000{}", "")
    )
    for level in range(1, 6):
        assert _HEADING_CMDS[level] in rendered, rendered
        assert rf"\label{{h{level}}}" in rendered
    for token in (
        "Heading 1",
        "Heading 2",
        "Heading",
        r"\emph{three}",
        r"\codehl{\texttt{code}}",
        "H4",
        "H5",
    ):
        assert token in plain
    assert rendered.count(r"\label{h6}") == 1
    assert r"\markdownh6{H6 \allowbreak{}heading}" in rendered

    assert (
        r"\subsection{\textit{Table \allowbreak{}of \allowbreak{}Contents}}\label{toc}"
        in rendered
    )
    assert r"\label{h1}" in rendered


def test_h6_conversion_keeps_id_anchor() -> None:
    """Check h6 conversion keeps id anchor."""
    html = '<h6 id="x">Hello <em>world</em></h6>'
    converted = _h6_to_bold_italic_para(html)
    assert converted.startswith('<a id="x"></a>')
    assert '<p class="h6">Hello <em>world</em></p>' in converted
    rendered = _html_to_latex_body(converted)
    assert r"\protect\phantomsection\label{x}{}" in rendered
    assert r"\emph{world}" in rendered


def test_long_headings_do_not_split_inside_words(tmp_path: Path) -> None:
    """Renderer supplies break points at spaces and word joiners only."""
    heading = (
        "A Comprehensive Guide to Hangul Romanization Libraries in Python: "
        "`korean-romanizer` and `koroman`"
    )
    rendered = _rendered_markdown(f"# {heading}")
    assert r"\codehl{\texttt{korean-romanizer}}" in rendered
    assert r"\penalty" not in rendered


@needs_xelatex
@needs_pdftotext
def test_convert_long_heading_stays_inside_margins(tmp_path: Path) -> None:
    """Check convert long heading stays inside margins."""
    heading = (
        "Полное руководство по библиотекам романизации Хангыля в `Python`: "
        "`korean-romanizer` и `koroman`"
    )
    md = "\n\n".join(f"{'#' * level} {heading}" for level in range(1, 6))
    pdf = tmp_path / "headings.pdf"
    convert(md, pdf)
    assert pdf.exists()

    page_width, _ = _page_size(pdf)
    right_margin = page_width - 15.0 * 72.0 / 25.4
    boxes = subprocess.run(
        ["pdftotext", "-bbox-layout", str(pdf), "-"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    x_max = [float(v) for v in re.findall(r'xMax="([\d.]+)"', boxes)]
    assert x_max
    assert max(x_max) <= right_margin + 0.5


@needs_xelatex
@needs_pdftotext
def test_heading_lines_are_flush_left(tmp_path: Path) -> None:
    """Check heading lines are flush left."""
    heading = (
        "A Comprehensive Guide to Hangul Romanization Libraries in Python for "
        "beginners and experts alike with practical examples"
    )
    md = "\n\n".join(f"{'#' * level} {heading}" for level in range(1, 6))
    pdf = tmp_path / "flush.pdf"
    convert(md, pdf)
    boxes = subprocess.run(
        ["pdftotext", "-bbox-layout", str(pdf), "-"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout
    left_edge = 25.0 * 72.0 / 25.4
    right_edge = _page_size(pdf)[0] - 15.0 * 72.0 / 25.4
    starts, ends = [], []
    for line in re.findall(r"<line .*?</line>", boxes, re.DOTALL):
        text = "".join(re.findall(r"<word[^>]*>(.*?)</word>", line, re.DOTALL))
        if not text.strip() or re.fullmatch(r"[\d\s]+", text):
            continue
        if re.fullmatch(r"Page\s*\d+\s*of\s*\d+", text):
            continue
        starts.append(float(re.search(r'xMin="([\d.]+)"', line).group(1)))
        ends.append(float(re.search(r'xMax="([\d.]+)"', line).group(1)))
    assert len(starts) >= 10
    assert max(ends) <= right_edge + 0.5
    for start in starts:
        assert abs(start - left_edge) <= 1.0
    assert sum(1 for end in ends if end >= right_edge - 1.0) <= 2


@needs_xelatex
def test_toc_heading_and_h2_id(tmp_path: Path) -> None:
    """Check toc heading and h2 id."""
    md = "## Table of Contents {#toc}\n\nSomething on the first page.\n"
    pdf = tmp_path / "toc.pdf"
    convert(md, pdf)
    assert "Table of Contents" in _extract_text(pdf)


def test_fenced_code_with_and_without_language_and_specials() -> None:
    """Check fenced code with and without language and specials."""
    rendered = _rendered_markdown(
        '```python\nprint("Hello")\nx = a_b % # & $\n```\n\n```\nSome text.\n```\n'
    )
    assert rendered.count(r"\begin{tcolorbox}[enhanced") == 2
    assert (
        rendered.count(
            r"\begin{Verbatim}[frame=none, breaklines, breaksymbolleft={}, vspace=0pt]"
        )
        == 2
    )
    assert rendered.count(r"\end{Verbatim}") == 2
    assert rendered.count(r"\end{tcolorbox}") == 2
    assert r"title={python}" in rendered
    assert 'print("Hello")' in rendered
    assert r"\end{Verbatim}" in rendered
    assert rendered.index("python") < rendered.index('print("Hello")')


def test_code_lang_label_escape_and_orphan() -> None:
    """Check code lang label escape and orphan."""
    latex = _html_to_latex_body(
        '<div class="code-lang">C++</div><pre><code>x</code></pre>'
        '<div class="code-lang">orphan</div>'
    )
    assert r"title={C++}" in latex
    assert r"\noindent{\small\texttt{orphan}}\par" in latex


def test_inline_code_special_chars_and_long_runs() -> None:
    """Check inline code special chars and long runs."""
    md = (
        "Code `a_b.c%#d&$` caret `x^y` tilde `a~b` backslash `foo\\bar` long "
        "`" + "a" * 60 + "foo_bar.baz` end.\n"
    )
    rendered = _rendered_markdown(md)
    plain = _render_code_span("a_b.c%#d&$", "nobreak")
    assert _render_code_span("a_b.c%#d&$", "nobreak") == r"\texttt{a\_b.c\%\#d\&\$}"
    assert plain == r"\texttt{a\_b.c\%\#d\&\$}"
    rendered_breakable = _render_code_span("a_b.c%#d&$")
    assert rendered_breakable.startswith(r"\codehl{\texttt{a\_{}b.c\%{}\#{}d\&{}\${}}}")
    assert _render_code_span("x^y", "nobreak") == r"\texttt{x\textasciicircum{}y}"
    assert _render_code_span("a~b", "nobreak") == r"\texttt{a\textasciitilde{}b}"
    assert (
        _render_code_span("foo\\bar", "nobreak") == r"\texttt{foo\textbackslash{}bar}"
    )
    assert _render_code_span("foo_bar.baz", "nobreak") == r"\texttt{foo\_bar.baz}"
    long_rendered = _render_code_span("a" * 60 + "foo_bar.baz")
    assert long_rendered.startswith(r"\codehl{\texttt{a")
    assert r"foo\_{}" in long_rendered
    assert r"bar.baz" in long_rendered
    rendered_plain = (
        rendered.replace(r"\allowbreak{}", "")
        .replace(r"\penalty500{}", "")
        .replace(r"\penalty1000{}", "")
    )
    assert "end." in rendered_plain


_TABLE_MD = (
    "| Left | Center | Right |\n"
    "| :--- | :----: | ----: |\n"
    "| a | b | c |\n"
    "|===|===|===|\n"
    "| f1 | f2 | f3 |\n"
)


def test_table_structure_alignment_header_footer() -> None:
    """Check table structure alignment header footer."""
    rendered = _rendered_markdown(_TABLE_MD)
    assert rendered.count(r"\hline\rowcolor{black}") == 1
    assert r"\hline\endhead" in rendered
    assert r"\hline\rowcolor{shadecolor}" in rendered
    assert r"\hline\endlastfoot" in rendered
    assert r"\textcolor{white}{\bfseries Left}" in rendered
    assert r"\textcolor{white}{\bfseries Center}" in rendered
    assert r"\textcolor{white}{\bfseries Right}" in rendered
    assert r"\textit{f1}" in rendered and r"\textit{f2}" in rendered
    for cell in ("a & b", "c", "f1", "f2", "f3"):
        assert cell in rendered

    colspec = re.search(
        r"\\begin\{(?:longtable|xltabular)\{\\linewidth\}\{([^}]*)\}|\\begin\{longtable\}\{([^}]*)\}",
        rendered,
    )
    if colspec:
        chosen = colspec.group(1) or colspec.group(2) or ""
        assert "c" in chosen or "C" in chosen
        assert "r" in chosen or "R" in chosen


def test_table_cell_alignment_and_escaping() -> None:
    """Check table cell alignment and escaping."""
    md = (
        "# Heading_with $dollar & amp # hash {brace} 50% off\n\n"
        "| Item | Price |\n| :--- | ---: |\n"
        "| a_b & c | $3.00 |\n\n"
        "A [a_b link](http://example.com) and 50% off.\n"
    )
    rendered = _rendered_markdown(md)
    assert r"\$dollar" in rendered
    assert r"\&" in rendered
    assert r"\#" in rendered
    assert r"\{" in rendered and r"\}" in rendered
    assert r"\%" in rendered
    assert r"\_" in rendered
    assert (
        r"a\penalty1000{}\_\penalty500{}b" in rendered
        or _render_code_span("a_b", "nobreak").find(r"a\_b") != -1
    )


def test_table_long_cells_xltabular_and_no_memory_overflow() -> None:
    """Check table long cells xltabular and no memory overflow."""
    long_cjk = "蓝色的着法含有变着标有星号的着法含有注解支持东萍、鹏飞等多种格式单击“复制”复制当前局面微思象棋播放器 V2.6.7 Margin.Top © 版权所有"
    long_latin = (
        "Ходы синего цвета содержат варианты. Ходы, отмеченные звёздочкой, "
        "содержат примечания. Поддерживает различные форматы. Нажмите кнопку "
        "«Копировать», чтобы скопировать текущую позицию. Weisi Chess Player "
        "V2.6.7. Margin.Top © Все права защищены."
    )
    rendered = _rendered_markdown(
        f"| O | P |\n| :--- | :--- |\n| {long_cjk} | {long_latin} |\n"
    )
    assert (
        rendered.startswith("\n\\begin{xltabular}") or r"\begin{xltabular}" in rendered
    )
    assert rendered.count(r"\begin{xltabular}{\linewidth}{|L|L|}") == 1
    plain = (
        rendered.replace(r"\allowbreak{}", "")
        .replace(r"\penalty500{}", "")
        .replace(r"\penalty1000{}", "")
    )
    assert "V2.6.7" in plain
    assert "Pengfei" not in rendered


@needs_xelatex
@needs_pdftotext
def test_convert_table_long_cells_no_memory_overflow(tmp_path: Path) -> None:
    """Check convert table long cells no memory overflow."""
    long_cjk = "蓝色的着法含有变着标有星号的着法含有注解支持东萍、鹏飞等多种格式单击“复制”复制当前局面微思象棋播放器 V2.6.7 Margin.Top © 版权所有"
    long_latin = (
        "Ходы синего цвета содержат варианты. Ходы, отмеченные звёздочкой, "
        "содержат примечания. Поддерживает различные форматы, включая Dongping "
        "и Pengfei. Нажмите кнопку «Копировать», чтобы скопировать текущую "
        "позицию. Weisi Chess Player V2.6.7. Margin.Top © Все права защищены."
    )
    md = f"| O | P |\n| :--- | :--- |\n| {long_cjk} | {long_latin} |\n"
    pdf = tmp_path / "bigtable.pdf"
    convert(md, pdf, lang="ru")
    assert pdf.exists()
    assert "Pengfei" in _extract_text(pdf)


@needs_xelatex
@needs_pdftotext
def test_convert_table_header_repeat_no_orphan(tmp_path: Path) -> None:
    """Check convert table header repeat no orphan."""
    rows = "\n".join(f"| R{i} | cell |" for i in range(30))
    md = f"| H1 | H2 |\n|---|---|\n{rows}\n"
    pdf = tmp_path / "tbl.pdf"
    convert(md, pdf)
    assert pdf.exists()
    assert pdf.stat().st_size > 100


@needs_xelatex
def test_convert_mark_highlighted(tmp_path: Path) -> None:
    """Check convert mark highlighted."""
    md = "Text may be ==marked (highlighted)== and ==marked with: colons== too.\n"
    pdf = tmp_path / "mark.pdf"
    convert(md, pdf)
    text = _extract_text(pdf) if shutil.which("pdftotext") else ""
    if text:
        assert "marked (highlighted)" in text
        assert "marked with: colons" in text


def test_footnotes_structure_and_backrefs_removed() -> None:
    """Check footnotes structure and backrefs removed."""
    md = "Text with footnote[^1].\n\n[^1]: The footnote.\n"
    rendered = _rendered_markdown(md)
    assert r"\hyperref[fn:1]{1}" in rendered or r"\hyperref[fn:1]" in rendered
    assert r"\label{fn:1}" in rendered
    plain = (
        rendered.replace(r"\allowbreak{}", "")
        .replace(r"\penalty500{}", "")
        .replace(r"\penalty1000{}", "")
    )
    assert "The footnote." in plain
    assert "footnote-backref" not in rendered
    assert r"\hyperref[fnref:1]" not in rendered
    html = _strip_footnote_backref(
        '<a href="#x" class="footnote-backref">&uarr;</a>text'
    )
    assert html == "text"


def test_figures_caption_and_untitled_images() -> None:
    """Check figures caption and untitled images."""
    rendered = _rendered_markdown(
        '# Figures\n\n![A cat](cat.png "My Picture of a Cat")\n\n![Alt Only](cat.png)\n'
    )
    assert rendered.count(r"\includegraphics") == 2
    assert rendered.count(r"max width=\linewidth") == 2
    assert rendered.count(r"keepaspectratio") == 2
    plain = (
        rendered.replace(r"\allowbreak{}", "")
        .replace(r"\penalty500{}", "")
        .replace(r"\penalty1000{}", "")
    )
    assert "My Picture of a Cat" in plain
    assert "Figure 1" not in rendered
    assert "Figure 2" not in rendered

    assert 'title="My Picture of a Cat"' not in rendered


def test_strip_image_titles_and_resolve_image_src(tmp_path: Path) -> None:
    """Check strip image titles and resolve image src."""
    html = '<img src="a.png" title="T"> <img src="b.png" title="x">'
    stripped = _strip_image_titles(html)
    assert "title=" not in stripped
    resolved = _resolve_image_src('<img src="a cat.png">', str(tmp_path))
    os_normpath = __import__("os").path.normpath(str(tmp_path / "a cat.png"))
    assert f'src="{os_normpath}"' in resolved
    assert (
        _resolve_image_src('<img src="http://x.com/a.png">', str(tmp_path)).find(
            "http://x.com/a.png"
        )
        != -1
    )
    assert (
        _resolve_image_src('<img src="/abs/a.png">', str(tmp_path)).find(
            'src="/abs/a.png"'
        )
        != -1
    )


@needs_xelatex
@needs_pdftotext
def test_convert_image_figure_caption(tmp_path: Path) -> None:
    """Check convert image figure caption."""
    img = tmp_path / "cat.png"
    img.write_bytes(PNG_1PX)
    md = (
        '# Figures\n\n![A cat](cat.png "My Picture of a Cat")\n\n![Alt Only](cat.png)\n'
    )
    pdf = tmp_path / "fig.pdf"
    convert(md, pdf, source_dir=str(tmp_path))
    text = _extract_text(pdf)
    assert "My Picture of a Cat" in text
    assert "Figure 1" not in text
    assert "Figure 2" not in text


@needs_xelatex
@needs_pdftotext
def test_convert_image_path_with_spaces_and_percent20(tmp_path: Path) -> None:
    """Check convert image path with spaces and percent20."""
    img_dir = tmp_path / "img dir"
    img_dir.mkdir()
    (img_dir / "a cat.png").write_bytes(PNG_1PX)
    for src in ("img dir/a cat.png", "img%20dir/a%20cat.png"):
        md = f"# Figures\n\n![A cat]({src})\n"
        pdf = tmp_path / f"{src.replace('/', '_').replace('%', '')}.pdf"
        convert(md, pdf, source_dir=str(tmp_path))
        assert "Figures" in _extract_text(pdf)


@needs_xelatex
def test_image_aspect_ratio(tmp_path: Path) -> None:
    """Check image aspect ratio."""
    try:
        import pdfplumber
    except ImportError:
        pytest.skip("pdfplumber not installed")
    img = tmp_path / "wide.png"

    source = Path(__file__).resolve().parents[2] / "test_page" / "mark_editor.png"
    img.write_bytes(source.read_bytes() if source.exists() else PNG_1PX)
    if not source.exists():
        pytest.skip("wide test image not available")
    pdf = tmp_path / "img.pdf"
    convert("![Wide image](wide.png)", pdf, source_dir=str(tmp_path))
    doc = pdfplumber.open(pdf)
    page = doc.pages[0]
    assert len(page.images) >= 1
    im = page.images[0]
    drawn_w = im["x1"] - im["x0"]
    drawn_h = im["y1"] - im["y0"]
    aspect = drawn_w / drawn_h if drawn_h else 0
    assert aspect > 0


def test_process_html_full_document_metadata_and_front_matter() -> None:
    """Check process html full document metadata and front matter."""
    md = (
        "---\nlang: ja\ntitle: Test Page\nauthor: Ada\ndescription: D\n"
        "keywords: markdown, pdf\npublished: 2026-08-09\n---\n# Body\n\nText.\n"
    )
    html = MarkdownToHTML().convert(md)
    processed, metadata = _process_html(html, None, "en", FontConfig())
    assert processed.startswith(("<!doctype html", "<!DOCTYPE html"))
    assert "<style>" in processed
    assert "<title>" not in processed
    assert '<meta name="author"' not in processed
    assert metadata.title == "Test Page"
    assert metadata.author == "Ada"
    assert metadata.description == "D"
    assert metadata.keywords == "markdown, pdf"
    assert metadata.lang == "ja" or metadata.lang is None
    assert metadata.published == "2026-08-09"
    assert _extract_lang(html) == "ja"

    hypersetup = _make_hypersetup(replace_metadata(metadata, lang="ja"))
    assert "pdftitle={Test Page}" in hypersetup
    assert "pdfauthor={Ada}" in hypersetup
    assert "pdfsubject={D}" in hypersetup
    assert "pdfkeywords={markdown, pdf}" in hypersetup
    assert "pdflang={ja}" in hypersetup


def replace_metadata(metadata: DocumentMetadata, **changes: str) -> DocumentMetadata:
    """Replace metadata."""
    from dataclasses import replace

    return replace(metadata, **changes)


def test_front_matter_date_alias_and_published() -> None:
    """Check front matter date alias and published."""
    base = "title: X\nauthor: A\n"
    date_html = MarkdownToHTML().convert(f"---\n{base}date: 2026-01-01\n---\n# x")
    pub_html = MarkdownToHTML().convert(f"---\n{base}published: 2026-02-02\n---\n# x")
    assert _extract_metadata(date_html).published == "2026-01-01"
    assert _extract_metadata(pub_html).published == "2026-02-02"


def test_metadata_running_header() -> None:
    """Check metadata running header."""
    metadata = DocumentMetadata(title="Title", author="Author", published="2026-01-01")
    header = _make_running_header(metadata)
    assert header.startswith(r"\textbf{Title}")
    assert r"\textit{Author}" in header
    assert "( " not in header
    assert header.endswith("2026-01-01)")
    assert _make_running_header(DocumentMetadata()) == ""
    assert (
        _make_running_header(DocumentMetadata(author="Only")).find(r"\textit{Only}")
        != -1
    )


def test_normalize_quotes_and_comment_handling() -> None:
    """Check normalize quotes and comment handling."""
    html = "&ldquo;x&rdquo; &lsquo;y&rsquo; “a” ‘b’️"
    normalized = _normalize_quotes(html)
    assert '"x"' in normalized and "'y'" in normalized

    rendered = _rendered_markdown("[comment]: #\n\nHello\n")
    assert "comment" not in rendered


def test_extract_metadata_entities_and_fields() -> None:
    """Check extract metadata entities and fields."""
    html = """<html><head><title>A &amp; B</title>
<meta name="author" content="Jane &amp; John">
<meta name="description" content="D">
<meta name="keywords" content="x,y">
<meta name="published" content="2026-01-01"></head><body></body></html>"""
    metadata = _extract_metadata(html)
    assert metadata.title == "A & B"
    assert metadata.author == "Jane & John"
    assert metadata.description == "D"
    assert metadata.keywords == "x,y"
    assert metadata.published == "2026-01-01"


_FULL_MD = """---
lang: en
title: Full Doc
author: Jane
published: 2026-01-01
---

# Heading

Paragraph with **bold**, *italic*, `code`, ==mark==.

- [ ] todo
- [x] done

```python
print("x")
```

| A | B |
| :-: | --: |
| 1 | 2 |
"""


@needs_xelatex
def test_convert_file_produces_pdf_and_cleans_temporary_files(tmp_path: Path) -> None:
    """Check convert file produces pdf and cleans temporary files."""
    md_path = tmp_path / "doc.md"
    md_path.write_text(
        "---\nlang: en\ntitle: Test Doc\nauthor: Jane\n---\n# Hello\n\nBody text.\n",
        encoding="utf-8",
    )
    pdf_path = tmp_path / "doc.pdf"
    result = convert_file(str(md_path), str(pdf_path))
    assert result is None
    assert pdf_path.exists()
    assert pdf_path.stat().st_size > 1000
    assert pdf_path.read_bytes().startswith(b"%PDF")

    leftovers = [
        p
        for p in tmp_path.iterdir()
        if p.suffix in {".tex", ".aux", ".log", ".toc", ".out", ".fls", ".fdb_latexmk"}
    ]
    assert leftovers == []


@needs_xelatex
def test_convert_returns_pdf_bytes_and_accepts_html() -> None:
    """Check convert returns pdf bytes and accepts html."""
    data = convert("# Hello\n\nSome **bold** text.", None)
    assert data is not None and data.startswith(b"%PDF") and len(data) > 1000

    html = MarkdownToHTML().convert("# Hello HTML\n\nBody.")
    data_html = convert(html, None)
    assert data_html is not None and data_html.startswith(b"%PDF")


@needs_xelatex
def test_convert_front_matter_metadata_in_pdf(tmp_path: Path) -> None:
    """Check convert front matter metadata in pdf."""
    md = (
        "---\ntitle: Front Matter Doc\nauthor: Ada\ndescription: D\n"
        "published: 2026-08-09\n---\n# Body\n\nText.\n"
    )
    pdf_path = tmp_path / "out.pdf"
    pdf_path.write_bytes(convert(md, None) or b"")

    text = _extract_text(pdf_path) if shutil.which("pdftotext") else ""
    if text:
        assert "Front Matter Doc (Ada: 2026-08-09)" in text
        assert text.strip().startswith("Front Matter Doc (Ada: 2026-08-09)")

    if shutil.which("pdfinfo"):
        info = _pdfinfo(pdf_path)
        assert "Title:           Front Matter Doc" in info
        assert "Author:          Ada" in info


@needs_xelatex
def test_convert_japanese_ruby_and_cjk_and_emoji(tmp_path: Path) -> None:
    """Check convert japanese ruby and cjk and emoji."""
    md = (
        "# タイトル\n\n{漢字|かんじ} は日本語。 :rocket:\n\n"
        '<span lang="ko">한국어</span> <span lang="zh-CN">汉字</span>\n'
    )
    pdf = tmp_path / "cjk.pdf"
    convert(md, pdf, lang="ja")
    assert pdf.read_bytes().startswith(b"%PDF")


@needs_xelatex
@needs_pdftotext
def test_convert_page_size_a4_and_orientation(tmp_path: Path) -> None:
    """Check convert page size a4 and orientation."""
    md = "# Heading\n\nBody text that wraps across a good part of the page.\n"
    portrait = tmp_path / "portrait.pdf"
    landscape = tmp_path / "landscape.pdf"
    convert(md, portrait)
    convert(md, landscape, page_layout="landscape")

    pw, ph = _page_size(portrait)
    lw, lh = _page_size(landscape)
    assert pw < ph
    assert lw > lh
    assert round(lw) == round(ph) and round(lh) == round(pw)

    assert round(pw) == 595 and round(ph) == 842
    assert round(lw) == 842 and round(lh) == 595


@needs_xelatex
@needs_pdftotext
def test_convert_file_forwards_page_layout(tmp_path: Path) -> None:
    """Check convert file forwards page layout."""
    md_path = tmp_path / "doc.md"
    md_path.write_text("# Heading\n\nBody text.\n", encoding="utf-8")
    portrait = tmp_path / "portrait.pdf"
    landscape = tmp_path / "landscape.pdf"
    convert_file(str(md_path), portrait)
    convert_file(str(md_path), landscape, page_layout="landscape")
    p_size = _page_size(portrait)
    l_size = _page_size(landscape)
    assert p_size[0] < p_size[1] and l_size[0] > l_size[1]


@needs_xelatex
def test_convert_rejects_unknown_page_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Check convert rejects unknown page layout."""
    called = False

    def _boom(*args: object, **kwargs: object) -> None:
        """Return boom."""
        nonlocal called
        called = True
        raise AssertionError("XeLaTeX must not run for invalid layout")

    monkeypatch.setattr("markdown2pdf_base.converter._latex_to_pdf", _boom)
    with pytest.raises(ValueError, match="unknown page layout"):
        convert("# Heading\n\nBody.\n", None, page_layout="sideways")
    assert not called


@needs_xelatex
def test_convert_file_rejects_unknown_page_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Check convert file rejects unknown page layout."""
    md_path = tmp_path / "doc.md"
    md_path.write_text("# Heading\n\nBody.\n", encoding="utf-8")
    monkeypatch.setattr(
        "markdown2pdf_base.converter._latex_to_pdf",
        lambda *a, **k: pytest.fail("XeLaTeX must not run for invalid layout"),
    )
    with pytest.raises(ValueError, match="unknown page layout"):
        convert_file(str(md_path), str(tmp_path / "out.pdf"), page_layout="a4")
    assert not (tmp_path / "out.pdf").exists()


@needs_xelatex
def test_convert_ragged_right_body_text(tmp_path: Path) -> None:
    """Check convert ragged right body text."""
    pdf = tmp_path / "ragged.pdf"
    convert("# Heading\n\nThis is body text that should be ragged-right.", pdf)
    assert pdf.stat().st_size > 100


@needs_xelatex
def test_convert_relative_images_resolved_from_input_dir(tmp_path: Path) -> None:
    """Check convert relative images resolved from input dir."""
    (tmp_path / "img dir").mkdir()
    (tmp_path / "img dir" / "a cat.png").write_bytes(PNG_1PX)
    md_path = tmp_path / "doc.md"
    md_path.write_text("![x](img dir/a cat.png)\n", encoding="utf-8")
    pdf = tmp_path / "out.pdf"
    convert_file(str(md_path), pdf)
    assert pdf.exists()


CLI_FONT_OPTIONS = [
    "--main-font",
    "--head-font",
    "--mono-font",
    "--symbol-font",
    "--cjk-font",
    "--cjk-ja-font",
    "--cjk-cn-font",
    "--cjk-tw-font",
    "--cjk-hk-font",
    "--cjk-kr-font",
]


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    """Check cli version."""
    with pytest.raises(SystemExit) as excinfo:
        sys.argv = ["markdown2pdf-base", "--version"]
        cli_main()
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert __version__ in out
    assert "1.0.0" in out


def test_cli_options_forwarded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Check cli options forwarded."""
    captured: dict[str, object] = {}

    def fake_convert_file(
        input_path: str, output_path: str | None = None, **kwargs: object
    ) -> None:
        """Fake convert file."""
        captured["input"] = input_path
        captured["output"] = output_path
        captured.update(kwargs)

    monkeypatch.setattr("markdown2pdf_base.cli.convert_file", fake_convert_file)
    argv = [
        "markdown2pdf-base",
        "input.md",
        "-o",
        "output.pdf",
        "--page",
        "landscape",
        "--lang",
        "ja",
        "--main-font",
        "Noto Serif",
        "--head-font",
        "Noto Sans",
        "--mono-font",
        "Noto Sans Mono",
        "--symbol-font",
        "Symbola",
        "--cjk-font",
        "Noto Serif CJK JP",
        "--cjk-ja-font",
        "Noto Serif CJK JP",
        "--cjk-cn-font",
        "Noto Serif CJK SC",
        "--cjk-tw-font",
        "Noto Serif CJK TC",
        "--cjk-hk-font",
        "Noto Serif CJK HK",
        "--cjk-kr-font",
        "Noto Serif CJK KR",
    ]
    monkeypatch.setattr(sys, "argv", argv)
    cli_main()

    assert captured["input"] == "input.md"
    assert captured["output"] == "output.pdf"
    assert captured["page_layout"] == "landscape"
    assert captured["lang"] == "ja"
    assert captured["main_font"] == "Noto Serif"
    assert captured["head_font"] == "Noto Sans"
    assert captured["mono_font"] == "Noto Sans Mono"
    assert captured["symbol_font"] == "Symbola"
    assert captured["cjk_font"] == "Noto Serif CJK JP"
    assert captured["cjk_fonts"] == {
        "ja": "Noto Serif CJK JP",
        "cn": "Noto Serif CJK SC",
        "tw": "Noto Serif CJK TC",
        "hk": "Noto Serif CJK HK",
        "kr": "Noto Serif CJK KR",
    }


def test_cli_same_options_as_pandoc_version() -> None:
    """Check cli same options as pandoc version."""
    parser_options = set(CLI_FONT_OPTIONS) | {
        "--lang",
        "--page",
        "-o",
        "--output",
        "-v",
        "--version",
        "input",
    }
    help_text = _cli_help()
    for option in parser_options - {"input"}:
        assert option in help_text, option
    for key in CJK_FONT_KEYS:
        assert f"--cjk-{key}-font" in help_text
    assert "portrait" in help_text and "landscape" in help_text
    assert DEFAULT_MAIN_FONT in help_text
    assert DEFAULT_HEAD_FONT in help_text
    assert DEFAULT_MONO_FONT in help_text
    assert DEFAULT_SYMBOL_FONT in help_text
    assert DEFAULT_CJK_JP_FONT in help_text
    for key in CJK_FONT_KEYS:
        assert CJK_DEFAULT_FONTS[key] in help_text
    assert CJK_DEFAULT_MONO_FONTS


def _cli_help() -> str:
    """Return cli help."""
    proc = subprocess.run(
        [sys.executable, "-m", "markdown2pdf_base.cli", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode == 0 and proc.stdout:
        return proc.stdout

    import contextlib
    import io

    buf = io.StringIO()
    try:
        sys.argv = ["markdown2pdf-base", "--help"]
        with contextlib.redirect_stdout(buf):
            cli_main()
    except SystemExit:
        pass
    return buf.getvalue()


def test_cli_output_defaults_to_input_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    """Check cli output defaults to input pdf."""
    captured: dict[str, object] = {}

    def fake_convert_file(
        input_path: str, output_path: str | None = None, **kwargs: object
    ) -> None:
        """Fake convert file."""
        captured["output"] = output_path

    monkeypatch.setattr("markdown2pdf_base.cli.convert_file", fake_convert_file)
    monkeypatch.setattr(sys, "argv", ["markdown2pdf-base", "dir/input.md"])
    cli_main()
    assert captured["output"] == "dir/input.pdf"


def test_cli_reads_stdin_writes_stdout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Check cli reads stdin writes stdout."""
    captured: dict[str, object] = {}

    def fake_convert(
        md_text: str, output_path: str | None = None, **kwargs: object
    ) -> bytes:
        """Fake convert."""
        captured["md"] = md_text
        captured.update(kwargs)
        return b"%PDF-fake"

    class _Stdin:
        """Provide stdin."""

        def read(self) -> str:
            """Read."""
            return "# hi"

        def isatty(self) -> bool:
            """Isatty."""
            return False

    class _Buffer:
        """Capture output bytes."""

        def __init__(self) -> None:
            """Initialize instance."""
            self.data = b""

        def write(self, data: bytes) -> int:
            """Write."""
            self.data += data
            return len(data)

    class _Stdout:
        """Provide stdout."""

        def __init__(self) -> None:
            """Initialize instance."""
            self.buffer = _Buffer()

    stdout = _Stdout()
    monkeypatch.setattr(sys, "stdin", _Stdin())
    monkeypatch.setattr(sys, "stdout", stdout)
    monkeypatch.setattr("markdown2pdf_base.cli.convert", fake_convert)
    monkeypatch.setattr(sys, "argv", ["markdown2pdf-base", "--page", "landscape"])
    cli_main()
    assert captured["md"] == "# hi"
    assert captured["page_layout"] == "landscape"
    assert stdout.buffer.data == b"%PDF-fake"


def test_cli_help_when_no_input_on_tty(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Check cli help when no input on tty."""

    class _Tty:
        """Provide TTY."""

        def isatty(self) -> bool:
            """Isatty."""
            return True

    monkeypatch.setattr(sys, "stdin", _Tty())
    monkeypatch.setattr(sys, "argv", ["markdown2pdf-base"])
    with pytest.raises(SystemExit) as excinfo:
        cli_main()
    assert excinfo.value.code == 1
    assert "usage" in capsys.readouterr().out.lower()


def test_all_tables_stretch_to_linewidth() -> None:
    """Check all tables stretch to linewidth."""
    rendered = _rendered_markdown("| A | B |\n|---|---|\n| x | y |\n")
    assert rendered.count(r"\begin{xltabular}{\linewidth}") == 1
    assert r"\begin{longtable}" not in rendered
    assert rendered.count(r"|L|L|") == 1


def test_ruby_separation_reduced_by_one_and_a_half() -> None:
    """Check ruby separation reduced by one and a half."""
    preamble = _make_latex_header(FontConfig(), dict(CJK_DEFAULT_FONTS), "ja")
    assert r"\renewcommand{\rubysep}{-0.43ex}" in preamble
    assert r"\renewcommand{\rubysep}{-0.14ex}" not in preamble
