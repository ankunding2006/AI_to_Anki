# Cloud Plot Renderer Constraints (Flashcard-Adapted)

All ```python plotting blocks embedded in flashcards are executed by the remote plot-renderer sandbox, rendered at 300 DPI, and compressed to WebP for mobile AnkiDroid review.

## 1. Cloud Renderer Environment & Hard Boundaries (CRITICAL)

1. **Available libraries ONLY**: `matplotlib`, `numpy`, `scipy`, `sympy`, `schemdraw` (v0.19), `networkx`, and Python 3.11 standard library. **NEVER** import `pandas`, `seaborn`, `graphviz`, `cairo`, or other uninstalled packages.
2. **Auto-injected headless runtime**: `matplotlib.use('Agg')`, `schemdraw.use('matplotlib')`, Chinese CJK font (`Noto Sans CJK`), minus-sign fix (`axes.unicode_minus = False`), white text halo, bounded pixel overlap avoidance, and **300 DPI opaque white background** (`facecolor='white', transparent=False, bbox_inches='tight'`) are automatically injected by the server.
   - **DO NOT** override `plt.rcParams['font.sans-serif']` with Windows/macOS fonts (e.g., `SimHei`, `Microsoft YaHei`, `PingFang SC`) — they do not exist on Linux and will break Chinese labels.
   - **DO NOT** call `plt.savefig(...)`, `d.save(...)`, or switch to interactive/SVG backends.
3. **Sandbox & resource limits**: No internet access, read-only filesystem (no file I/O), 512 MB RAM, **8 s single-block / 15 s total timeout**. Keep arrays lightweight (`200–500` points) and avoid slow symbolic loops.
4. **Self-contained block rule**: Only ```python blocks containing `matplotlib`, `plt`, `schemdraw`, or `networkx` are executed as figures; other code blocks render as syntax-highlighted code. Make every plotting block **100% self-contained** (with all required `import`s and variables) because each flashcard is compiled and reviewed independently.
5. **KaTeX / LaTeX Hygiene**: Inside plot labels and prose, NEVER put math symbols like `\cdot` inside `\text{...}` — write `\text{kN}\cdot\text{m}` instead of `\text{kN\cdot m}`. Use `\dfrac{a}{b}` for crisp fractions on phone screens.

---

## 2. Flashcard Visual Trigger & Self-Contained Rules

1. **Self-Contained Card Principle (CRITICAL)**: Unlike live tutoring where an original uploaded screenshot sits above the reply, **a flashcard stands alone**. Never rely on implicit references to an external figure (`Node ①` without drawing the circuit/structure). Whenever topology, geometry, or spatial layout is needed to understand the question or answer, draw the minimal self-contained figure directly in the card.
2. **Cross-Disciplinary Visual Triggers**: Insert a plotting block whenever a figure genuinely boosts recall across **any discipline**:
   - **Circuits & Electronics**: DC/transient equivalent transformations ($t=0_-$, $t=0_+$, $t\to\infty$, Thevenin/Norton, $s$-domain, T-decoupled mutual inductance, two-port $\Pi$/$T$, small-signal AC), logic gates, Karnaugh maps, timing diagrams.
   - **Mechanics & Physics**: Free-body/shear/moment/torque diagrams ($F_S, M, T$), Mohr's circle, fields/potentials, phase trajectories, optics/wave interference.
   - **Math & Probability**: Function behavior, integration/feasible regions, tangent/asymptote geometry, PDF/CDF/hypothesis-test rejection regions, convergence intuition.
   - **CS, Control & Systems**: Trees, directed/weighted graphs, shortest-path/MST illustrations, finite-state machines (FSM), OS/network state transitions, Bode/root-locus/step-response curves.
3. **Complexity Safety Valve**: Avoid cluttered >3-mesh diagonal bridge diagrams or overly dense graphs (>12 nodes). Simplify to the canonical minimal example that isolates the memory point, or split multi-stage transformations across separate cards.
4. **Strict Sync & Optional Caption**: A bold caption above the plot block is optional (no forced `【图1】` numbering). Every node label, symbol, value, and reference direction in code MUST match the card text 1-to-1.

---

## 3. Mandatory `schemdraw` Constraints (Circuits, Analog & Digital Electronics)

1. **Renderer Entry/Exit (DO NOT ALTER)**
   - MUST open with the exact empty call: `with schemdraw.Drawing() as d:` (NO arguments).
   - MUST end with the exact empty call: `d.draw()` (NO arguments). Do NOT also call `plt.show()` in a `schemdraw` block.
2. **Visual Style & Mobile Portrait Aspect Ratio**
   - Immediately inside `with`: `d.config(unit=2.8, fontsize=13, lw=1.8)` (generous `unit=2.8` prevents horizontal neighbor labels from colliding).
   - ALWAYS use GB/IEC rectangular resistors: `elm.ResistorIEC()`. NEVER use American zigzag `elm.Resistor()`.
   - When two adjacent horizontal components have long labels, either alternate label placement (`loc='top'` / `loc='bottom'`) or insert a `0.5`-unit spacer `elm.Line()`.
   - Keep aspect ratio compact (roughly 16:9 to 4:3); avoid overly wide, flat layouts.
