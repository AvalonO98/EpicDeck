# EpicDeck 人机交互测试报告

- 日期：2026-12-22
- 设备：Steam Deck（SteamOS，Game Mode），IP 192.168.1.117，插件 **0.9.5-beta.19**
- 状态：Steam 大屏幕模式；**设备当前离线**（能连局域网，无法解析外网域名），因此库页显示"连不上 Epic 服务器"横幅 + 「重试」，封面图为缓存占位
- 方法：通过 CDP 向 Steam 的输入栈注入**真实按键事件**（`Input.dispatchKeyEvent`，与手柄映射后的路径一致），每一步用探针读取 `document.activeElement`、焦点环样式、裁剪与视口位置，逐条断言
- 执行：`python scripts/hmi_check.py --json trace.json` → **120 步 / 7 处断言失败**，全部收敛到 3 个 CSS 缺陷（见第 3 节）
- 补充（2026-12-22 19:25，用户反馈）：**「游戏库页面，聚焦环移动到搜索框，移动不出来」**——实测确认为
  焦点陷阱，上一轮记为观察项 O1 的那一条**改判为缺陷 D4**（见 3.4）；其余结论不变
- 修复状态（2026-12-22 19:50，**0.9.5-beta.20**）：**D1–D4 全部修复并复测**；
  `hmi_check.py` 复跑 **138 步 / 0 失败**，`regression.py --device` 12/12。改法与验证数据见第 8 节

---

## 1. 结论摘要

| 编号 | 问题 | 严重度 | 影响范围 | 根因一句话 |
|---|---|---|---|---|
| **D1** | 库页翻页箭头聚焦时**完全没有视觉变化** | P1 | 上一页 / 下一页 | 组件内联 `background` 压过 `.ed-pager.gpfocus` |
| **D2** | 主按钮（启动游戏 / 下载并安装）聚焦**没有焦点环**，文字反而变深色 | P1 | 详情页、首次运行、设置页 | `.ed-action[data-primary]` 与聚焦规则同权重且写在后面 |
| **D3** | 危险按钮（卸载 / 取消下载）聚焦几乎看不出来 | P2 | 详情页、下载页 | 同上，`.ed-action[data-danger]` 覆盖了聚焦样式 |
| **D4** | 库页搜索框 **← / → 出不去**（水平焦点陷阱），↑ / ↓ 可离开 | P1 | 库页搜索框、设置页「自定义路径」输入框 | 输入框上的 ←/→ 被无条件 `return`，没判断光标是否已在边界 |

其余控件（封面、chip、普通按钮、开关、下拉、输入框、路径卡、信息条）的焦点环都正常，导航顺序和落点也都符合预期。
（输入框的**焦点环**本身是正常的；D4 是方向键的去向问题，不是画不出来。）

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

### D1 · 翻页箭头聚焦不可见（P1） · 已修复（beta.20）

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

### D2 · 主按钮聚焦没有焦点环，文字变深色（P1） · 已修复（beta.20）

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

### D3 · 危险按钮聚焦几乎无变化（P2） · 已修复（beta.20）

**复现**：详情页按 → 两次到「卸载」；或下载页的取消按钮。

**现象**：背景 `rgba(255,92,92,.16)`、边框 `rgba(255,92,92,.5)`、文字 `#ffb3b3` 与未聚焦完全相同，仅多一层黑色投影（肉眼几乎不可见）。

**根因**：同 D2，`.ed-action[data-danger="true"]` 写在聚焦规则之后且权重相同。

**建议修复**：同 D2；危险按钮聚焦可叠加白色/亮色描边（红底上蓝色 ring 对比不足）。

---

### D4 · 库页搜索框是水平焦点陷阱（P1） · 已修复（beta.20）

> 用户补充（2026-12-22 19:2x）：「游戏库页面，聚焦环移动到搜索框，移动不出来。」
> 上一轮把它记成观察项 O1（"左右留给文本光标"），实测后**改判为缺陷**。

**复现**：库页 → 顶栏按 ↓ 落到「全部」→ → 两步到搜索框（或从「字母 A → Z」按 ← 进入）→ 按 ← 或 →。

**现象**：焦点环停在搜索框上，← / → 都没有任何反应（光标不动、环也不走）。↑ / ↓ 可以离开
（↑ → 顶栏「设置」；↓ → 下方第一个控件，当前离线时是错误横幅的「重试」）。

**实测数据**（beta.19，键盘事件经 `vgp_ondirection`，与手柄映射后同一条路径）：

