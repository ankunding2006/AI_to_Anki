# AI_to_Anki — AI 驱动的 Markdown 批量制卡、增量同步与遗忘重构闭环工具

将 **Gemini / NotebookLM / Claude / 本地 Agent** 产出的通用结构化 Markdown 复习卡片（原生 `$...$`/`$$...$$` LaTeX 公式、`==...==` / `{{c1::...}}` 填空、对比表格、本地截图 `![alt](./img.png)`，以及内嵌 `matplotlib` / `schemdraw` / `networkx` 绘图代码块），一键编译为 **AnkiDroid 移动端友好** 的精美卡片，支持 **AnkiConnect 原地增量同步（保留复习进度）**、**离线 `.apkg` 导出**，以及 **高遗忘难卡导出交回 AI 重构** 的完整闭环。

---

## 核心特性

- **通用 Agent Skill 规范**：内置 [.agents/skills/ai-anki-maker/](.agents/skills/ai-anki-maker/SKILL.md)（兼容 Gemini Skills 文件夹上传、Antigravity、Claude Code、Codex、Cursor），完全去学科化、不限卡片数量，支持 **章节建卡 / 增量补丁 / 难卡重构** 三种模式。
- **彻底解决 Markdown 制卡痛点**：
  - 自动解包手机端复制防丢格式的 4 反引号外壳，自动清洗 `[cite: N]` / `[span_N]` 引用脏标记；
  - 完整支持 **问答 (`basic`)**、**双向 (`basic_reverse`)** 与 **填空 (`cloze`)**（支持更符合直觉的 `==答案::提示==` 自动编号并续接 `{{cN::...}}`）；
  - **MathJax + Cloze 零破坏保护**：先隔离代码块、图片与公式再转 HTML；自动将 `$...$` / `$$...$$` 转为 Anki 原生 `\(...\)` / `\[...\]`，转义 `<>&`，并自动修复 Cloze 内嵌套 LaTeX `}}` 截断问题。
- **双轨图片与高清压缩**：
  - **本地截图嵌入**：直接支持 Markdown `![说明](./img.png)`，Pillow 自动限宽 1200px 并压为高清 WebP；
  - **AI 绘图渲染**：卡片内嵌自包含 ` ```python ` 块（`schemdraw` 电路图、`matplotlib` 曲线/莫尔圆、`networkx` 树/图/状态机），可对接云端沙箱渲染 300 DPI 原图后自动压为 ~10–35 KB WebP，配合 SHA-256 本地缓存。
- **Prettify 移动端响应式模板**：基于 `anki-prettify` 定制 `minimal` / `nord` / `dracula` 三套主题，支持窄屏公式与表格局部横滑、暗黑模式纯白图框、点击全屏灯箱与「解析/避坑」折叠块。
- **闭环同步与自建 Sync Server 模板**：
  - 支持 `python -m ai_anki sync` 原地增量更新并可选 `--trigger-anki-sync` 一键触发本地 Anki 云端同步；
  - 支持 `python -m ai_anki export-hard` 导出高遗忘 / `leech` 卡片交回 AI 重构；
  - 附带开箱即用的自托管官方 Anki 同步服务端 Docker 模板：[deploy/anki-sync/](deploy/anki-sync/README.md)。

---

## 工作流与目录结构

```text
[AI 制卡 (.agents/skills/ai-anki-maker/) · 任意学科]
  ├── Build Mode：学完一章产出新卡 → 存为 cards/ch01.md（不限张数）
  ├── Delta Mode：日常错题/新点只输出增量 → 追加至 cards/mistakes.md
  └── Refactor Mode：由 export-hard 导出高遗忘卡 → AI 诊断瘦身/配图重构
        │
        ▼
[python -m ai_anki sync cards/ --preview preview.html --fallback-apkg out.apkg]
  ├── 1. 清洗 4 反引号、[cite: N]、[span_N] 等脏标记
  ├── 2. 质检 (Linter)：检查重复 ID、未闭合公式、空字段、缺失图片、Cloze 完整性
  ├── 3. 保护与渲染：公式转 MathJax、填空防截断、本地截图 & 云端绘图压缩为 WebP
  └── 4. 增量写入本地 Anki（保留全部复习进度；可选 --trigger-anki-sync 自动云同步）
        │
        ▼
