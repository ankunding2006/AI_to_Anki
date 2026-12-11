````markdown
# 牌组：期末复习

## [phys-gauss-01] 高斯定理的表达式与对称性选择
- 类型: 公式(填空) | 标签: 大学物理, 静电场, 高频考点 | 牌组: 期末复习::大学物理

**填空**：静电场的高斯定理表达式为 ==$\oint_S \vec{E}\cdot\mathrm{d}\vec{S} = \dfrac{\sum q_{\text{内}}}{\varepsilon_0}$::高斯定理公式==；穿过任意闭合曲面的电通量仅与 ==闭合曲面内部包围的净电荷== 有关，而高斯面上各点的场强 $\vec{E}$ 由 ==空间所有电荷（内外电荷共同）::注意区别!== 决定。

**避坑**：只有当电荷分布具有**球对称、柱对称或面对称**时，才能利用高斯定理把 $E$ 提出积分号直接求解；否则定理依然成立但不能用来求 $\vec{E}$。

## [circuit-thevenin-01] 含受控源单口网络求戴维南等效电阻
- 类型: 图文(问答) | 标签: 电路分析, 戴维南, 第4章 | 牌组: 期末复习::电路分析

**问**：单口网络内部含有受控源时，如何求端口的戴维南等效电阻 $R_{eq}$？（设内部独立源已置零）

**答**：**禁止**直接串并联化简！必须采用**外加电源法（加压求流 / 加流求压）**：
1. 独立电压源置零 $\rightarrow$ **短路**；独立电流源置零 $\rightarrow$ **开路**；**受控源必须保留**；
2. 端口外加电压源 $U$，列写 KCL/KVL 求流入端口电流 $I$，则 $R_{eq} = \dfrac{U}{I}$。

```python
import schemdraw
import schemdraw.elements as elm

with schemdraw.Drawing() as d:
    d.config(unit=2.8, fontsize=13, lw=1.8)
    d += elm.SourceV().up().label(r'$U$', loc='top')
    w = d.add(elm.Line().right(1.4))
    d += elm.CurrentLabel(top=False, length=0.75, ofst=0.18).at(w).label(r'$I$', loc='bottom')
    d += elm.Dot()
    d.push()
    d += elm.ResistorIEC().down().label(r'$R_1$', loc='bottom')
    d += elm.Dot()
    d.pop()
    d += elm.Line().right(0.7)
    d += elm.ResistorIEC().right().label(r'$R_2$', loc='top')
    w2 = d.add(elm.Line().right(1.2))
    d += elm.CurrentLabel(top=True, length=0.65, ofst=0.16).at(w2).label(r'$I_x$', loc='top')
    d += elm.SourceControlledV().down().reverse().label(r'$2I_x$', loc='bottom')
    d += elm.Line().tox(0)
    d += elm.Ground()
d.draw()
```

**避坑**：外加电源法求出 $R_{eq}$ 可能为**负值**（含受控源正常现象），切勿误以为算错。

## [prob-dist-01] 常见连续型分布的密度曲线与数字特征对比
- 类型: 对比(问答) | 标签: 概率论, 分布, 必背 | 牌组: 期末复习::概率论

**问**：写出**指数分布** $E(\lambda)$ 与**正态分布** $N(\mu,\sigma^2)$ 的期望与方差，并说明指数分布的关键性质。

**答**：

| 分布 | 期望 $E(X)$ | 方差 $D(X)$ | 关键考点 |
| :--- | :--- | :--- | :--- |
| $X \sim E(\lambda)$ | $\dfrac{1}{\lambda}$ | $\dfrac{1}{\lambda^2}$ | 具有**无记忆性**：$P(X > s+t \mid X > s) = P(X > t)$ |
| $X \sim N(\mu,\sigma^2)$ | $\mu$ | $\sigma^2$ | 标准化：$Z = \dfrac{X-\mu}{\sigma} \sim N(0,1)$ |

```python
import numpy as np
import matplotlib.pyplot as plt

x = np.linspace(-4, 6, 400)
y_norm = (1 / np.sqrt(2 * np.pi)) * np.exp(-0.5 * x**2)
x_exp = np.linspace(0, 6, 300)
y_exp = 1.0 * np.exp(-1.0 * x_exp)

fig, ax = plt.subplots(figsize=(6.4, 3.2), constrained_layout=True)
ax.plot(x, y_norm, lw=2.0, label=r'标准正态 $N(0,1)$')
ax.plot(x_exp, y_exp, lw=2.0, linestyle='--', label=r'指数分布 $E(\lambda=1)$')
ax.annotate(r'峰值 $\dfrac{1}{\sqrt{2\pi}}\approx 0.399$', xy=(0, 0.399), xytext=(1.1, 0.55),
            arrowprops=dict(arrowstyle='->', lw=1.1))
ax.annotate(r'起点 $f(0)=\lambda=1$', xy=(0, 1.0), xytext=(1.5, 0.92),
            arrowprops=dict(arrowstyle='->', lw=1.1))
ax.grid(True, linestyle='--', alpha=0.45)
ax.axhline(0, color='#334155', lw=1)
ax.margins(x=0.06, y=0.18)
ax.set_xlabel('x')
ax.set_ylabel('f(x)')
ax.legend(loc='upper right')
plt.show()
```

**避坑**：题目常给 $\lambda$ 的倒数（“平均寿命 10 小时”），此时 $\lambda = \dfrac{1}{10}$，别直接把 $10$ 当 $\lambda$ 代入！

## [maogai-01] 实事求是思想路线确立标志（双向）
- 类型: 对比(双向) | 标签: 毛概, 思想路线 | 牌组: 期末复习::毛概

**问**：毛泽东思想活的灵魂中，**“实事求是”**在马克思主义中国化进程中的地位是什么？

**答**：**实事求是**是毛泽东思想的**精髓**，也是中国革命和建设事业不断取得胜利的根本思想保证。

**避坑**：注意区分：“群众路线”是党的根本工作路线；“独立自主”是中国革命和建设的基本立足点。
````
,Overwrite:true,Path: