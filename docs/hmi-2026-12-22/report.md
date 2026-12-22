# EpicDeck 人机交互测试报告

- 日期：2026-12-22
- 设备：Steam Deck（SteamOS，Game Mode），IP 192.168.1.117，插件 **0.9.5-beta.19**
- 状态：Steam 大屏幕模式；**设备当前离线**（能连局域网，无法解析外网域名），因此库页显示"连不上 Epic 服务器"横幅 + 「重试」，封面图为缓存占位
- 方法：通过 CDP 向 Steam 的输入栈注入**真实按键事件**（`Input.dispatchKeyEvent`，与手柄映射后的路径一致），每一步用探针读取 `document.activeElement`、焦点环样式、裁剪与视口位置，逐条断言
- 执行：`python scripts/hmi_check.py --json trace.json` → **120 步 / 7 处断言失败**，全部收敛到 3 个 CSS 缺陷（见第 3 节）

---

## 1. 结论摘要

| 编号 | 问题 | 严重度 | 影响范围 | 根因一句话 |
|---|---|---|---|---|
| **D1** | 库页翻页箭头聚焦时**完全没有视觉变化** | P1 | 上一页 / 下一页 | 组件内联 `background` 压过 `.ed-pager.gpfocus` |
| **D2** | 主按钮（启动游戏 / 下载并安装）聚焦**没有焦点环**，文字反而变深色 | P1 | 详情页、首次运行、设置页 | `.ed-action[data-primary]` 与聚焦规则同权重且写在后面 |
| **D3** | 危险按钮（卸载 / 取消下载）聚焦几乎看不出来 | P2 | 详情页、下载页 | 同上，`.ed-action[data-danger]` 覆盖了聚焦样式 |

其余控件（封面、chip、普通按钮、开关、下拉、输入框、路径卡、信息条）的焦点环都正常，导航顺序和落点也都符合预期。

---

## 2. 焦点环专项

### 2.1 按控件类型的实测结果

| 控件 | 步数 | 有可见焦点环 | 表现形式 |
|---|---|---|---|
| 封面 `.ed-tile` | 17 | 17 | 放大 1.025 + 上移 3px + 蓝边 + 底色变亮 |
| 过滤/标签 chip `.ed-chip` | 32 | 32 | 蓝底 + 白字 + 2px 蓝阴影环 |
| 普通动作按钮 `.ed-action` | 10 | **6** | 蓝底 + 深色字 + 蓝边；**4 次失败见 D2/D3** |
| 翻页箭头 `.ed-pager` | 3 | **0** | **无任何变化，见 D1** |
| 路径卡片 `.ed-loc` | 11 | 11 | 蓝边 + 蓝底 + 蓝阴影 |
| 信息条 `.ed-info` | 9 | 9 | 蓝边 + 蓝底 + 蓝阴影 |
| 下拉 `.DialogButton` | 7 | 7 | 外部 2px 蓝 outline（offset 2） |
| 输入框 `.DialogInput` | 18 | 18 | 内嵌 2px 蓝框（`box-shadow: inset`） |
| 开关 `role=checkbox` | 9 | 9 | 2px 蓝 outline（offset 2） |
| 其它（顶栏 tab 等） | 13 | 13 | 同 chip / 同 outline |

**单环不变量**：120 步里每一步都只有 1 个"真正画出来"的焦点环，且都在当前聚焦元素上。
另有 8 次旧控件残留 `gpfocus` 类，但计算样式无任何绘制（不影响观感），记为观察项 O4。

### 2.2 裁剪与视口

- 网格第一行封面的放大/上移处于容器 `overflow: hidden` 内，仍有 2px 余量，**未被裁切**（截图 `img/library-focus-tile.png`）。
- 阴影/outline 的外扩在 chip、按钮上均未被祖先裁掉。
- 120 步里没有出现焦点在视口外的情况（`inView` 全为 true）。

---

## 3. 缺陷详情

### D1 · 翻页箭头聚焦不可见（P1）

**复现**：库页 → 焦点在顶栏时按 ↓（或从「全部」按 ← 环绕）落到 `> ` 箭头上，观察按钮。

**现象**：按钮外观与未聚焦时完全一致（`img/library-focus-pager.png` 是聚焦状态，`3 / 10` 两侧箭头没有任何高亮）。