[电脑 Anki 桌面端] ◀──(官方 AnkiWeb 或 自建 deploy/anki-sync/)──▶ [手机 AnkiDroid]
        │
        └─▶ 遗忘 ≥3 次的顽固卡片 → [python -m ai_anki export-hard -o hard.md] → AI 重构
```

项目结构：
```text
AI_to_Anki/
├── .agents/skills/ai-anki-maker/  # 通用标准 Agent Skill（可直接上传 Gemini / 本地 Agent 加载）
│   ├── SKILL.md
│   ├── references/                # card-syntax.md / card-pedagogy.md / plot-constraints.md
│   └── examples/                  # golden-examples.md 黄金 Few-Shot 样例
├── ai_anki/                       # 核心编译器与同步工具包
│   ├── web/                       # 轻量级 Web Studio (ThreadingHTTPServer + Primer UI)
│   ├── cleaner.py / parser.py     # 模型脏标记清洗与容错 Markdown 解析
│   ├── renderer.py / media.py     # MathJax/Cloze/表格保护、本地截图 & WebP 高清压缩
│   ├── linter.py / preview.py     # 质量体检与单文件 HTML 交互预览
│   ├── plot_client.py             # 云端绘图沙箱客户端（SHA-256 缓存）
│   ├── templates.py               # 移动端优化版 Prettify Note Types
│   ├── state.py / anki_connect.py # AnkiConnect v6 增量同步与难卡导出
│   ├── apkg_exporter.py           # 基于 genanki 的确定性 GUID .apkg 打包器
│   ├── config.py / cli.py         # config.toml + .env + CLI 配置整合
├── cards/                         # 默认卡片章节目录（Web Studio 可写）
├── deploy/anki-sync/              # 自建官方 Anki Sync Server (Docker + Nginx 模板)
├── examples/                      # 示例卡片（sample_cards.md，只读受保护）
├── scripts/                       # Windows PowerShell 后台启停脚本 (start_ui_bg.ps1 / stop_ui.ps1)
├── tests/                         # 单元测试与端到端 Mock 验证
├── .env.example / config.example.toml  # 环境变量与本地配置模板
├── start_ui.bat / start_ui.sh     # Windows / macOS / Linux 一键启动脚本
├── pyproject.toml / requirements.txt
└── LICENSE
```

---

## 快速开始

### 1. 一键初始化与环境体检（推荐开发者 / 新装用户）

```bash
# 一键生成 cards/、config.toml 与 .env（不会覆盖已有配置；加 --with-starter 可生成入门卡片）
python -m ai_anki init --with-starter

# 运行环境体检（检查 Python、依赖、配置文件、AnkiConnect、云端绘图与局域网/Tailscale 访问地址）
python -m ai_anki doctor
```

如需手动安装与配置：
```bash
pip install -r requirements.txt
cp config.example.toml config.toml
cp .env.example .env
```

编辑 `config.toml`（或在环境变量 / `.env` 中设置 `AI_ANKI_PLOT_URL`、`AI_ANKI_PLOT_PASSWORD`）：
```toml
[plot]
url = "https://your-plot-server.example.com/plot"
image_format = "webp"
max_width = 1200

[anki]
anki_connect_url = "http://127.0.0.1:8765"
theme = "minimal"
trigger_anki_sync = true
```

### 2. Web Studio 一键启动（日常推荐使用）

内置跨平台一键启动脚本会自动检测虚拟环境（`.venv`）、创建 `cards/`、补充默认配置、安装缺失依赖并防端口冲突：

- **Windows（前台，推荐直接双击）**：双击 [start_ui.bat](start_ui.bat)（若端口已在运行则直接打开浏览器，不报端口冲突）。
- **Windows（后台常驻服务 / 一键停服）**：
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\scripts\start_ui_bg.ps1          # 后台启动并输出手机访问地址
  powershell -ExecutionPolicy Bypass -File .\scripts\start_ui_bg.ps1 -Restart # 重启后台服务
  powershell -ExecutionPolicy Bypass -File .\scripts\stop_ui.ps1              # 停止后台服务
  ```
