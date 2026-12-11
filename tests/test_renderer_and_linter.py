"""Tests for MathJax + Cloze + Markdown rendering and linter."""

from pathlib import Path

from ai_anki.linter import lint_cards
from ai_anki.models import CardSpec, CardType, MediaAsset
from ai_anki.parser import parse_markdown
from ai_anki.renderer import render_card, render_fragment


def test_mathjax_escaping_and_cloze_braces():
    frag = r"满足 ==$\dfrac{a}{\vec{b}}$::关键公式== 时，有 $x < y & z > 0$，价格 $100 元。"
    out = render_fragment(frag, card_id="t1")
    # Inline math converted to \(...\) and <, >, & escaped
    assert r"\(\dfrac{a}{\vec{b} }\)" in out or r"\(\dfrac{a}{\vec{b}}\)" in out
    assert r"\(x &lt; y &amp; z &gt; 0\)" in out
    # Currency $100 untouched
    assert "$100" in out
    # Cloze numbering converted cleanly
    assert "{{c1::" in out


def test_cloze_nested_braces_do_not_collide():
    # Direct {{c1::...}} with trailing }} from LaTeX
    frag = r"公式为 {{c1::$\frac{1}{2}$}} 和 {{c2::$\vec{E}$}}"
    out = render_fragment(frag, card_id="t2")
    assert r"{{c1::\(\frac{1}{2}\)}}" in out
    assert r"{{c2::\(\vec{E}\)}}" in out

    # What if math itself ends with `}` inside raw cloze (e.g. without $...$ or inside hint)?
    frag2 = r"结果 {{c1::\vec{E}}} 结束"
    out2 = render_fragment(frag2, card_id="t2b")
    assert "{{c1::\\vec{E} }}" in out2
    # Even raw brace gets handled safely or wait: let's test highlight syntax with nested braces:
    frag3 = r"结果 ==\frac{1}{2}== 与 ==$\mathbf{A}$=="
    out3 = render_fragment(frag3, card_id="t3")
    assert "{{c1::\\frac{1}{2} }}" in out3
    assert "{{c2::\\(\\mathbf{A}\\)}}" in out3


def test_display_math_and_table_and_code_isolation():
    md = r"""
| 符号 | 含义 |
| :--- | :--- |
| $I_1$ | 电流 |

$$R_{eq} = \dfrac{U}{I}$$

```python
a = "$not_math$"
print(1 < 2)
```
"""
    out = render_fragment(md, card_id="t4")
    assert '<div class="ai-table-wrap"><table>' in out
    assert '<div class="ai-math-block">\\[R_{eq} = \\dfrac{U}{I}\\]</div>' in out
    assert '<pre class="ai-code"><code class="language-python">' in out
    assert "$not_math$" in out
    assert "1 &lt; 2" in out


def test_table_immediately_after_prose_and_math_cloze_preview(tmp_path: Path):
    from ai_anki.preview import _render_cloze_preview

    md = """**答**：
| A | B |
| :--- | :--- |
| 1 | 2 |"""
    out = render_fragment(md, card_id="tbl1")
    assert '<div class="ai-table-wrap"><table>' in out

    # Cloze inside \[...\] should NOT inject <span> into MathJax in preview HTML
    rendered_math_cloze = render_fragment(r"$$P \le ==\dfrac{\sigma^2}{\varepsilon^2}==$$", card_id="mc1")
    prev_out = _render_cloze_preview(rendered_math_cloze)
    assert "<span" not in prev_out
    assert r"\boxed{" in prev_out

    # Cloze wrapping $...$ should render cleanly as <span class="cloze">[c1: \(...\) (提示)]</span>
    rendered_outer_cloze = render_fragment(r"公式 ==$\oint_S \vec{E}$::高斯== 别把 $10$ 当参数", card_id="mc2")
    assert r"\(10\)" in rendered_outer_cloze
    prev_outer = _render_cloze_preview(rendered_outer_cloze)
    assert '<span class="cloze"' in prev_outer
    assert "{{c1::" not in prev_outer



def test_plot_callback_replaces_plot_block(tmp_path: Path):
    fake_img = tmp_path / "demo.webp"
    fake_img.write_bytes(b"WEBP")

    def fake_cb(code: str, cid: str, idx: int):
        return [MediaAsset(filename="demo.webp", path=fake_img)]

    spec = CardSpec(
        card_id="plot1",
        title="图卡",
        deck="D",
        card_type=CardType.BASIC,
        front_md="看图",
        back_md="```python\nimport matplotlib.pyplot as plt\nplt.plot([1,2])\nplt.show()\n```",
    )
    rendered = render_card(spec, plot_cb=fake_cb)
    assert '<div class="ai-plot"><img src="demo.webp"' in rendered.front_html + rendered.back_html
    assert len(rendered.media) == 1


def test_linter_catches_errors_and_warnings():
    md = """# 牌组：测试
## [dup1] 卡片一
**问**：未闭合公式 $x + 1
**答**：内容

## [dup1] 重复ID且缺背面
**问**：仅有正面

## [c_empty] 空填空卡
- 类型: 填空
**填空**：没有挖空标记的文本
"""
    cards = parse_markdown(md)
    issues = lint_cards(cards)
    messages = [i.format() for i in issues]
    assert any("Duplicate card_id 'dup1'" in m for m in messages)
    assert any("Card back is empty" in m for m in messages)
    assert any("Unbalanced '$'" in m for m in messages)
    assert any("neither {{c1::...}} nor ==...==" in m for m in messages)