| 搜索框状态 | 按键 | 结果 |
|---|---|---|
| 空 | ← | 焦点仍在输入框（caret 0），`activeElement` 未变 |
| 空 | → | 同上 |
| `abc`，光标在末尾 (3) | → | 焦点仍在输入框，caret 仍为 3 |
| `abc`，光标在开头 (0) | ← | 焦点仍在输入框，caret 仍为 0 |
| `abc`，光标在中间 (2) | ← | caret 2 → 1（正常编辑，应保留） |
| 空 | ↑ | 离开到顶栏「设置」 |
| 空 | ↓ | 离开到下方控件（离线横幅「重试」） |

`__epicdeckDirLog` 显示按键确实到了我们的处理器（focus 是输入框的类名）：

```
{b: 11, focus: "UyZdvt4zZpI- D…", inside: true}   ← 左
{b: 12, focus: "UyZdvt4zZpI- D…", inside: true}   ← 右
```

绕过输入框判断（`__epicdeckNavRC(11/12)`）则能正常移动，说明几何模型本身没问题：

```
navRC(11) 从搜索框 → 未安装 137
navRC(12) 从搜索框 → 字母 A → Z
```

**根因**：`src/shell/FullScreenPage.tsx` 的 `onRootDirection`（约 551 行）：

```ts
if (focused0 && /^(INPUT|TEXTAREA|SELECT)$/.test(focused0.tagName)) {
  if (button === DIR_LEFT || button === DIR_RIGHT) return;
}
```

对所有 `INPUT / TEXTAREA / SELECT` 的左/右**无条件 `return`**，没有判断光标是否已经处在文本边界。
空输入框的光标 0 既是开头也是结尾，所以左右全被吞；有文字时，光标在开头按 ←、在末尾按 →
也被吞。事件没有被 `preventDefault`，Steam 的 TextField 收到后也只是原地不动。

**影响范围**：

- 库页搜索框：左右邻居（「未安装」chip / 排序按钮）都到不了；这是最常走的一行，用户第一反应
  就是按左右，体感是"卡在搜索框里"。
- 设置页「自定义路径」输入框：右边是「保存路径」按钮，同样出不去（实测 `navRC(12)` → 保存路径）。
- 设置页「首选 CDN」输入框、首次运行页「自定义路径」输入框：同行没有左右邻居，影响主要是手感不一致。
- 详情页「启动参数」输入框：同行没有邻居，无实际影响。

**建议修复**（待确认后再改）：把无条件 `return` 改成"只在光标不在边界时 return"：

```ts
// 只有"光标不在边界"才留给输入框；在边界（含空框）则走下面的几何导航。
if (focused0 && (focused0.tagName === "TEXTAREA" ||
    (focused0.tagName === "INPUT" && isTextLike(focused0)))) {
  if (button === DIR_LEFT || button === DIR_RIGHT) {
    const v = (focused0 as HTMLInputElement).value || "";
    const start = (focused0 as HTMLInputElement).selectionStart ?? 0;
    const end = (focused0 as HTMLInputElement).selectionEnd ?? 0;
    const atEdge = start === end && (button === DIR_LEFT ? start === 0 : end === v.length);
    if (!atEdge) return;      // 让 Steam 挪光标
  }
} else if (focused0 && focused0.tagName === "SELECT") {
  if (button === DIR_LEFT || button === DIR_RIGHT) return;   // 左右改选项
}
```

- 光标在边界 → 不 return，继续走 `moveFocusRowCol`；移动成功时末尾本来就有 `preventDefault`
  + `stopPropagation`，Steam 不会同时挪光标。
- 边界方向没有邻居（详情页启动参数框）→ `moved = false` → 按键被吞、原地不动，与其它边界一致。
- 选中一段文本（`start !== end`）→ 仍交给 Steam 折叠选区，不抢。
- 空框：`start === end === 0` 且 `v.length === 0` → 左右都能立刻离开。
- `SELECT` 保持放行（左右改选项）。

**改动量**：`FullScreenPage.tsx` 约 10 行；`scripts/hmi_check.py` 加三条断言（空框 ←/→ 离开、
文字中间光标不离开、光标在末尾 → 离开）；改完重跑 HMI。

**风险**：只影响输入框上的 ←/→，且仅在光标位于边界时接管；其它方向与其它控件不经过这段。
需实机复测四点：空框左右退出、文字中间左右移光标、详情页启动参数框左右仍原地、
设置页可从输入框右移到「保存路径」。

---

## 4. 交互与导航行为（正常项）

### 4.1 顶栏
- 5 个 tab chip（返回/游戏库/下载/设置/刷新）横向移动、左右两端环绕正常，环跟手。
- 翻页/切 tab 的 L1/R1：通过 `__epicdeckTab()` / `__epicdeckBump()`（与手柄同一回调）验证——设置页切 tab 后焦点落到对应 chip；库页翻页后焦点落在新页封面上。

