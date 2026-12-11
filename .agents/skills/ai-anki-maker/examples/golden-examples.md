# Golden Few-Shot Examples (On-Demand Reference)

Consult these concise reference cards when you want to verify exact Markdown syntax, Cloze + LaTeX formatting, self-contained `schemdraw` / `networkx` plotting style, or `Refactor Mode` ID preservation.

---

## Example 1: Formula + Prerequisite (Cloze) + Contrast Table (Build Mode)

````markdown
# 牌组：通用示例::概率与算法

## [ex-bayes-01] 贝叶斯公式与前提条件
- 类型: 公式(填空) | 标签: 概率论, 条件概率

**填空**：设 $B_1, B_2, \dots, B_n$ 构成样本空间的 ==完备事件组（两两互斥且并集为全集）::核心前提== 且 $P(B_i) > 0$，则由结果 $A$ 反推原因 $B_i$ 的贝叶斯公式为：
==$$P(B_i \mid A) = \dfrac{P(B_i)P(A \mid B_i)}{\sum_{j=1}^{n} P(B_j)P(A \mid B_j)}$$::贝叶斯公式==

**避坑**：分母本质是全概率公式 $P(A)$；若事件组不互斥或未覆盖全部可能，公式直接失效。

## [ex-sp-01] Dijkstra vs Bellman-Ford 易混对比
- 类型: 对比(问答) | 标签: 算法, 最短路径

**问**：单源最短路径中，Dijkstra 与 Bellman-Ford 的核心边界区别是什么？

**答**：
| 维度 | Dijkstra | Bellman-Ford |
| :--- | :--- | :--- |
| **边权要求** | 必须**非负**（$w \ge 0$） | 允许**负权边** |
| **负权环检测** | 不支持 | **支持**（第 $V$ 轮仍可松弛） |
| **时间复杂度** | $O((V+E)\log V)$（堆优化） | $O(VE)$ |

**避坑**：只要存在负权边就可能打破 Dijkstra 的贪心锁定前提，切勿混用。
````

---

## Example 2: Self-Contained Circuit Diagram (`schemdraw` All-Rules Reference)

````markdown
# 牌组：通用示例::电路分析

## [ex-circ-01] 含受控源单口网络外加电源法求 $R_{eq}$
- 类型: 图文(问答) | 标签: 戴维南等效, 受控源

**问**：一无独立源单口网络，端口经 $2\Omega$ 串联电阻（流入电流 $I_1$）接节点 ①，节点 ① 对地并联 $4\Omega$ 电阻与向上流向 ① 的受控电流源 $0.5I_1$。外加测试电压源 $U$ 求 $R_{eq} = \dfrac{U}{I_1}$。

**答**：保留受控源并明确标出控制电流 $I_1$：

```python
import schemdraw
import schemdraw.elements as elm

with schemdraw.Drawing() as d:
    d.config(unit=2.8, fontsize=13, lw=1.8)
    d += elm.Line().up(0.6).at((0, 0))
    d += elm.SourceV().up(2.8).label(r'$U$', loc='left')
    d += elm.Line().up(0.6)
    d += elm.Line().right(0.7)
    w = d.add(elm.Line().right(1.4))
    d += elm.CurrentLabel(top=True, length=0.75, ofst=0.18).at(w).label(r'$I_1$', loc='top')
    d += elm.ResistorIEC().right(2.8).label(r'$2\Omega$', loc='top')
    d += elm.Line().right(0.7)
    n1 = d.add(elm.Dot().label(r'①', loc='top'))
    d += elm.Line().down(0.6).at(n1.center)
    d += elm.ResistorIEC().down(2.8).label(r'$4\Omega$', loc='left')
    d += elm.Line().down(0.6)
    b1 = d.add(elm.Dot())
    d += elm.Ground().at(b1.center)
    d += elm.Line().at(b1.center).right(2.8)
    d += elm.Line().up(0.6)
    d += elm.SourceControlledI().up(2.8).label(r'$0.5I_1$', loc='right')
    d += elm.Line().up(0.6)
    d += elm.Line().to(n1.center)
    d += elm.Line().at(b1.center).tox(0)
d.draw()
```

