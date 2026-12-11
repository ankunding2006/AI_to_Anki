"""Tests for cleaner and fault-tolerant Markdown parser."""

from ai_anki.cleaner import clean_markdown_text, clean_python_code_markers, unwrap_outer_markdown_fences
from ai_anki.models import CardType
from ai_anki.parser import parse_markdown


def test_unwrap_single_and_multi_outer_fences():
    raw = "````markdown\n# 牌组：测试\n\n## [c1] 标题\n**问**：Q\n**答**：A\n````"
    assert unwrap_outer_markdown_fences(raw) == "# 牌组：测试\n\n## [c1] 标题\n**问**：Q\n**答**：A"

    multi = (
        "[cite: 1]\n````markdown\n## [a1] 一\n**问**：1\n**答**：2\n````[cite: 2]\n\n"
        "````markdown\n## [a2] 二\n**问**：3\n**答**：4\n````"
    )
    unwrapped = unwrap_outer_markdown_fences(multi)
    assert "[cite:" not in unwrapped
    assert "## [a1]" in unwrapped and "## [a2]" in unwrapped


def test_clean_python_preserves_slices():
    code = "arr = [1, 2, 3]\nx = arr[1:2]  # 说明 [cite: 1, 2]\ntitle = '测试 [span_0](start_span)文本[span_0](end_span)'\n"
    cleaned = clean_python_code_markers(code)
    assert "arr[1:2]" in cleaned
    assert "[cite:" not in cleaned
    assert "[span_0]" not in cleaned


def test_parse_all_card_variants():
    md = clean_markdown_text(
        """````markdown
# 牌组：期末复习::测试

## [k1] 问答标准写法
- 类型: 套路(问答) | 标签: 第一章, 高频

**问**：题目内容 $x^2$
**答**：解答内容
**避坑**：注意正负号

## [k2] 双向卡写法
- 类型: 对比(双向) | 标签: 毛概

**问**：实事求是地位？
**答**：精髓

## [k3] 自动识别填空卡
- 标签: 概率论 | 牌组: 期末复习::概率论

**填空**：泊松分布期望为 ==$\\lambda$::期望==，方差为 ==$\\lambda$==。
**解析**：均等于参数本身。

## 无ID简化问答
第一行提问
---
第二行答案

## 标题即正面
直接把正文作为背面答案。
````"""
    )
    cards = parse_markdown(md)
    assert len(cards) == 5

    c1, c2, c3, c4, c5 = cards
    assert c1.card_id == "k1"
    assert c1.card_type == CardType.BASIC
    assert c1.category == "套路"
    assert c1.deck == "期末复习::测试"
    assert "第一章" in c1.tags and "高频" in c1.tags
    assert "题目内容" in c1.front_md
    assert "解答内容" in c1.back_md
    assert "**避坑**：注意正负号" in c1.extra_md

    assert c2.card_id == "k2"
    assert c2.card_type == CardType.BASIC_REVERSE
    assert c2.category == "对比"

    assert c3.card_id == "k3"
    assert c3.card_type == CardType.CLOZE
    assert c3.deck == "期末复习::概率论"
    assert "==$\\lambda$::期望==" in c3.front_md
    assert "**解析**：均等于参数本身。" in c3.extra_md

    assert c4.card_id.startswith("auto-")
    assert c4.id_explicit is False
    assert c4.front_md == "第一行提问"
    assert c4.back_md == "第二行答案"

    assert c5.front_md == "标题即正面"
    assert c5.back_md == "直接把正文作为背面答案。"


def test_h2_inside_python_fence_not_split():
    md = """# 牌组：电路
## [c1] 含井号注释的卡片
**问**：看图
**答**：
```python
import matplotlib.pyplot as plt
## 这是代码注释里的两个井号，不应该切分卡片
plt.plot([0, 1], [0, 1])
plt.show()
```
"""
    cards = parse_markdown(md)
    assert len(cards) == 1
    assert "## 这是代码注释" in cards[0].back_md


def test_multiple_h1_deck_switches_in_single_file():
    md = """# 牌组：期末复习::大学物理
## [p1] 物理卡
**问**：Q1
**答**：A1

# 牌组：期末复习::电路分析
## [c1] 电路卡
**问**：Q2
**答**：A2
"""
    cards = parse_markdown(md)
    assert len(cards) == 2
    assert cards[0].deck == "期末复习::大学物理"
    assert cards[1].deck == "期末复习::电路分析"
    assert "# 牌组：" not in cards[0].back_md


def test_trailing_card_divider_stripped():
    md = """# 牌组：金融
## [f1] 卡1
**问**：Q1
**答**：A1
**避坑**：注意1

---

## [f2] 卡2
**问**：Q2
**答**：A2
"""
    cards = parse_markdown(md)
    assert len(cards) == 2
    assert cards[0].extra_md == "**避坑**：注意1"


