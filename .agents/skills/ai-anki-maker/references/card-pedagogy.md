# Universal Flashcard Pedagogy & Refactoring Guide

Choose card formats based on **how the learner will be tested and how memory fails**, regardless of subject domain.

## 1. Six High-Retention Card Patterns

1. **Concept / Formula + Prerequisite (`概念` / `公式`)**
   - Never ask for a bare formula or definition in isolation if it carries strict applicability conditions.
   - Pair the core expression/rule with **when it holds**, **variable meanings**, or **boundary cases** (often ideal as a 2-step `填空` card).
2. **Problem Trigger / Pattern Recognition (`套路`)**
   - Front: Describe the **problem signal, symptom, or structural cue** seen in an exam/real task.
   - Back: State the **immediate first move** and core workflow. Trains exam-room reflexes rather than passive recognition.
3. **Visual / Structural Anchor (`图文`)**
   - Whenever spatial layout, topology, curves, trees/graphs, state machines, or geometry clarify a rule better than prose, embed a concise self-contained ` ```python ` figure (see [plot-constraints.md](plot-constraints.md)).
4. **Confusable Pair Contrast (`对比`)**
   - Group 2–4 frequently confused items side-by-side in a compact Markdown table, or use `填空` to test the exact distinguishing property.
5. **Derivation / Logic Pivot (`推导`)**
   - Do not memorize 10 lines of routine algebra. Test **only the non-obvious substitution, theorem, or turning point** that bridges step A to step B.
6. **Mistake / Trap Replay (`错题`)**
   - Front: Present the exact trap setup that triggers the wrong intuition.
   - Back: State the right conclusion; put the **why-people-fail / 避坑口诀** in `**避坑**：`.

---

## 2. Hard-Card Refactoring Matrix (`Refactor Mode`)

When repairing cards with high lapses (`export-hard`), diagnose the failure mode and apply the matching fix while **keeping the original `[card-id]`**:

| Failure Symptom | Likely Root Cause | Refactoring Action |
| :--- | :--- | :--- |
| Long paragraph back (>5 lines) | Cognitive overload; grading ambiguity | Trim to <=3 bullets or split secondary details into a new `[id-b]` card |
| Abstract definition fails recall | No concrete mental anchor | Add a vivid example, counterexample, or compact diagram |
| Confused with sibling concept | Interfering memory traces | Convert into a side-by-side `对比` table or highlight the sole differentiator |
| Recalls formula, fails exam problem | Missing cue → action link | Rewrite Front as the problem trigger (`何时用 / 见到什么特征用`) |
| Multiple unrelated blanks | Cloze over-fragmentation | Group tightly coupled blanks under `{{c1::...}}` or separate into distinct cards |