- **macOS / Linux**：
  ```bash
  chmod +x start_ui.sh
  ./start_ui.sh
  ```
- **命令行直接启动**：
  ```bash
  python -m ai_anki ui --host 0.0.0.0 --port 18766 --open

  # 可选：启用 HTTPS（便于手机 / 局域网远程访问时开启浏览器原生一键剪贴板权限）
  python -m ai_anki ui --host 0.0.0.0 --port 18766 --ssl-cert cert.pem --ssl-key key.pem
  ```

- **本机访问**：`http://127.0.0.1:18766`
- **手机远程访问（Tailscale / 组网内网）**：服务启动时会自动探测并打印可用的 Tailscale / 局域网 IP（也可在 Web UI「设置」页直接查看），在手机浏览器打开即可。界面采用 Mobile-First 响应式布局（顶部紧凑导航、左侧 `100dvh` 滑出式文件抽屉、底部固定快捷操作栏及自定义无阻塞弹窗）：
  - **完整 `cards/` 章节管理（CRUD）**：支持在线**新建章节**、**编辑与 `Ctrl+S` 保存**、**重命名/移动**以及**删除章节**（并自动清理空子目录）；`examples/` 目录保持只读受保护，禁止跨目录路径访问。
  - **实时预览与双端工作流**：支持「粘贴」一键读取剪贴板（自动触发浏览器权限请求；在非 HTTPS 远程环境或拒绝权限时自动弹出降级粘贴框，支持**替换 / 追加到末尾**）、难卡 Markdown 兼容复制、MathJax 公式 & 云端绘图 WebP 压缩预览（带大图点击灯箱）、`Diff` 预演、一键同步 Anki（离线时自动生成兜底 `.apkg`）以及难卡导出 (`export-hard`)。

### 3. 常用 CLI 命令

```bash
# 1. 仅校验 Markdown 格式、公式平衡与本地图片路径
python -m ai_anki lint examples/sample_cards.md

# 2. 不调云端绘图，离线生成 .apkg 与本地 HTML 预览
python -m ai_anki build examples/sample_cards.md --no-plot -o output/sample.apkg --preview output/preview.html

# 3. 增量同步整个目录到本地 Anki，并触发云端同步（若未开 AnkiConnect 自动兜底导出 .apkg）
python -m ai_anki sync cards/ --trigger-anki-sync --preview output/preview.html --fallback-apkg output/fallback.apkg

# 4. 预演变更 / 清理 Markdown 中已删除的旧卡片
python -m ai_anki sync cards/ --dry-run
python -m ai_anki sync cards/ --prune

# 5. 导出高遗忘 / leech 难卡，交回 AI 重构
python -m ai_anki export-hard --min-lapses 3 -o output/hard_cards.md
```

---

## 电脑端与手机端配置

### A. 电脑端 Anki 安装 AnkiConnect
1. 打开 Anki 桌面端 → **工具 (Tools)** → **插件 (Add-ons)** → **获取插件 (Get Add-ons...)**。
2. 输入官方插件代码：**`2055492159`**，安装后重启 Anki。
3. 浏览器访问 `http://127.0.0.1:8765` 显示 `AnkiConnect v.6` 即就绪。

### B. 自建同步服务器（可选，替代官方 AnkiWeb）
参照 [deploy/anki-sync/README.md](deploy/anki-sync/README.md) 在自己的 VPS 一键起好 Docker 容器后：
- **Windows / macOS Anki**：工具 → 偏好设置 → 同步 → **自托管同步服务器** 填入 `https://your-anki-sync.example.com/anki-sync/` 并重启登录；
- **Android AnkiDroid**：设置 → 同步 → 开启 **自定义同步服务器**，填入同一地址与账号登录。

---

## Markdown 卡片语法速查

