# Card Markdown Syntax Contract (`ai_anki` Compiler)

This file defines the exact Markdown schema parsed by `ai_anki`. Keeping to these conventions guarantees zero lint errors and clean rendering on Anki Desktop and AnkiDroid.

## 1. Document & Deck Headers
- Declare the default deck at the top (or switch decks mid-file anytime before a card):
  ```markdown
  # 牌组：科目名::章节名
  ```
- Multiple `# 牌组：...` headings in a single file cleanly switch the target deck for subsequent cards.

## 2. Card Header & Metadata Line
Every card starts with a level-2 heading `## `:
```markdown
## [short-ascii-id] Concise Card Title
- 类型: 分类(卡型) | 标签: 标签1, 标签2 | 牌组: 可选覆盖牌组
```
- **Card ID (`[short-ascii-id]`)**: Letters, digits, `_`, `.`, `-`, `:` (e.g., `[algo-dp-01]`, `[circ-rc-02]`). Must be unique across your synced decks.
- **Note Type (`卡型`)**:
  - `问答` (`basic`): One-way Front → Back card.
  - `双向` (`basic_reverse`): Generates both Front → Back and Back → Front cards.
  - `填空` (`cloze`): Cloze deletion card. **Auto-detected** whenever `==...==` or `{{c1::...}}` appears outside code blocks, so writing `(填空)` is helpful but optional.
- **Category (`分类`)**: Optional free-form semantic badge shown at the top-right of the card (e.g., `公式`, `套路`, `图文`, `对比`, `推导`, `错题`, `概念`, `机制`).
- **Tags (`标签`)**: Comma-separated; multi-word tags automatically normalize spaces to `_`.

## 3. Card Body Fields

### A. Q&A / Reversed Cards
```markdown
**问**：Clear prompt or problem trigger.

**答**：Concise answer, steps, table, or diagram.

**避坑**：Optional common trap, boundary condition, or memory hook (rendered in a collapsible callout).
```
*(Aliases accepted: `Q:` / `Front:` / `**正面**：`, `A:` / `Back:` / `**背面**：`, `---` separator; Extra callout aliases: `**解析**：`, `**提示**：`, `**注意**：`, `**备注**：`, `Extra:`.)*

### B. Cloze Cards
Prefer natural `==...==` or `==answer::hint==` syntax (the compiler auto-numbers `{{c1::...}}`, `{{c2::...}}` and protects nested LaTeX braces automatically):
```markdown
**填空**：Dijkstra 算法要求边权必须 ==非负::权值约束==，时间复杂度（二叉堆优化）为 ==$O((V+E)\log V)$==。

**避坑**：存在负权边时必须改用 Bellman-Ford 或 SPFA。
```
You may also write explicit `{{c1::...}}` / `{{c2::...}}` when testing multiple deletions together on the same card.

## 4. MathJax & Formatting Hygiene
- Inline math: `$...$`; Display math: `$$...$$` (the compiler converts them to `\(...\)` / `\[...\]` and escapes `<`, `>`, `&` safely).
- When combining Cloze with math, always put `==...==` **outside** `$...$` / `$$...$$` (e.g., `==$\lambda$==`), never inside `\dfrac{...}` (Anki inserts `<span class="cloze">` on the back side, which breaks MathJax inside braces).
- Prefer `\dfrac{a}{b}` over `\frac{a}{b}` for fractions so formulas stay legible on phone screens.
- Never put `\cdot` inside `\text{...}` (write `\text{kN}\cdot\text{m}`, not `\text{kN\cdot m}`).
- Markdown tables (`| ... |`) and fenced code blocks (` ```lang ... ``` `) are fully supported and automatically gain horizontal scrolling on narrow mobile screens.
- When embedding a Python plot block (` ```python ... ``` `), make it 100% self-contained and strictly obey [plot-constraints.md](plot-constraints.md).