**证据**（聚焦元素的计算样式）：

```
class = "ed-pager Panel Focusable gpfocus gpfocuswithin"
inline = "padding: 5px 10px; border-radius: 8px; background: rgba(255, 255, 255, 0.07); border: ..."
computed bg = rgba(255, 255, 255, 0.07)   ← 内联值
```

**根因**：`src/ui/primitives.tsx` 的 `Pager` 把底色写进了内联 `style`（`btn.background = "rgba(255,255,255,0.07)"`）。内联样式优先于 `src/components.tsx` 的 `.ed-pager.gpfocus { background: rgba(255,255,255,0.22) }`，而 `color` 本来就是 `#fff`，于是聚焦时没有任何可感知变化。

**建议修复**：二选一（都在 `components.tsx` / `primitives.tsx`）
1. Pager 内联样式去掉 `background` / `border`，交给 `.ed-pager` 规则统一管；
2. 或给 `.ed-pager.gpfocus` 增加不被内联 `background` 覆盖的属性：`box-shadow: 0 0 0 2px ${COLOR.accent};`（或 `outline`）。

**影响**：翻页是库页最高频操作之一，光标停在这里却看不见，容易误判成"按键没反应"。

---

### D2 · 主按钮聚焦没有焦点环，文字变深色（P1）

**复现**：库页选一张已安装卡片按 A 进入详情页 —— 首焦点就在「启动游戏」上；或按 → 回到「启动游戏」。

**现象**（对比截图 `img/detail-unfocus-primary.png` → `img/detail-focus-primary.png`）：
- 未聚焦：渐变紫蓝底 + 白字；
- 聚焦：渐变底不变、**文字变深色 `rgb(4,18,31)`**、边色透明，无任何环/描边。

**证据**：

```
聚焦时 computed: bg = rgba(0,0,0,0)（背景是 linear-gradient）,
                 color = rgb(4, 18, 31), box-shadow = rgba(0,0,0,.45) 0 8px 20px
未聚焦时：color = rgb(255,255,255)
```

**根因**：`src/components.tsx`
```css
.ed-action.gpfocus, .ed-action.ed-focus { background: ${COLOR.accent}; color:#04121f; box-shadow: ... }  /* 0,2,0 */
.ed-action[data-primary="true"]        { background: linear-gradient(...); border-color: transparent }   /* 0,2,0，写在后面 */
```
两条选择器权重相同，后者胜出 → 聚焦背景被渐变覆盖；只有 `color` 生效，于是变成"深色字"。

**额外问题**：`#04121f` 深色文字落在渐变上，对比度反而比未聚焦更差。

**建议修复**：把聚焦规则挪到 `[data-primary]` / `[data-danger]` 之后，或显式补一条
```css
.ed-action[data-primary="true"].gpfocus, .ed-action[data-primary="true"].ed-focus { ... }
```
至少加一个明确的环（例如 `box-shadow: 0 0 0 2px #fff, 0 8px 20px rgba(0,0,0,.45)`，并保持文字白色）。

---

### D3 · 危险按钮聚焦几乎无变化（P2）

**复现**：详情页按 → 两次到「卸载」；或下载页的取消按钮。

**现象**：背景 `rgba(255,92,92,.16)`、边框 `rgba(255,92,92,.5)`、文字 `#ffb3b3` 与未聚焦完全相同，仅多一层黑色投影（肉眼几乎不可见）。

**根因**：同 D2，`.ed-action[data-danger="true"]` 写在聚焦规则之后且权重相同。

**建议修复**：同 D2；危险按钮聚焦可叠加白色/亮色描边（红底上蓝色 ring 对比不足）。

---

## 4. 交互与导航行为（正常项）

### 4.1 顶栏
- 5 个 tab chip（返回/游戏库/下载/设置/刷新）横向移动、左右两端环绕正常，环跟手。
- 翻页/切 tab 的 L1/R1：通过 `__epicdeckTab()` / `__epicdeckBump()`（与手柄同一回调）验证——设置页切 tab 后焦点落到对应 chip；库页翻页后焦点落在新页封面上。