```markdown
# 牌组：科目名::章节名

## [short-id] 卡片标题（保持英文短 ID 不变即可原地增量更新）
- 类型: 套路(问答) | 标签: 重点, 错题

**问**：问题或题干触发信号？

**答**：核心推导或对照表（也支持本地截图 `![示意图](./fig1.png)`）。

**避坑**：常见陷阱或成立前提。

## [cloze-01] 填空题示例（支持 ==...== 与 {{c1::...}}）
- 类型: 公式(填空) | 标签: 公式

**填空**：满足 ==关键前提条件== 时，表达式为 ==$E = mc^2$::公式==。
```

- **支持卡型**：`问答`（`basic`）、`双向`（`basic_reverse`）、`填空`（`cloze`，出现 `==...==` 或 `{{c1::...}}` 时自动识别）。
- **在 Gemini / Agent 中使用 Skill**：直接将 [.agents/skills/ai-anki-maker/](.agents/skills/ai-anki-maker/SKILL.md) 整个文件夹上传至 Gemini Skill 页面或放入项目的 `.agents/skills/` 目录即可跨学科使用。

---

## 常见问题与远程剪贴板说明（FAQ）

1. **为什么远程 / 手机访问时点击「粘贴」不会弹出浏览器权限请求？**
   - 现代浏览器的安全策略（Secure Contexts）规定，只有 **HTTPS** 或本机回环地址（`http://127.0.0.1:18766`、`http://localhost:18766`）才允许网页调用 `navigator.clipboard.readText()` 并弹出剪贴板权限框；通过 `http://<局域网或 Tailscale IP>:18766` 或 `http://0.0.0.0:18766` 访问时，浏览器会直接隐藏剪贴板 API 且不弹出任何授权提示。
   - 此时点击「粘贴」会自动弹出**手动粘贴窗口**（支持长按 / `Ctrl+V` 粘贴并选择「替换编辑器」或「追加到末尾」），不会阻塞编辑工作流。

2. **如何在手机 / Tailscale 远程访问时启用原生一键粘贴（HTTPS）？**
   - **方案 A（Tailscale 推荐）**：在运行控制台的电脑执行 `tailscale serve --bg http://127.0.0.1:18766`，通过 Tailscale 自动签发的 `https://<节点名>.<tailnet>.ts.net` 地址访问即可获得受信任的 HTTPS 与完整剪贴板权限。
   - **方案 B（自带 TLS 证书）**：使用 `--ssl-cert` 与 `--ssl-key` 直接以 HTTPS 启动 Web Studio：
     ```bash
     python -m ai_anki ui --host 0.0.0.0 --port 18766 --ssl-cert cert.pem --ssl-key key.pem
     ```
   - **方案 C（内网 Chrome 临时调试）**：在桌面/Android Chrome 地址栏打开 `chrome://flags/#unsafely-treat-insecure-origin-as-secure`，将 `http://<你的内网或 Tailscale IP>:18766` 加入白名单并重启浏览器。

3. **本机 `http://127.0.0.1:18766` 仍提示剪贴板无权限怎么办？**
   - 若此前误点过拒绝，浏览器不会再弹窗。可打开控制台「设置」页查看「剪贴板一键粘贴状态」诊断结果，并在浏览器地址栏左侧站点设置图标中将「剪贴板」改为「允许」或「询问」，随后在弹窗内点击「重试自动读取」。

4. **遇到端口被占用或 AnkiConnect 离线怎么排查？**
   - 运行 `python -m ai_anki doctor` 检查本地环境、AnkiConnect 连通性与当前可用访问地址；
   - 若使用 Windows 后台脚本且更新后需要重启服务（例如切换 HTTPS 参数），运行：
     ```powershell
     powershell -ExecutionPolicy Bypass -File .\scripts\start_ui_bg.ps1 -Restart
     ```
   - 当电脑端 Anki 未开启时，Web Studio 与 CLI 仍会自动生成离线兜底 `.apkg` 供下载导入。

---

## 测试

```bash
python -m pytest -v
```

## License

[MIT](LICENSE)