3. **Uniform Typography & LaTeX**
   - Wrap EVERY component value, unit, and variable in raw LaTeX math strings (`r'$2\Omega$'`, `r'$4\mathrm{V}$'`, `r'$2s$'`, `r'$2I_1(s)$'`). Use `\dfrac{a}{b}` for fractions.
4. **Current Arrows (Zero-Clipping Rule)**
   - NEVER use `elm.CurrentLabelInline` (it clips into rectangular resistors).
   - Draw a dedicated blank wire `w = d.add(elm.Line().right(1.4))` (or vertical equivalent) and attach a floating parallel arrow:
     `d += elm.CurrentLabel(top=False, length=0.75, ofst=0.18).at(w).label(r'$I_1(s)$', loc='bottom')` (adjust `top`/`loc` toward open whitespace).
5. **Whitespace, Geometry & Closure**
   - Pre-calculate geometry: parallel vertical branches MUST sum to the exact same total height. Close the bottom rail cleanly with `.tox(0)` and attach `elm.Ground()` at the reference node.
   - Leave `0.6–0.7` units of blank `elm.Line()` on horizontal sides and below every T-junction `elm.Dot()` before placing components.
   - Leave `0.5–0.6` units of blank wire above the bottom ground rail so vertical elements do not crowd the rail.
   - Label nodes with pure circled numbers only (`r'①'`, `r'②'`). NEVER merge node numbers with voltage variables (no `① U_1(s)`).
6. **Electrical Rigor (Exam-Grade)**
   - **No orphan controlled sources**: Any `SourceControlledV` / `SourceControlledI` MUST have its controlling current/voltage explicitly drawn with reference direction on the controlling branch.
   - **Strict polarity check**: Verify `+`/`-` orientation for independent sources, controlled sources, and $s$-domain initial-condition sources ($Li(0_-)$, $u_C(0_-)/s$). Use `.reverse()` whenever needed.
7. **Analog & Digital Electronics Elements**
   - Analog: `elm.Diode`, `elm.Zener`, `elm.LED`, `elm.BjtNpn`, `elm.BjtPnp`, `elm.NFet`, `elm.PFet`, `elm.Opamp`, `elm.Transformer`, `elm.Ic`.
   - Digital: `schemdraw.logic` (`And`, `Or`, `Not`, `Nand`, `Nor`, `Xor`, `logicparse`, `Kmap`, `TimingDiagram`).

---

## 4. Mandatory `matplotlib` & `networkx` Constraints (Math, CS Graphs, Waveforms, Mechanics & FSM)

1. **Mobile-Flashcard Compact Layout & Headroom**: Prefer compact aspect ratios such as `figsize=(6.2, 3.0)` for single plots (or `figsize=(6.2, 4.8)` only when a stacked 2-panel comparison is essential, e.g., shear $F_S(x)$ + moment $M(x)$ via `plt.subplots(2, 1, sharex=True, constrained_layout=True)`). Always add generous margin headroom (`ax.margins(x=0.10, y=0.22)` or explicit `ylim` with ±25% whitespace) and end with `plt.show()`.
2. **Zero-Overlap Annotations (CRITICAL)**:
   - NEVER place raw `ax.text(...)` directly on top of a sloped curve, shear line, circle arc, or dashed diameter.
   - ALWAYS use `ax.annotate(..., textcoords='offset points', xytext=(dx, dy), arrowprops=dict(arrowstyle='->', lw=1.1))` pointing cleanly into open whitespace (`ha`/`va` aligned away from the line).
   - **Mohr's Circle / Equal-Aspect Geometry**: Place point labels ($D_x, D_y, \sigma_1, \sigma_3$) **radially OUTSIDE the circle** (offset away from circle center $C$), place center $C$ slightly below the axis away from the dashed diameter, and place $\tau_{\max}$ on the **empty side** opposite the diagonal diameter.
   - Add subtle dashed grid (`ax.grid(True, linestyle='--', alpha=0.45)`), zero baseline (`ax.axhline(0, color='#334155', lw=1)`), and clear axis labels with units.
3. **Graphs, Trees & State-Transition Diagrams (`networkx`)**:
   - Always `import matplotlib.pyplot as plt` together with `import networkx as nx` and end with `plt.show()` so the renderer recognizes the block as a plot.
   - Use deterministic node positions (`pos = {...}` or fixed `seed`), large readable node circles (`node_size >= 850`), curved edges (`connectionstyle='arc3,rad=0.18'`) for bidirectional edges, explicit edge labels with `bbox=dict(boxstyle='round,pad=0.18', fc='white', ec='none', alpha=0.85)`, generous `ax.margins(0.18)`, and `ax.axis('off')`.