### 4.2 库页
- 过滤行、搜索框、排序、翻页同属**一行**；左右按 x 顺序移动，从最左「全部」继续按 ← 会环绕到最右的翻页箭头。
- 网格 15 张封面（5×3）：左右在本行内移动、行首尾环绕；上下整行切换；最后一行按 ↓ 无响应（边界，正常）；从第一行按 ↑ 回到工具栏同列最近控件。
- 过滤 chip 用 A 可激活（已安装 4 / 全部 150 切换正常）。
- **搜索框内 ← / → 不移动焦点**（按设计留给文本光标），↑ / ↓ 仍可离开 → 观察项 O1。

### 4.3 详情页
- A 打开后焦点在「启动游戏」；→ 依次「从 Steam 移除」→「卸载」→ 回到「启动游戏」（行内环绕）。
- 纵向：启动参数输入框 → 插帧开关 → 版本信息条（末行，↑ / ↓ 边界正常）。
- **B 返回**：回到库页并**把焦点放回原来那张封面**（实测 label 一致）。
- 插帧开关按 A 生效（配置 `lsfg` 写入），焦点不丢。

### 4.4 下载页
- 空态下「下载设置」按钮可聚焦；上下行切换正常。

### 4.5 设置页
- 从顶到底共 **21 个停靠点**，顺序与源码分组一致（账号 → Steam 集成 → 启动与兼容 → 下载 → 目录与语言 → 维护）。
- 开关按 A 生效（实测 `auto_add_to_steam` false → true → 还原 false），焦点保持。
- 输入框、下拉、开关、路径卡、按钮各自的焦点环清晰可辨。

---

## 5. 观察项（非缺陷，设计取舍）

| 编号 | 观察 | 说明 |
|---|---|---|
| O1 | 搜索框内左右键不响应 | 有意把 ←/→ 留给输入光标；↑/↓ 可离开。若希望"光标在空输入框按左即退出"，需判断 caret 位置，属于增强 |
| O2 | 原生控件（开关/下拉）的环是 2px 蓝 outline | 与自绘控件的"实底+阴影"风格不同，但都清晰 |
| O3 | 详情页末尾的 `app_name · 版本` 信息条可聚焦 | 有意设计（保证摇杆能滚到底部），带蓝边蓝底 |
| O4 | 8 次旧控件残留 `gpfocus` 类 | 无任何绘制，肉眼不可见；Steam 会给原生控件重新贴该类，我们的 `claimFocusRing` 会清但偶发滞后 |
| O5 | 边界按键无响应 | 网格最下一行 ↓、设置页最底 ↓、单按钮页面 ↓ 都停在原地，符合预期 |
| O6 | 离线错误横幅占一行 | 这是环境造成的，不属于界面问题 |

---

## 6. 覆盖缺口

| 未覆盖 | 原因 |
|---|---|
| QAM 侧栏面板 | 本轮只测了大屏页（side menu 需要物理 Steam 键或未暴露的入口） |
| 首次运行页 | 需要把 `first_run_done` 置 false 并重启插件，未在本轮操作 |
| 登录页 / 登出流程 | 会破坏登录态，未操作 |
| 真实手柄 L1/R1 | CDP 注入的是键盘事件，`PageUp` 不是大屏 L1/R1 的通道；用同一回调验证 |
| 屏幕键盘（OSK） | A 在输入框上会交给 Steam 处理，未再验证键盘输入 |
| 下载中界面 | 设备离线，无法发起下载 |

---

## 7. 复现与附件

```bash
python scripts/hmi_check.py --json trace.json     # 全量：120 步，7 处断言失败（= 3 个缺陷）
python scripts/hmi_walk.py library d d r r        # 手工走查某一页
```

- 轨迹数据：`trace.json`（每步的控件、类名、环是否绘制、是否裁剪）
- 截图：`img/`
  - `library-focus-tile.png` 封面焦点正常
  - `library-focus-pager.png` **D1**：翻页箭头聚焦无变化
  - `detail-focus-normal.png` 普通按钮焦点正常（蓝底）
  - `detail-unfocus-primary.png` / `detail-focus-primary.png` **D2**：主按钮聚焦前后对比
  - `settings-focus-toggle.png` 设置页开关焦点正常

> 注：`trace.json` 中的 `painted` 字段只统计"实际画出来"的环（outline / 蓝阴影 / 蓝边 / 底色 / transform），
> 与 CSS 类是否存在无关，因此能区分"有环但没画"与"环在别的元素上"。