1. 节点 ① KCL：$I_{4\Omega} = I_1 + 0.5I_1 = 1.5I_1 \implies U_1 = 6I_1$；
2. 外回路 KVL：$U = 2I_1 + 6I_1 = 8I_1 \implies R_{eq} = \dfrac{U}{I_1} = 8\,\Omega$。

**避坑**：求含受控源 $R_{eq}$ 时绝不能去掉受控源（误删会错算为 $6\,\Omega$），且必须画出控制量 $I_1$。
````

---

## Example 3: Hard-Card Refactor Mode + Cross-Disciplinary `networkx` Diagram

> Input was an overloaded card `[ex-os-01]` (`lapses=5`) bundling two topics. Keep `[ex-os-01]` focused on one atomic fact and split the visual state machine into `[ex-os-01-b]`.

````markdown
# 牌组：通用示例::操作系统

## [ex-os-01] 阻塞态唤醒后的目标状态
- 类型: 概念(填空) | 标签: 进程状态, 重构

**填空**：进程因等待 I/O 进入阻塞态，当 I/O 完成后必须先转入 ==就绪态::等待 CPU 调度==，而**不能**直接进入 ==运行态==。

**避坑**：I/O 就绪不等于 CPU 空闲，必须回到就绪队列重新接受调度器分派。

## [ex-os-01-b] 进程核心三态转换关系图
- 类型: 图文(问答) | 标签: 进程状态, 图文

**问**：画出进程**就绪、运行、阻塞**三态之间的合法转换路径，并标出唯一双向转换。

**答**：仅**就绪 $\leftrightarrow$ 运行**为双向直连；阻塞态只能单向回到就绪态。

```python
import matplotlib.pyplot as plt
import networkx as nx

G = nx.DiGraph()
pos = {'就绪': (0.0, 0.8), '运行': (2.2, 0.8), '阻塞': (1.1, -0.45)}
G.add_edges_from([('就绪', '运行'), ('运行', '就绪'), ('运行', '阻塞'), ('阻塞', '就绪')])

fig, ax = plt.subplots(figsize=(6.2, 2.8))
nx.draw_networkx_nodes(G, pos, ax=ax, node_size=1300,
                       node_color=['#dbeafe', '#dcfce7', '#fee2e2'],
                       edgecolors='#1e293b', linewidths=1.8)
nx.draw_networkx_labels(G, pos, ax=ax, font_size=11, font_weight='bold')
nx.draw_networkx_edges(G, pos, ax=ax, edgelist=[('就绪', '运行'), ('运行', '就绪')],
                       edge_color='#2563eb', width=1.8, connectionstyle='arc3,rad=-0.24',
                       arrows=True, arrowsize=16, node_size=1300)
nx.draw_networkx_edges(G, pos, ax=ax, edgelist=[('运行', '阻塞')],
                       edge_color='#475569', width=1.8, arrows=True, arrowsize=16, node_size=1300)
nx.draw_networkx_edges(G, pos, ax=ax, edgelist=[('阻塞', '就绪')],
                       edge_color='#dc2626', width=2.2, style='dashed',
                       arrows=True, arrowsize=18, node_size=1300)
bbox = dict(boxstyle='round,pad=0.18', fc='white', ec='none', alpha=0.9)
nx.draw_networkx_edge_labels(G, pos, edge_labels={('就绪', '运行'): '调度', ('运行', '就绪'): '时间片到'},
                             ax=ax, font_size=9, font_color='#1d4ed8',
                             connectionstyle='arc3,rad=-0.24', bbox=bbox)
nx.draw_networkx_edge_labels(G, pos, edge_labels={('运行', '阻塞'): '等I/O', ('阻塞', '就绪'): 'I/O完成'},
                             ax=ax, font_size=9, bbox=bbox)
ax.set_xlim(-0.55, 2.75)
ax.set_ylim(-0.9, 1.45)
ax.axis('off')
plt.show()
```
````