### 4.2 库页
- 过滤行、搜索框、排序、翻页同属**一行**；左右按 x 顺序移动，从最左「全部」继续按 ← 会环绕到最右的翻页箭头。
- 网格 15 张封面（5×3）：左右在本行内移动、行首尾环绕；上下整行切换；最后一行按 ↓ 无响应（边界，正常）；从第一行按 ↑ 回到工具栏同列最近控件。
- 过滤 chip 用 A 可激活（已安装 4 / 全部 150 切换正常）。
- **搜索框内 ← / → 出不去**（原记为观察项 O1；用户反馈后实测改判为缺陷 **D4**，见 3.4）。
  ↑ / ↓ 可离开；光标在文字中间时左右移光标正常。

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
| O1 | ~~搜索框内左右键不响应~~ → **已改判为缺陷 D4** | 19:25 用户反馈"聚焦环移动到搜索框，移动不出来"；按 caret 边界判断即可修复，见 3.4/D4 |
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

# D4 复现（库页搜索框）
python scripts/hmi_walk.py library d r r r       # 顶栏↓ → 全部 → 已安装 → 未安装 → 搜索框
python scripts/hmi_walk.py library l             # ← 停在搜索框（预期：未安装）
python scripts/hmi_walk.py library r             # → 停在搜索框（预期：字母 A → Z）
python scripts/hmi_walk.py library u             # ↑ 离开到「设置」；↓ 离开到下方控件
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

---

## 8. 修复记录（0.9.5-beta.20，2026-12-22 19:40–19:50）

| 缺陷 | 改动位置 | 改法 |
|---|---|---|
| D1 | `src/ui/primitives.tsx` `Pager`、`src/components.tsx` | `background`/`border` 从内联 style 移到 `.ed-pager` 基础规则；`.ed-pager.gpfocus/.ed-focus` 改为实心蓝底 + 深色图标 + `0 0 0 2px rgba(74,163,255,.55)` |
| D2 | `src/components.tsx` | 新增 `.ed-action[data-primary="true"].gpfocus/.ed-focus`：渐变提亮 + 白字 + `0 0 0 2px #fff, 0 0 0 4px rgba(74,163,255,.85)` |
| D3 | `src/components.tsx` | 新增 `.ed-action[data-danger="true"].gpfocus/.ed-focus`：红底提亮 + 白字 + 蓝边 + 蓝色外环 |
| D4 | `src/shell/FullScreenPage.tsx` `onRootDirection` | 文本输入框的 ←/→ 仅在 caret 处于边界（含空框）时才走几何导航；选区未折叠 / caret 在中间仍交给 Steam；SELECT 与非文本 input 照旧放行 |

### 8.1 修复后实测

| 检查 | 结果 |
|---|---|
| 翻页箭头聚焦 | bg `rgb(74,163,255)`、图标 `rgb(4,18,31)`、shadow `0 0 0 2px rgba(74,163,255,.55)`；截图 `img/fixed-library-pager.png` |
| 主按钮聚焦 | 渐变 `#5aa2ff→#8b7dff`、白字、白内环 + 蓝外环；截图 `img/fixed-detail-primary.png` |
| 危险按钮聚焦 | bg `rgba(255,92,92,.32)`、白字、蓝边框 + 蓝色外环；截图 `img/fixed-detail-danger.png` |
| 空搜索框 ← / → | 分别到「未安装 137」/「字母 A → Z」 |
| 搜索框 `abc`，caret 在 2 按 ← | 焦点留在输入框（caret 1），Steam 正常移光标 |
| 搜索框 `abc`，caret 在 0 按 ← / 在 3 按 → | 离开到「未安装」/「字母 A → Z」 |
| 详情页「启动参数」框 ← / → | 原地不动（同行无邻居，边界吞键） |
| 设置页「自定义路径」框（caret 在末尾）按 → | 落到「保存路径」 |
| `hmi_check.py` 全量 | **138 步 / 0 失败**（含 I.search 段 9 步断言） |
| `regression.py --device` | 12/12 |

### 8.2 测试工具顺带修的

- `hmi_check.py` 开跑前先 `cdp_wake.py` 唤屏（屏保期间注入的按键全部无效，会跑出 199 步空记录）。
- 裁剪判定在 0.28s 采样到滚动收尾时偶发误报（首轮 1 次；手工与复跑均不裁剪），现在见到
  `clipped` 会 0.25s 后复采一次，持续裁剪才算失败。
- `D.filter` 改为按名称找筛选 chip：D4 修好后工具栏左右能正常穿过搜索框，原先"按两次左键
  到 chip"的假设会让 A 落在排序下拉上并打开菜单。

修复后的原始轨迹存为 `trace-fixed.json`（修复前是 `trace.json`）。

