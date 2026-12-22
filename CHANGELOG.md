# Changelog

本项目的所有重要变更都会记录在此文件中。

格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.0.0/)，
版本号规则（本项目自定义，`0.x.y` 阶段不代表语义化版本）：

- **小版本 `0.8.x`** —— 修 bug、性能优化、文案与细节打磨；
- **中版本 `0.9.0`** —— 新增功能；
- **大版本 `1.0.0`** —— 正式发布版，功能稳定后由用户确认再升。

任何版本都要等用户确认后才打 tag 发版。

发版时同步更新 [README.md](./README.md)：任何会改变对外的行为、数据位置、
安装/卸载语义、架构、callable 清单的改动，都要落到 README 对应章节
（尤其是「当前版本」一行、`数据放在哪`、`架构`、`常见问题`）。

## [0.9.6] - 2026-12-22（未发布；当前测试包 0.9.6-beta.1）

### 修复

- **「添加到 Steam」改为先注册、封面后台补**：`_add_to_steam` 写完快捷方式后会
  `await _apply_artwork()` 顺序下载 4 张封面（单张超时 25 s）。Epic CDN 慢的时候，
  按钮停在「正在添加…」要等封面全部下完——12-22 21:09 的日志里，登录成功后隔了
  **49 秒**才写出第一批封面（21:09:33 → 21:09:55），期间界面没有任何反馈。
  现在封面下载放进后台任务 `_apply_artwork_background`：快捷方式写入后立刻返回，
  封面到了再 `set_icons`（之前显示内置 `icon.png`）。批量导入
  `sync_installed_to_steam` 也因此不再被逐张下载拖慢。
  冒烟新增两条断言（`_add_to_steam` 不等 `_apply_artwork`、后台任务仍会完成）。

## [0.9.5] - 2026-12-22

### 批次 1：下载链路（审计 3.1–3.5 / 2.5）

按《EpicDeck-独立审计-2026-11-10.md》批次 1（下载链路）修复。

### 修复

- **下载中 `state="progress"`（P0，审计 3.1）**：`_classify_activity` 把 `Progress:` 行
  映射成 `"progress"`，而前端 `isActive()` 不认识这个值 —— 下载页整行被过滤、封面角标消失、
  详情页退回「下载并安装」、QAM 徽标归零。后端改为 `"downloading"`，前端
  `ACTIVE_STATES` 集合保留 `"progress"` 兜底，避免旧后端/新状态再让 UI 失明。
- **取消/暂停后幽灵下载（审计 3.2）**：`_live_progress.pop()` 挪进
  `_install_streaming` 的 `finally`，任务被 cancel 时也会清理。
- **「取消并删除」删不掉半成品目录（审计 3.3）**：`installed.json` 只在安装完成后才有
  `install_path`，下载中被 `_clear_partial_download` 拿到空值就跳过了 rmtree，却照删
  `.resume`。现在用 `install_targets` 兜底候选（须含 `.egstore`，仍过
  `_safe_install_target` 三条件）；**一个目录都没删掉时不再删 `.resume`**。
- **清理下载缓存漏判外部下载（审计 3.4）**：活动集合并入 `_external_pids` /
  `_install_procs` / `_live_progress` 的活动状态。
- **外部下载时能起第二个 legendary（审计 3.5）**：`install()` 增加继承下载守卫。
- **`_pausing` 残留（审计 3.8）**：`install()` 入口 `discard`。
- **暂停显示 0%（审计 2.5）**：后端记录 `_last_percent`，暂停/取消/出错事件带上真实百分比；
  前端 `pause` 保留原进度。
- **取消删目录的三处真机坑（0.9.5-beta.1 实机追加）**：
  1. `legendary 0.21.1` 的**已完成安装也没有** `.egstore` / `__install__`，
     `_safe_install_target` 的标记条件让这条删除路径根本走不到 → 改为
     `require_marker=False`（仅取消路径，且仍要求"legendary 记录里没有 version"，
     即下载从未完成）；
  2. legendary 用**标题**命名目录（`DREDGEmKMzx`），`<base>/<app_name>` 猜不中，
     `installed.json` 在下载中可能还没有记录 → 尾随日志捕获
     `Install path: …` 存进 `install_paths`（持久化，重载后仍可用）；
  3. legendary 会 fork 下载 worker，只 `proc.terminate()` 父进程时 worker 继续写，
     会把刚删掉的目录重新建出来（实测残留 758 MB）→ 子进程改为
     `start_new_session=True`，取消/收尾一律 `killpg` 整组；`rmtree` 失败重试一次
     并写警告，不再 `ignore_errors` 静默。

### 批次 2：焦点与导航（审计第 1 章）

- **容器不再能成为锚点（P0，审计 1.2）**：点一下封面之间的空隙，浏览器把焦点交给
  `.ed-surface` 本身，`settleFocus` 原第 3 分支无条件接受 → 锚点变容器 →
  `usable()` 一律 false、`currentFocused()` 返回 null，方向键被吞却没反应，整个界面
  失联（点两下空白必现）。现在 `settleFocus` 开头拦截非叶子节点：保持原锚点并
  按回去，没有锚点就落页面第一个控件；`currentFocused` 的兜底也从 `null` 改成
  "第一个可聚焦控件"。
- **L1/R1 翻页后落焦（P0，审计 1.3）**：翻页只调 `bumper()`、不落焦，而网格以页码为
  key 整块重建，被聚焦的封面随旧页卸载 → 焦点掉 body。新增 `flipPageAndFocus()`，
  L1/R1 与"网格左右到头"共用：按当前列在新页落焦。
- **边界不再"传送到另一端"（P1，审计 1.4）**：`bumper` 改为返回"是否真的换页"，
  第一页按左 / 末页按右保持原位。
- **切标签光标跟随（P1，审计 1.5）**：`data-ed-focus-action` 早已没有任何写入方
  （"聚焦即切页" 0.9.3 删掉了），`tabOffset` 的查询永远落空。给 chip 加
  `data-ed-tab` 用它定位，并删掉死掉的 `focusActions` 注册表与 `runFocusAction`。
- **复检不再抢用户的输入（P2，审计 1.9）**：`reverifyFocus` 只在焦点"丢了"
  （body / 页面外）时拉回，不再把用户主动移到的位置抢回去；帧数 12 → 4。
- **设置页落焦（P1，审计 1.7）**：从顶栏 chip 进入设置时，旧守卫把"当前焦点是 chip"
  当成"用户已经在页面里"，直接 return，既不滚顶也不落焦。现在顶栏 chip 不算。
- **下载设置落焦（P2，审计 1.14）**：滚到"下载"分组后把光标也放过去。
- **输入框上下键（P2，审计 1.10）**：左右仍放行给输入框移光标，上下由我们接管
  （以前整个放行，Steam 按 DOM 顺序把光标甩到翻页键）。
- **禁用控件移出焦点序列（P1，审计 1.6）**：翻页箭头到头、`ActionButton disabled`
  改为 `tabIndex=-1` + `aria-disabled`，`CANDIDATE_SELECTOR` 排除
  `[aria-disabled="true"]`，光标不再停在"按了没反应"的死键上。
- **A 键只接管自己的控件（P2，审计 1.11）**：白名单
  `.ed-chip/.ed-tile/.ed-action/.ed-pager/.ed-loc`，Steam 的 Dropdown/ToggleField/
  ButtonItem 交回 Steam 的激活路径；防抖 250ms → 120ms，连按两下不再被吞。
- **「返回」语义统一（P3，审计 1.12）**：顶栏"返回"改成与 B 一致——有详情先关详情，
  没有才退出插件。


### 批次 3：数据与安全（审计第 2、3 章）

- **启动鉴权超时不再清库缓存（P1，审计 2.1）**：`authStatus` 15 秒没回来会被当成
  "未登录"，`clearLibraryCache()` 把 localStorage 里的整库快照删掉并显示"请登录"，
  后端恢复也不会自动回来。现在 `withTimeout` 的回退值带 `__timeout` 标记，超时只报
  "账号状态读取超时，请刷新"，缓存保留、`bootPromise` 置空允许重试。
- **标题补丁形状（审计 3.7）**：后端 `library_patch` 发的是 `{app: "中文名"}`，
  前端按 `patch[app].title` 读，于是**所有标题补丁都被静默丢弃**（只有重载才变中文）。
  三处 emit 改成 `{app: {"title": ...}}`。
- **封面元数据失败不再永久固化（审计 3.9）**：以前异常时把 `_image_cache` 写成 `{}`，
  之后所有封面/图标请求都跳过，而「补齐封面」还报"已是最新"。现在失败保持 `None`、
  10 分钟后重试；`refresh_artwork` 在拿不到元数据时返回 `ok:false` + 明确错误。
- **手机登录异常兜底（审计 3.10）**：`login_with_code` 抛非 `LegendaryError`（写
  `user.json` 失败）时任务直接结束，状态永远停在 `finishing`、前端一直转圈。补 try/except。
- **删除三处 `CERT_NONE` 回退（审计 3.11）**：`protondb` / `title_sources` /
  `update_check` 在证书校验失败时会**关闭校验**，与 `SECURITY.md` 的承诺相反
  （MITM 可伪造"最新版本"/标题）。现在一律 fail closed，交给 handshake 失败。
- **`shortcuts.vdf` 并发写（审计 3.6）**：事件循环与线程池都会做
  "load→改→save"，共用固定临时文件，8 线程并发只剩 1 条。加模块级 `RLock` +
  `_serialized` 装饰器包住五个写入口，临时文件改 `tempfile.mkstemp` 唯一名。
- **"未安装"徽章数字（审计 2.2）**：改为排除 `non_installable`，与点开后的列表一致。
- **启动参数不再被丢弃（审计 2.4）**：900ms 防抖内按 B / 切标签会丢掉输入；离开详情页时
  补一次 fire-and-forget 保存。
- **刷新可重入（审计 2.6）**：`refreshing` 期间忽略重复点击，避免并发全量请求。

### 批次 4：打磨与工程（0.9.5-beta.4）

离线可验的部分全部改完，`regression.py` 12/12、`smoke_backend.py` 96/96、`tsc --noEmit` 干净。
**这批尚未部署到设备**（真机仍在 beta.3 上跑），验收清单见 HANDOFF 7.29。

- **焦点环其实从来没显示过（审计 1.13）**：CSS 选的是 `.ed-tile-focused`，代码加的类名是
  `ed-focus`，两条规则一条都没命中。改成 `.ed-tile.ed-focus`；`claimFocusRing` 仍清掉
  `gpfocus`（不清会同时高亮两张瓦片）。
- **上下不互逆（审计 1.8，最小改动）**：从工具栏进入网格时记 `gridEntryRef`，网格里按"上"
  优先回来源控件；不重构行列模型。
- **排序 collator（审计 2.8）**：英文界面用 `en`，中文用 `zh-Hans-CN`（原来固定中文，英文名
  在 en 界面里按拼音排）。
- **`steammenu` 死链（审计 2.9）**：删掉 `src/steammenu.tsx` 与 `fullscreen.tsx` 里的
  `setSteamMenuEntryEnabled` 调用。
- **i18n 小问题（审计 2.10）**：补 `Legendary {0}{1}` 英文条目、删重复键、
  `INSTALL_FILTER_ORDER` 的过时注释。
- **退出码 90 会让游戏启动两次（审计 3.12）**：启动脚本原来用
  `[ "$EPICDECK_RC" -eq 90 ] || exit` 判断"要不要回退到 `legendary launch`"，
  **游戏自己以 90 退出时就会被再启动一次**。改为 shim 真正拉起游戏进程后写 marker 文件
  （`launch-<app>.started`），脚本每次启动前先 `rm -f` 再从 marker 判断；`_fallback` 走
  `execv` 前也写 marker，exec 失败则撤回。
- **死代码（审计 3.14）**：删掉 `steam.find_game/remove_game`、`Legendary.install/launch`、
  `store.activeDownloads`。
- **手机页与后端的授权码规则不一致（审计 3.14）**：`localauth.extract_code` 收
  16–64 位字母数字，`main.extract_authorization_code` 只认 32 位 hex —— 手机上看到
  "已发送"，下一步却报"没有识别到授权码"。两边统一成 32 位 hex，并加断言锁死一致。
- **CI 一定会挂（审计 5.1）**：`pnpm install --frozen-lockfile` + `cache: pnpm`，而仓库里
  没有 `pnpm-lock.yaml`。改为 `--no-frozen-lockfile` 并去掉 pnpm 缓存；等 lockfile 提交后
  再改回来。
- **`tsc --noEmit` 7 条错（审计 5.2）**：`skipLibCheck` 让 `@decky/api` 对 `react-router`
  的引用不再致命；`react-icons/fa` 本地安装缺 `.d.ts`，用 `tsconfig.paths` 指到
  `src/types/react-icons-fa.d.ts`（只声明实际用到的 14 个图标）。顺带抓到一个**真 bug**：
  `fullscreen.tsx` 用了 `DIR_UP` 却没 import，网格内按上/下会抛 `ReferenceError`
  （rollup 不做类型检查，所以上一版带着它构建成功了）。
- **回归盲区（审计 5.3）**：i18n 覆盖从"只看 `t("…")` 字面量"改成"**任何中文字面量都必须
  有英文条目**"（白名单：TABS 标签 + 语言自称），label map 检查也不再跳过 `TABS`。
- **回归跨平台（审计 5.4）**：`regression.py` 支持 `--tmpdir` / `PYTHONPYCACHEPREFIX`，
  默认把 `.pyc` 放到系统临时目录；`rollup build` 不再走 `npx`（Windows 上是 shell shim），
  直接调 `node node_modules/rollup/dist/bin/rollup`。
- **CDP 文档（审计 5.8）**：`CONTRIBUTING.md` 补四个脚本的用法和三条硬规矩
  （不要注入 Escape、不要 `.focus()` 造状态、先确认屏保没亮）。

### 设置页按"上/下"会跳过整块内容（待发 0.9.5-beta.5）

- **吸顶顶栏被并进了内容行**：`moveFocusRowCol` 按"垂直中心"把候选控件聚成行，而顶栏
  （`data-ed-level="header"`）是吸顶的、屏幕 Y 恒定，于是任何滚动经过该高度的内容行都会
  和它并成同一行（设备上实测：「插件设置」那一行与顶栏芯片同属 `cy≈62~64` 的"一行"）。
  行索引因此随滚动位置漂移，"下一行"会整块跳过 —— 从设置页顶部按"下"，17 次按键就走完了
  2646px 的整页，中间十几个控件从没拿到过焦点。
  改为：候选按 `closest('[data-ed-level="header"]')` 拆成 pinned / flowing 两组各自聚类，
  顶栏永远排在内容行之前；顶栏按"下"时取**顶栏底边以下**的第一行（不能直接取
  `rows[contentStart]`，那一行可能正滚在顶栏背后，跳过去会突然向上翻滚）；左右只在本组内走。
  修后同一页面 24 步走到版本行，上/下对称、无死点。
- **新增调试入口 `window.__epicdeckNavRC()`**：走 `onRootDirection` 里那条真实路径
  （`moveFocusRowCol`）。原来的 `__epicdeckNav()` 走几何版 `moveFocus`，流式布局下**不是**
  用户按键执行的那条代码，用它验收会得出错误结论。

### 批次 5：原生控件看不见焦点（0.9.5-beta.5）

- **设置页的开关 / 下拉 / 输入框聚焦时没有焦点环**。`claimFocusRing` 会给焦点元素加
  `ed-focus`，但 CSS 只给 `.ed-chip/.ed-tile/.ed-action/.ed-row/.ed-info/.ed-loc/.ed-pager`
  写了样式 —— Steam 原生控件（哈希类名）拿到了类却一条规则都匹配不上，于是"光标落到
  开关上等于消失"。
  补两层：① 给非自有控件加统一的外描边（`outline: 2px #4aa3ff`，不参与布局）；
  ② **同样的环再挂一份到 `:focus`**——实测 `ed-focus` 会被 Steam 的焦点管理抹掉
  （`hasEdFocus=false` 而元素仍是 `document.activeElement`），只靠类会时有时无。
- **路径输入框改成内嵌环**：它的外壳是 `overflow:hidden`（`padding: 0 4px 0 40px`），
  外扩 2px 的描边会被裁掉，等于没画；改成 `inset 0 0 0 2px`。
- 顺带修掉一个观感问题：聚焦下拉时 Steam 会把整个按钮刷成白底黑字，现在保持深色 + 蓝环。
- `cdp_shot.py` 支持裁剪放大：`cdp_shot.py out.png "大屏幕" x,y,w,h,scale`
  （38×22 的开关在 1080px 全屏图里根本看不出有没有环）。

### 设置页按「上」没反应：Steam 原生控件把方向键事件吃了（0.9.5-beta.6）

- **症状**：焦点进到设置页之后，按「上」完全不动（「下」也会被 Steam 按 DOM 顺序代劳，
  跳到相邻元素而不是上下一行）。**几何模型没问题**——用 `__epicdeckNavRC()` 走真实行/列
  逻辑，从设置页底部连按 24 次「上」可以一路走到顶栏「刷新」，无死区。
- **根因**：真机方向键在页面上是 DOM 事件 `vgp_ondirection`（`detail={button:9}`）。
  Decky 的 `Focusable` 靠它派发 `onGamepadDirection`，但 **Steam 自己的控件**
  （ToggleField / Dropdown / ButtonItem）会先把这个事件消化掉，挂在 `.ed-surface` 上的
  React prop 就永远不被调用。实测同一位置：按「左」能收到 `{button:11}`，按「上」
  一条记录都没有 —— 这就是"有时候能上、有时候不能"的来源。
- **修法**：在 **window 捕获阶段**接管 `vgp_ondirection`，先于任何控件拿到同一次按键，
  跑我们自己的 `moveFocusRowCol` / `moveFocus` 并掐掉事件。只接管"焦点在 `.ed-surface`
  内"的按键（QAM / Steam 界面 / 我们自己的 ConfirmModal 一律放行）；
  `onGamepadDirection` 保留作兜底，两条入口共用同一处理器，已有的 60ms 同键去重守卫生效。
- **左右放行**：移动失败且焦点在 `[role=checkbox|switch|slider]` / `input[type=range]` /
  `select` 上时不吞事件，交给 Steam —— 让「左右拨开关」这个 Steam 本能操作恢复可用。
- **诊断**：新增 `window.__epicdeckDiag()`，一次取齐 `__epicdeckDirLog`（方向事件是否到达）、
  `__epicdeckNavLog`（每次按键结果，失败时附 `describeRows()` 行模型快照）、
  `__epicdeckFocusLog`（焦点争夺）。以后遇到"某个方向没反应"，先看第一份有没有那条记录。

### 修复 HMI 四个交互缺陷（2026-12-22，0.9.5-beta.20）

人机交互测试（`docs/hmi-2026-12-22/`）里的 D1–D4 全部修复，复跑 `hmi_check.py` 为
**138 步 / 0 失败**。改动集中在三处：

- **D1 翻页箭头聚焦不可见**（P1）：`Pager` 把 `background` / `border` 写在内联 style，
  压过 `.ed-pager.gpfocus`。挪到 `components.tsx` 的 `.ed-pager` 基础规则，聚焦态改为
  实心蓝底 + 深色箭头 + 蓝色外环（与 chip 同一套）。
- **D2 主按钮聚焦无环、文字反变深**（P1）/ **D3 危险按钮聚焦几乎无变化**（P2）：
  `.ed-action[data-primary]` / `[data-danger]` 与 `.ed-action.gpfocus` 同权重且写在后面。
  新增两条更高权重的聚焦规则：主按钮渐变提亮 + 白字 + 白内环/蓝外环；危险按钮红底提亮 +
  白字 + 蓝边蓝环。
- **D4 搜索框水平焦点陷阱**（P1）：`onRootDirection` 对 TEXTAREA / 文本 INPUT 的 ←/→
  只在「caret 不在边界（或选区未折叠）」时交给 Steam 挪光标；在边界（含空框）继续走
  几何导航。空搜索框 ←/→ 分别到「未安装」/「字母 A → Z」；文字中间仍移光标；
  SELECT / 非文本 input 照旧放行；详情页「启动参数」框边界方向无邻居 → 原地不动。

验证（设备 beta.20）：

- `hmi_check.py`：**138 步 / 0 失败**（新增 I.search 段：空框左右离开、光标中间不离开、
  光标在首/尾离开）；`regression.py --device` **12/12**。
- 设置页「自定义路径」输入框：cursor 在末尾按 → 落到「保存路径」。
- 截图：`docs/hmi-2026-12-22/img/fixed-detail-primary.png`、`fixed-detail-danger.png`、
  `fixed-library-pager.png`。

顺带修稳 `hmi_check.py` 三处：开跑前先唤醒屏保（屏保会吞掉所有注入按键）；裁剪判定在
0.28s 采样时遇到滚动收尾会误报，现在见到 clipped 会 0.25s 后复采一次；`D.filter` 改为
按名称找筛选 chip（D4 修好后搜索框不再兜住光标，原来"按两次左键"的固定步数会落到输入框上，
按 A 就把排序下拉打开了）。

### 人机交互测试（2026-12-22）

按真实按键注入走了一遍大屏页（`scripts/hmi_check.py`，120 步），每步断言：只有一个
"画出来"的焦点环、环在焦点元素上、没被裁、在视口内。结果 **7 处失败收敛为 3 个 CSS 缺陷**：

- **D1 翻页箭头聚焦完全不可见**（P1）：`Pager` 把 `background` 写在内联 style 里，
  压过 `.ed-pager.gpfocus`；`color` 本来就白 → 聚焦前后一模一样。
- **D2 主按钮聚焦无焦点环**（P1）：`.ed-action[data-primary="true"]` 与
  `.ed-action.gpfocus` 同权重且写在后面，渐变背景胜出，只剩文字变深色（反而更难读）。
- **D3 危险按钮聚焦几乎无变化**（P2）：同上，只剩一层黑阴影。

其余正常：封面/chip/普通按钮/开关/下拉/输入框/路径卡/信息条都有清晰焦点环；
顶栏、工具栏、网格、详情、下载、设置的行列移动与落点正确；B 返回会回到原封面；
A 能切换筛选与开关；L1/R1（同一回调）切 tab / 翻页后焦点落点正确。

报告与截图在 `docs/hmi-2026-12-22/`（`report.md` + `trace.json` + 6 张图）。

**补充（19:25，用户反馈）**：库页搜索框上 ←/→ 出不去（原记为观察项 O1，改判为 **D4 / P1**）。
实测：空框与"有文字、光标在首/尾"时左右都停在输入框；↑/↓ 可离开（设置 tab / 下方控件）；
绕过判断 `__epicdeckNavRC(11/12)` 能到「未安装 137」/「字母 A → Z」。根因是
`onRootDirection` 对 INPUT/TEXTAREA 的 ←/→ 无条件 `return`，没看 caret 是否已在边界；
建议按 `selectionStart/End` 边界判断，等确认后修。设置页「自定义路径」输入框同样受影响（右边是「保存路径」）。
新增工具：`scripts/hmi_check.py`（自动断言）、`scripts/hmi_walk.py`（手工走查）、
`scripts/hmi_probe.js`（探针）。

### 修回被误删的三个公开方法（2026-12-22，0.9.5-beta.19）

`a2af3ca`（启动参数写入 LaunchOptions）重写 main.py 里"启动选项"那一段时，把夹在同一段里的
**三个公开方法一起删了**：`get_lsfg`、`set_lsfg`、`add_to_steam`。日志里的表现是

```
[loader][ERROR]: Method get_lsfg of plugin EpicDeck (v0.9.5-beta.18) failed:
Exception: 'Plugin' object has no attribute 'get_lsfg'
[loader][ERROR]: Method add_to_steam of plugin EpicDeck (v0.9.5-beta.18) failed:
Exception: 'Plugin' object has no attribute 'add_to_steam'
```

影响（beta.17/18 两版）：详情页每次打开都调 `get_lsfg` → 帧生成开关不显示（13 次报错）；
「添加到 Steam」按钮点了报错（2 次）。其余功能不受影响。

修复：从 `a2af3ca^` 原样取回三段实现，放在 `remove_from_steam` 之前；
前后端公开方法集合现在与改动前逐一对齐（0 差异）。

补了一条守卫：`smoke_backend.py` 解析 `src/api.ts` 里的 `callable<...>("name")`，
要求每个名字都在 `Plugin` 上存在（当前 45 个）。这类"删邻居时带走一个方法"只有等用户点到
才会暴露，这条能在离线就红。

顺带解开了一个老疑问：smoke 的条数会在 **112/113**（以前是 98/99）之间变。原因是
ProtonDB 那几条断言按"能不能联网"分两支写，联网那条少一个 check。现在两支都各出两条，
总数稳定 **113/113**，不再受网络影响。

实机验证（beta.19，设备 192.168.1.114 段）：
- 打开详情页 → 日志里不再有 `get_lsfg` 报错，插帧开关正常显示；
- 「从 Steam 移除」→「添加到 Steam」→ 快捷方式恢复（appid 3921259791 不变）、无报错；
- 切换插帧开关 → `set_lsfg` 写入配置、重写启动脚本，无报错（测完已还原原始配置）。

### 导航走查工具（2026-12-02）

审计里「设置页按行导航偶尔多跳一格」一直只有肉眼复现，没法回归。现在有了
`scripts/nav_walk.py`：用真实方向键走查指定页面，逐步打印焦点控件、视口 Y 与滚动位置，
向下却回滚/向上却回滚就报错退出。到列表末尾（焦点不再移动）自动收尾。

已经接进回归：`python scripts/regression.py --device` 会先探设备，再走两遍设置页，
任何一步反向滚动即失败（连不上设备也算失败，不跳过）。默认不跑——它会打开插件页并按方向键，
别在有人玩游戏的时候跑；GitHub 托管 runner 够不到家里的设备，另配了
`.github/workflows/device-nav.yml`（手动触发，self-hosted runner）。

实机跑设置页：向下 **21 步**、向上 **18 步**，全部单调、无跳步、无原地不动；
行模型 23 行 / 35 个控件、每个控件的"最近行"都是自己那一行（0 错配）；
同一行的左右环绕正常。**7.46 记的两个现象没有复现**：
「幽灵焦点」是一个 TextField（`<input>` 本来就没有 innerText，焦点环是内嵌蓝框）；
「跳过 Proton 组」在 18 步上行里顺序是 下拉 → 开关 → 重启 Steam，与源码顺序一致。

### 字号收敛成 5 档（2026-12-02，0.9.5-beta.18）

审计 B7 的后半条。改之前先把 22 种字号逐处统计了一遍（131 处，按角色分组），
每组内部的差值只有 0.01–0.03em（16px 基准下 0.2–0.5 像素），所以合并不会改变观感。

| token | 取值 | 覆盖的原字号 | 处数 |
|---|---|---|---|
| `caption` | 0.8em | 0.78 / 0.8 / 0.82 | 37 |
| `small` | 0.85em | 0.84 / 0.85 / 0.86 / 0.88 | 46 |
| `body` | 0.95em | 0.9 / 0.92 / 0.95 / 0.98 / 1 | 37 |
| `title` | 1.1em | 1.02 / 1.05 / 1.1 / 1.12 / 1.15 | 5 |
| `display` | 1.45em | 1.3 / 1.4 / 1.45 / 1.55 | 5 |

- `src/tokens.ts` 新增 `FONT`，与 `COLOR` 并列；`components.tsx` 的 `GLOBAL_CSS` 用
  `${FONT.caption}` 插值。
- 下载空态的 `2em` 是图标尺寸（FaDownload 的大小），不属于文字层级，保留字面量并注明。
- 剩余字面量：**0**（除上面那条图标）。

最大偏移：设置页按钮 +0.8px、详情页游戏标题 −1.6px、「缺少 Legendary」+2.4px。
实机逐屏看过库页 / 详情页 / 下载空态 / 设置页，没有折行、溢出或错位。

顺带补上两条回归缺口：

- `regression.py` 新增 **no raw font sizes**：再写字面量 `em` 就会红（唯一豁免是下载空态的
  2em 图标）。写守卫时发现自己写的正则被 shell 转义坏了（`\s` 变成 `/s`，永远匹配不到），
  用注入 `1.07em` 的方式验证过它真的会拦。
- **`no unwrapped Chinese` 之前只扫 `src/` 顶层**：拆目录后 `pages/ shell/ ui/` 那 8 个文件
  一直在扫描范围外（等于这条守卫悄悄失效了）。改成递归后覆盖 23 个文件，当前全绿。

验证：`tsc` 无输出、`regression.py` **11/11**、`smoke_backend.py` 111/111。

### 字号收敛成 5 档（2026-12-02，0.9.5-beta.18）

审计 B7 的后半条。改之前先把 22 种字号逐处统计了一遍（131 处，按角色分组），
每组内部的差值只有 0.01–0.03em（16px 基准下 0.2–0.5 像素），所以合并不会改变观感。

| token | 取值 | 覆盖的原字号 | 处数 |
|---|---|---|---|
| `caption` | 0.8em | 0.78 / 0.8 / 0.82 | 37 |
| `small` | 0.85em | 0.84 / 0.85 / 0.86 / 0.88 | 46 |
| `body` | 0.95em | 0.9 / 0.92 / 0.95 / 0.98 / 1 | 37 |
| `title` | 1.1em | 1.02 / 1.05 / 1.1 / 1.12 / 1.15 | 5 |
| `display` | 1.45em | 1.3 / 1.4 / 1.45 / 1.55 | 5 |

- `src/tokens.ts` 新增 `FONT`，与 `COLOR` 并列；`components.tsx` 的 `GLOBAL_CSS` 用
  `${FONT.caption}` 插值。
- 下载空态的 `2em` 是图标尺寸（FaDownload 的大小），不属于文字层级，保留字面量并注明。
- 剩余字面量：**0**（除上面那条图标）。

最大偏移：设置页按钮 +0.8px、详情页游戏标题 −1.6px、「缺少 Legendary」+2.4px。

### 核查：设置页右侧 6px（2026-12-02）

审计里留了一条「设置页右边比库页窄 6px」。实测结论是**故意的，不改**：

- 设置/详情/下载三个页面用 `Scroller`，`offsetWidth - clientWidth = 0`
  —— Steam 的滚动条是**浮层**，不占布局宽度，所以那 6px 不是给滚动条"预留的位置"。
- 它是留给滚动条**盖上来**时不被压到的缓冲：卡片右侧内边距 20px，即使不缩这 6px
  文字也不会被遮挡，但滚动条会压在卡片的圆角/边缘上。
- 库页根本没有滚动容器（整页分页），内容右边缘 838；设置页滚到底时卡片右边缘 832。
  这 6px 的差距来自"要不要滚动"，不是漏了对齐。

在 854×480 的 CSS 视口（设备 1.5 倍缩放）下等于 9 物理像素，肉眼几乎看不出，
不值得为它引入滚动条压边的回归。

### 启动参数写入 Steam（2026-12-02，0.9.5-beta.17）

以前每个游戏的启动参数只存在于插件配置里，被拼进生成的启动脚本，**Steam 属性里是空的**。
现在参数写进快捷方式的 `LaunchOptions`，游戏模式里能直接看到、也能改。

- 参数不再进脚本：wrapper 只负责 `"$@"`，Steam 把启动选项追加到 exe 后面传给它。
  两处都写会把每个参数传两遍，所以只能留一处。
- 默认写**裸参数**（`-windowed`）：这是唯一不依赖 Steam 做 `%command%` 替换的写法，
  语义确定。只有用户自己在框里写过 `%command%` 时（`MANGODB=1 %command%`、
  `gamemoderun %command%`），才保留那段前缀，把参数放在 `%command%` 之后。
- 保存是**替换**不是追加：连按两次保存不会把参数写两遍。
- 反向同步：打开详情页时以 Steam 里的值为准，不同则写回插件——在游戏模式里改完，
  插件内启动也用新值。
- 已在 Steam 里的游戏，插件加载时把老配置里的参数发布进空盒子（升级路径）；
  盒子非空则不动，因为那可能是更新的手工编辑。
- 尚未加入 Steam 的游戏仍用插件副本（`direct=True` 时把参数显式放到命令行），
  详情页提示「只在插件内启动时生效」。

实机验证（0.9.5-beta.17，设备 192.168.1.114）：

| 步骤 | 结果 |
|---|---|
| 详情页输入 `-epicdecktest` | vdf 里 `LaunchOptions` 变成 `-epicdecktest`，配置同步 |
| 重启 Steam | 值仍在（Steam 不会用内存覆盖外部写入） |
| 点「启动游戏」 | Steam 启动快捷方式，`ps` 里游戏命令行带 `-epicdecktest` |

顺带查清两件事：`SteamClient.Apps.RunGame` 必须传 **GameID**（`appStore` 里的 64 位串）
和第四个参数 `100`，直接传 appid 会报 `invalid argument (arg 0)`——前端 `shortcutGameId()`
已经这么做了，所以按钮是好的；`SetAppLaunchOptions(appid, str)` 也能写 vdf，但读不回来，
没有采用。

离线验证：`tsc` 无输出、`rollup` 正常、`regression.py` 10/10、`smoke_backend.py` **111/111**
（新增 13 条：合并规则 7 条、wrapper 不再内嵌参数 2 条、vdf 原地改写 3 条、缺快捷方式 1 条）。

### 结构拆分（2026-11-18，第三轮审计 D8 / 3.8）

`fullscreen.tsx` 从 **3513 行** 拆到现在的样子（每个模块只搬不改逻辑）：

| 文件 | 行数 | 内容 |
|---|---|---|
| `shell/FullScreenPage.tsx` | 1119 | 路由参数、顶栏/Tab、方向键与按钮分发、焦点兜底、L1/R1 落焦、调试钩子、五个页面装配 |
| `pages/Settings.tsx` | 892 | 账号卡、目录与语言、下载开关、Steam 集成、维护动作 |
| `pages/Detail.tsx` | 705 | 详情页 + `shortcutGameId`（唯一调用方） |
| `pages/Library.tsx` | 464 | 筛选/搜索/排序/翻页 + 封面网格 |
| `pages/Downloads.tsx` | 170 | 下载任务列表与暂停/继续/取消 |
| `pages/Setup.tsx` | 121 | 首次运行选目录 |
| `ui/primitives.tsx` | 96 | Pager / SectionTitle / Group |
| `shell/fsui.ts` | 54 | 跨卸载保留的 tab/filter/sort/page 状态 |
| `ui/confirm.tsx` | 36 | 确认弹窗（四处破坏性操作共用） |
| `shell/version.ts` | 12 | 构建期注入的版本号 |

顺带：
- `TAB_IDS` 成为 tab id 的唯一来源，外壳用 `Record<TabId, …>` 建 TABS，漏写一个标签就是类型错误。
- 封面仍然各自订阅 `progress[app_name]`（审计 3.5 的选择器方案），memo 的比较函数与
  `onOpen` 的稳定包装随页面一起搬走。
- 删掉两处没人读的配置默认值（`refresh_token_managed`、`auto_protondb`）。

验证：`tsc --noEmit` 无输出、rollup 无循环依赖警告、`regression.py` 10/10。

### 第三轮审计第二批（2026-11-11，0.9.5-beta.13）

**代码质量**

- **`usePluginSelector` + 封面 memo（审计 3.5，P2）**：以前 `usePluginState()` 订阅整个
  state，而 `install_progress` 每秒写 1–2 次 —— 下载时外壳、库页、15 张封面、详情页全部重渲染。
  新增 `usePluginSelector(selector, isEqual)`（按 state 快照缓存 + 浅比较，值没变就返回旧引用），
  外壳只订阅「除 progress 之外」的字段（活动下载数单独算），`LibraryTile` 改成 `memo` 并各自
  订阅 `progress[app_name]`，`DetailView` 只订阅自己那一行。实测下载中封面徽标仍实时跳动
  （74% → 81% → 86% → 91%），顶栏「下载 1」正常。
- **12 个手写 `Focusable` 统一成 `ActionButton`（审计 3.6，P2）**：详情页 5 个动作按钮、
  下载页 7 个（暂停/取消/继续/查看/下载设置×2）原本各自实现 `once()` 去重、各自决定
  `onClick`/`onActivate`。现在全部走 `ActionButton`（自带 300ms 去重 + `noFocusRing` +
  禁用态移出焦点序列），顺带删掉 15 行 `once()` 守卫和 `guardRef`。
- **删除死代码（审计 3.7，P3）**：`getProtonDbCached`、`fmtMinutes`、`activeLabel`、
  `DIRECTION_BUTTONS` 四个无人引用的导出；`.ed-row` 整套 CSS（没有任何元素用这个类）；
  `data-ed-own` 保留但注明是预留钩子。`langFromSteam` 保留（`test_i18n.py` 在用）。

**观感**

- **网格左边线（V8）**：封面从 x=21.6 起、筛选 chip 从 x=16 起，差 5.6px。网格外层加
  `-0.35em` 负 margin 抵掉给焦点环留的内边距，实测 chip x=16 / tile x=16，环仍有 5.6px 余量。
- **封面状态字可读性（V9）**：底部渐变起点 45% → 32%、中段 0.55 → 0.62，标题与状态行加
  `text-shadow`，浅色封面（龙腾世纪）上的「未安装 / 体积」不再发灰。
- **提示条文案（V11）**：详情页 L1/R1 实际是切标签，但底部仍写「上一页」；改成按
  `detail` 切换成「上一个标签 / 下一个标签」（新增两条英文词条）。
- **下载空态居中（V13）**：卡片贴在上半屏、下面 230px 空白 → 外层 `flex:1` + 居中，
  实测卡片中心 267 / 内容区中心 267。

**目录与文档（D6 / D7 / D10）**

- `src/types.d.ts` 并入 `src/types/assets.d.ts`，类型入口只剩一个目录（D6）。
- CONTRIBUTING 新增「`scripts/` 里都是什么」总表（21 个脚本逐个说明），并把「共 10 项」
  更正为「10 项 / 带 `--build` 是 12 项」（D7 / D10）。
- `regression.py --tmpdir` 现在真的管住全部临时文件：三个套件的 `mkdtemp` 改为读
  `EPICDECK_TMPDIR`，`regression` 把同一个目录通过 `TMPDIR/TEMP/TMP` 传给子进程。
  实测 `--tmpdir /tmp/edtmp` 后套件的 `epicdeck-smoke-*` 就落在该目录（D10）。

**设计 token（B7 部分）**

- 新增 `src/tokens.ts`：品牌蓝、次级蓝、成功、警告、危险两档共 7 个语义色。
  26 处硬编码十六进制收敛到 token（`GLOBAL_CSS` 里用 `${COLOR.accent}` 插值）。
  **字号与透明度没有收敛**：21 种字号是逐屏对着截图调的 em 值，机械合并成 5 档需要逐屏
  重新验证，属于视觉回归风险，留给专门一轮（理由写进 `tokens.ts` 头注释）。

### 第三轮审计第一批（2026-11-11，0.9.5-beta.12）

**工程红线**

- **`tsc --noEmit` 3 条错（审计 3.1，CI 必红）**：`hooksRef` 的初始值 `() => false` 被 TS
  推断成字面量 `false`，赋 boolean 实现就报 TS2322。补显式 `DebugHooks` 类型，现 `tsc` 干净。
- **取消/卸载后 `install_snapshots` 不清（审计 3.3）**：取消一个暂停中的下载 → 目录与
  `.resume` 都删了，但 7 天内的 paused 快照仍在，重载后下载页又冒出一行「已暂停/继续」，
  点继续从零重下。`cancel_install` / `uninstall` 补 `_forget_terminal()`；
  `get_active_installs` 合并快照时再按 `ts` 过滤一次。

**观感**

- **搜索框完全空白（V1）**：加 `placeholder="搜索"`（实测 `input.placeholder` 已生效）。
- **两套焦点环（V2）**：12 个手写 `Focusable.ed-action` + 2 个翻页键补 `noFocusRing`，
  不再出现"白方框套在蓝色圆角按钮外面"。
- **下载空态按钮撑满整行（V3/3.2）**：772px → 250px（`fit-content` + auto margin 居中）。
- **详情页两个返回入口（V4）**：删掉内容区的「← 游戏库」chip，返回统一交给顶栏「返回」/B。
- **账号 ID 掩码太长（V5）**：固定 3 颗星（`1b6***0f9`），不再铺 26 颗。
- **示例被 Steam 转大写（V6）**：三处 `TextField` 的 label（自定义路径 / 首选 CDN /
  启动参数）改成字段下方的小字提示，`/run/media/...` 不再显示成 `/RUN/MEDIA/...`。
- **`useViewport` 在不可见时挂载会停在 0.95 缩放（3.10）**：补 `resize` /
  `visibilitychange` 监听与挂载后 300ms、1s 两次补测。
- **`library_patch` 每来一条就写 localStorage（3.4）**：改 1s trailing 防抖，页面隐藏时立即落盘。

**文档/目录**

- CHANGELOG 两个 `## [0.9.5]` 合并成一个（测试包标到 beta.12）；README「Legendary 约 3 MB」→ 14 MB；
  CONTRIBUTING 删掉"仓库没有 lockfile"三处旧说明；新增 `.gitattributes`（`*.sh|*.py|*.ts eol=lf`，
  避免 Windows 的 CRLF 让 Deck 上 `deploy.sh` 报 `pipefail: invalid option name`）；
  历史审查/计划归档到 `docs/audits/` 并加 `docs/README.md` 索引。

### 复审遗留清单收尾（2026-11-11，beta.7–beta.8）

- **焦点丢到 `<body>` 后无人捞回（beta.8）**：`focusout` 兜底补挂 `pointerup`（捕获阶段）。
  Chromium 在"聚焦节点被移除"时不一定派发 `focusout`，焦点掉了以后页面看起来正常、
  方向键却全静默；实测「点筛选 chip 既不生效也不聚焦」就是这个。

- **4.2 极早取消保住 `.resume`**：`_clear_partial_download` 的守卫从
  `not removed_any and candidates` 改成 `not removed_any` —— legendary 还没打印
  `Install path:` 时候选为空，以前会走到删 `.resume` 的分支（空间没释放、续传也没了）。
- **4.4 回来源前校验可聚焦**：网格按"上"回 `gridEntryRef` 时加 `canFocus()`，
  避免落回刚被翻页禁用的箭头（`aria-disabled` + `tabIndex=-1`）。
- **4.3 翻页不抢光标**：`flipPageAndFocus` 在焦点位于工具栏时只翻页、不落焦
  （以前会把光标拽进第 1 张封面）。
- **4.6 调试钩子不再有缝隙**：`__epicdeckNav/NavRC/Bump/Tab/Diag` 注册一次、
  函数体走 ref，CDP 不会再拿到 `undefined`。
- **4.8 点击不再被"拉回"**：`settleFocus` 第 2 分支用 `pointerdown` 时间戳区分
  "用户点的"和"Steam 插队"，120ms 内的指针按下直接接受这次焦点变化。
- **5.1 收尾：鉴权未知 ≠ 未登录**：`store` 新增 `authUnknown`，超时时保留上一次
  登录态；全屏页显示「无法确认登录状态 + 重试」，QAM 也不再弹登录表单。
- **2.3 收尾：暂停/出错任务持久化**：后端把 `paused`/`error` 行写进
  `install_snapshots`（7 天自动清理），`get_active_installs` 一并返回，重载插件后
  下载页仍能看到并可「继续」。
- **复审 #8 配置写入加锁**：`config.save()` 加 `RLock` + 字典快照，避免并发
  `set()` 时 `dictionary changed size during iteration`。
- **复审 #9 `.resume` 全名匹配**：不再用 `app_name[:12]`，同前缀的游戏不会互删断点。

## [0.9.4] - 2026-11-09（未发布；当前测试包 0.9.4-beta.3）

实机部署 0.9.3 后立刻暴露的三个问题。

### 修复

- **`py_modules/steam.py` 用了 `re` 却没 import**：`_active_user()` 解析
  `registry.vdf` 时抛 `NameError`，被 `_sync_launcher_scripts()` 吞成
  「launcher sync skipped」，连带 `list_shortcuts()` 全部失效（封面/图标/快捷方式
  同步都走这条路径）。0.9.3 部署后日志第一行就报这个，属审查修复引入的回归。
- **「登出」没有二次确认**：`signOut()` 会删掉本机凭据（并清库缓存），
  误触后必须回 Epic 重新授权。现补上与「切换账号」一致的确认框
  （实机误触复现：点一下即登出，未登录 + 游戏数 0）。
- **B 关详情后焦点掉到 `<body>`，整个页面收不到方向键**：`closeDetail()` 原来用
  固定 80ms 定时器去聚焦封面，但那一刻详情页还占着位置、`[data-ed-app]` 尚未挂载，
  循环空转；随后兜底逻辑又把焦点还给已经卸载的详情按钮（对脱离文档的节点
  `focus()` 静默失效），焦点最终停在 `body`。而 `body` 不触发 `focusin`，
  `settleFocus` 拉不回来，方向键处理器又挂在页面根节点上 —— 表现就是「按 B 返回后
  界面失联」。改为：`closeDetail` 只记录 app_name，由 `useEffect([detail])` 在
  提交后按名字找封面（找不到每 100ms 重试，最多 12 次），并 `reverifyFocus` 12 帧
  防 Steam 抢焦点；同时新增文档级 `focusout` 兜底（锚点失效时回退到第一张封面/顶栏
  按钮；Decky 确认框打开时不抢）。实机复测：B 之后焦点落在原封面，左/右方向键
  正常（`__epicdeckNavLog` 记录 `moved: true`）。

## [0.9.3] - 2026-11-09

代码审查（`EpicDeck-审查报告.md`）修复。按报告编号列出，方便对照。

### 修复（P0）

- **浏览器登录可能抓到上一次的旧授权码**：自动 Ctrl+A/Ctrl+C 分支现在要求剪贴板内容
  **与会话开始时的 baseline 不同**（此前只有手动粘贴分支做了这个比较）。等待提示从
  「15 秒」改为与实际首抓延迟一致的「20~30 秒」。
- **ProtonDB 徽章对多数游戏不显示**：搜索改用**英文商店**（`l=english`，失败再回退
  `l=schinese`），并用库快照里的 `source_title`（Epic 英文原名）作为查询词。旧的失败
  缓存通过 `protondb_scheme` 版本号自动作废。
- **未登录时无法进入设置**：全屏页在未登录时也允许切到「设置」，QAM 登录面板下方新增
  「设置与诊断」入口；设置页账号区在未登录时显示「去登录」而不是登出按钮。
- **危险操作没有二次确认**：卸载、取消下载（含删除断点）、重启 Steam、清理下载缓存、
  下载/双向同步云存档、切换账号，全部加确认框，文案写明会删除/覆盖什么。
- **取消下载可能删错目录**：删除前半成品目录要同时满足「不在系统/家目录」「位于已配置
  安装根目录下」「含 `.egstore` 或 `__install__`」；并先等下载进程退出（15s 超时）再清理。
  > **更正（2026-11-10）**：这条实际没生效。`legendary 0.21.1` 的已完成安装也没有
  > `.egstore`/`__install__`，标记条件让删除路径根本走不到，而 `.resume` 照删 ——
  > 于是「取消并删除」既不删目录、又让断点失效。已在 0.9.5（审计 3.3）用
  > `install_targets` 兜底 + 标记条件改为"未完成即可删"修掉，并在真机上验过。
- **未加入 Steam 时启动会「有声音没画面」**：启动前若没有快捷方式，先自动添加到 Steam
  再启动；自动添加失败会在安装完成提示里说明。
- **切换 Proton 设置对 Steam 直接启动不生效**：`set_setting` 在 `use_proton` /
  `proton_path` 变化后重写所有启动脚本，不再需要重载插件。
- **暂停后恢复丢失自定义安装目录**：安装开始时记录 `install_targets`，恢复时沿用；
  取消下载的清理也用这份记录兜底。

### 修复（P1 / 数据安全）

- **新购买的游戏没有体积/封面**：库的 app 集合变大时重置 `_meta_done` 与图片缓存。
- **强制刷新被取消可能丢 `entitlements.json`**：`finally` 中若原文件缺失则先恢复备份。
- **启动参数引号不匹配会卡住「正在启动」**：保存前 `shlex.split` 校验，`launch` 也捕获
  `ValueError`；前端所有动作统一 `try/finally` 复位 `busy`。
- **扫码页离开后仍开着局域网服务**：离开页面即 `cancel_login()`。
- **剪贴板错误回显内容**：失败提示不再带剪贴板片段。
- **云存档下载会覆盖本地**：下载/双向同步前把存档目录复制到 `*.epicdeck-backup-<时间>`，
  只保留最近 3 份。
- **导出诊断日志包含整个游戏库**：改为白名单输出排障设置，账号 ID 与显示名掩码。
- **下载过程中可以清理下载缓存**：有活动下载时拒绝并提示先暂停。
- **卸载后 Steam 条目残留**：卸载同时移除快捷方式（封面保留，重装可复用）。
- **升级后重复弹出首次运行向导**：已有 `install_dir` 的旧配置自动补 `first_run_done`。

### 修复（交互）

- **最后一页封面被拉满整屏**：网格行数按整页容量计算，并 `alignContent: start`。
- **详情页按 B 返回后第一次方向键失灵**：关闭详情时把焦点还给对应封面。
  > **更正（2026-11-10）**：这条当时没修好，`0.9.4` 才定位到真正原因（固定 80ms 定时器
  > 抢在卡片挂载之前跑，焦点最终落在 `body`）。结论见上方 `[0.9.4]`。
- **聚焦即切页 / 聚焦即筛选**：tab 与筛选改为 A 键确认，光标经过不再挂载页面。
  > **更正（2026-11-10）**：改完之后 **用 L1/R1 切标签，光标不再跟到新 chip**
  > （A 键确认那条路径没问题）。已在 0.9.5（审计 1.5）补上，见下一节。
- **设置页反复抢焦点**：只在 40/220ms 尝试落焦，且用户已移动焦点后不再拉回。
- **字体过小**：0.70–0.78em 的说明文字统一提高到 0.8–0.84em。

### 安全与工程

- TLS **不再**在证书校验失败时回退到 `CERT_NONE`（该上下文被带 token 的请求复用）。
- 登录写入的 `user.json` 设为 `0600`。
- `app_name` 作为路径片段前校验字符集（启动脚本 / Proton 包装 / 安装日志）。
- Steam 快捷方式优先写入 `registry.vdf` 里 `ActiveUser` 对应的账号目录。
- `SECURITY.md` 更正：说明 `EPIC_LAUNCHER_SECRET` 是公开客户端常量；补充诊断导出范围。
- `NOTICE` 补上打包进 `dist` 的 MIT 依赖版权与许可全文。
- CI 增加 `tsc --noEmit` 与 `scripts/regression.py`；`pnpm test` 不再固定失败；
  beta tag 标为 prerelease，避免被当成最新稳定版。
- 「Legendary 约 3 MB」更正为约 14 MB。
- `Config` 默认值改 `deepcopy`，避免不同实例共享嵌套 dict。
- 修正一处未翻译的 JSX 文本（「日志已导出到:」）。

## [0.9.2] - 2026-11-06

### 新增

- **手机扫码登录**：点「手机扫码登录」后，Steam Deck 会在局域网里起一个一次性
  本机页面，手机扫二维码 → 登录 Epic → 把授权码粘贴回同一页面提交，全程不用跨设备
  手抄 32 位授权码。
- **换账号（登出 / 切换分离）**：
  - 「登出」—— 只清本地登录态，下次登录沿用同一账号，免重输密码；
  - 「切换账号」—— 登出并清除 Steam 浏览器里的 Epic cookie，下次强制输入新账号。

### 修复

- **登录崩溃**：`legendary auth` 在换 token 前会强制联网检查 `api.legendary.gl`
  （很多网络下不可达），且该路径没有异常兜底，导致登录中途报 ReadTimeout 退出。
  现在改为直连 Epic OAuth 换 token，不再依赖那个域名，并显式指定 CA 证书
  （修复 systemd 环境下 `SSL_CERT_FILE` 失效导致的证书验证失败）。
- **浏览器登录「看似失败」**：登录其实已成功，只是 Steam 浏览器还全屏盖在授权
  页上。现在补上成功/失败的日志，界面提示「按返回键关闭浏览器」。
- **设置页导航**：
  - 移动方式改为「上下切换行、左右切换按钮」，流式表单里不再因相邻行控件 x 不
    对齐而上下卡住；
  - 修进入设置页焦点不落在顶部第一个控件、以及向下移动到视口外控件失效的问题
    （手动滚动 Steam 滚动面板代替无效的 `scrollIntoView`）。

## [0.9.1] - 2026-11-06

### 新增

- **下载认领**：重载插件后端后，仍在运行的下载会被自动接回来 —— 进度继续走、
  可以暂停和取消，不会再「闪退后什么都不剩」。安装输出改为写入
  `runtime/logs/install-<app>.log`，后端重启不再阻塞下载进程，断点记录
  （`.resume`）也不会停止更新。
- **「安装中」阶段**：下载到 100% 后不再直接跳「已完成」。此时 legendary 还在
  组装文件、插件还要写 Steam 快捷方式，界面显示「安装中」，真正可用后才完成。
- **安装完成通知**：安装结束后弹出与「开始下载」同款的通知（标题 + 游戏名）。
- **需第三方启动器的游戏也会显示**：Epic 上有一部分已购游戏（It Takes Two、
  质量效应传奇版、模拟人生 4、纪念碑谷等）只能通过 EA App / Origin 激活，
  legendary 无法安装。它们现在会出现在库里并标记「需外部启动器」，
  详情页说明原因而不是给一个必然失败的下载按钮。

### 修复

- **下载进度不显示速度和剩余时间**：legendary 的一次上报分散在多行
  （百分比与 ETA 在 `Progress:` 行、字节数在另一行、速度又在另一行），
  逐行解析逐行推送时后一行会把前一行的值覆盖成空，界面最终拿到
  `percent=-1 / speed="" / eta=""`。现在跨行累积、每批只推一次。
- **刷新看不到新买的游戏**：`legendary list` 只读登录时写入的
  `entitlements.json`，登录之后买的游戏永远进不来。点「刷新」现在会先让
  legendary 重新拉取已购清单（约 20 秒），失败时自动还原旧文件，不会得到空库。
- **认领的下载显示成一串十六进制**：下载列表的标题原本只来自前端库数据，
  后端重启后前端库为空时就退化成 app_name。现在标题由后端一并下发。
- **添加到 Steam 的顺序**：改为「先写快捷方式 → 再下载封面」。之前封面是网络
  下载且排在前面，中途重载后端会留下一个装好却没有库条目的游戏。
- 扫描外部下载时，包装命令行（`bash -c 'exec -a "legendary install x"'`）会被
  误认成一个 app，产生谁也操作不了的幽灵下载；现在按 app 名格式过滤。

### 健壮性

- 需第三方启动器的条目不参与体积测量，避免「体积读取中」永远不归零。

## [0.9.0] - 2026-11-05

### 新增

- **下载页进度条**：显示「已下载 / 总量」字节数与百分比（解析 Legendary 的
  `Downloaded:` / `Download size:` 输出，实测 25~30 MB/s 国内 CDN）。
- **下载暂停 / 继续（软暂停）**：Legendary 无原生 pause 命令，用「停止进程但
  保留已下载 chunk + `.resume` 状态，继续时重新 install 自动断点续传」实现
  （真机验证：中断后 131.78 MiB 被 `Reusable` 复用，只续下剩余部分）。
- **下载设置**：并发数（限速，自动/8/4/2/1 档）、首选 CDN 节点、明文 HTTP
  开关；设置页新增「清理下载缓存」删除残留断点状态与临时文件。
- 取消下载时清空该游戏的半成品目录与 `.resume`，重下从零开始。
- **小黄鸭插帧（Decky LSFG-VK）**：详情页和设置页加插帧开关，开启后启动脚本用 `~/lsfg`
  在最外层包一层，跟随用户的 LSFG 配置（不硬编码环境变量）；未装插件时不显示开关。
- **ProtonDB 兼容性徽章**：详情页显示该游戏的 ProtonDB 等级（白金/黄金/白银/青铜/不可用）
  与报告数。标题先经 Steam 商店检索换成 appid，再查 ProtonDB；本地化标题（「猫咪斗恶龙
  Cat Quest」）、续作（`Cat Quest` vs `Cat Quest 2`、`Hades` vs `Hades II`）、版本词
  （`Ultimate Edition`）都已处理。结果缓存 7 天，接口失败只是不显示徽章，不报错。
- **新版本提醒**：设置页每天查一次 GitHub Releases，有新版本时出现「有新版本 x.y.z」按钮，
  点了在 Steam 内置浏览器打开下载页。断网时静默失败，不打断使用；本地测试版
  （`0.8.8-beta.N`）不会被提示去「升级」到它所基于的 `0.8.8`。
- **Epic 云存档（手动）**：安装了且 Legendary 标明支持云存档的游戏，详情页出现
  「下载云端存档 / 上传本地存档 / 双向同步」三个按钮。**不做启动自动同步**——
  那会在网络差时拖慢启动，也可能覆盖更新的本地存档。首次同步会顺带把存档路径写进
  Legendary 记录（`--accept-path`），否则它会以「路径未设置」为由静默跳过。

- **界面多语言（跟随 Steam 语言）**：新增 `src/i18n.ts` 轻量 i18n（中文文案本身当键，
  缺词条自动回退原文，不会显示 `plugin.xxx` 这种键名）。语言取自 Steam 的
  `registry.vdf`（游戏模式没有 `LANG`，这是唯一可靠信号），设置页新增「界面语言」可
  强制中文/英文。已覆盖顶栏、游戏库、详情页、下载、设置、登录、QAM 与 STEAM 菜单入口，
  共 334 条词条；带插值的句子用 `{0}` 占位符，缺参数时保留占位符而不是打印 `undefined`。

- **切英文后游戏标题仍是中文**：标题语言原来只看「游戏名语言」，和界面语言是两套；
  现在 `游戏名语言 = 自动` 会**跟随界面语言**（界面英文 → 英文标题），显式选择的语言仍然优先。
  库快照新增 `source_title`（Epic 原名），切语言时按当前语言即时选标题，不必等重新抓库。

- **中文名补全**：Epic 只给 9/138 个游戏提供了中文名。现在会按需向 Steam 商店查询**官方**
  中文名（appid 反查确认真的是同一个游戏），实测补到 34 个；Steam 也没有中文名时保持英文，
  **不做机器翻译**。设置页可关闭（「中文名来源」）。
  判定细节见交接文档 7.14：DLC/原声带/「增强版」都会被 appid 校验挡掉。

### 健壮性（同日自查）

- **ProtonDB 断网不再拖住线程池**：Steam 商店检索连续超时后熔断 10 分钟，期间直接返回
  「查不到」；单个游戏失败还会记 1 小时负缓存，避免每开一次详情页就白等 12 s×2。
- **更新检查在网络失败时仍显示已知版本**：以前 `ok:false` 直接不渲染，现在会用缓存里的
  上次结果继续提示。
- **`bin/legendary` 缺执行位时自动补 `chmod 755`**，避免手工拷贝的二进制起不来。
- 新增两个离线测试：`scripts/test_geomnav.py`（焦点归属状态机 6 条）、
  `scripts/smoke_backend.py` 扩到 18 条（含 `remote_binary` 与安装器散列一致性）。

### 上架准备（Decky 商店）

- **`package.json` 增加 `remote_binary`**：声明运行时下载的 Legendary（钉死 `0.21.1`
  与官方 SHA-256 `dbed33…`，已重新下载核对）。这是评审判断「第三方二进制是否合法」的
  唯一线索，缺了会被当成来路不明的远程下载。
- **`Legendary._resolve()` 改为优先用插件目录 `bin/legendary`**：Decky 按
  `remote_binary` 把二进制下到那里并校验散列；自建/侧载部署没有这一步，仍回退到运行时
  下载的那份。
- README 增加英文章节（商店面向英文社区）。

### 修复

- **L1/R1 在「全部 / 已安装 / 未安装」过滤行上切错了层级**：焦点停在过滤行时按 L1/R1
  会跳到顶栏换标签，而不是翻页。过滤行是 `level="toolbar"`，而翻页分支只认 `"grid"`。
  现在库页的过滤行与游戏网格都算「在库里」，一律翻页；其它页仍按标签切换。
- **上下移动焦点会斜着走**（向下偏右、向上偏左，所有界面）：Steam 自己的导航层也会处理
  同一次方向键，把焦点按 DOM 顺序挪到右边（上=左边），而 `focusin` 监听把这个「外来」
  焦点当成新的导航起点，于是每按一次就斜一格。现在导航会标记自己的移动，外来焦点变化
  不再窃取起点，并把焦点按回原位。判定不依赖时间窗口（早期实现用「300ms 内算插队」，
  而实际按键间隔常在 400ms 以上，所以没修好）；移动后还会连续两帧核对一次焦点归属。
- **在游戏网格里按左右会跳到上方导航栏**：候选元素取自整页，网格第一列按左时严格的
  「同一行」检查把工具栏排除掉，于是落到放宽轮，斜上方的 chip 反而胜出。现在网格内的
  左右只在网格里选，**到列边界改为翻页**（左翻页落焦到新页最右列、右翻页落焦最左列），
  不再跑出网格；上下越界仍保留（第一行按上回工具栏、最后一行按下到分页条）。
- **顶栏左右到头会停住**：最左的「返回」再左滑、最右的「刷新」再右滑现在会**循环到本行
  另一端**。只对一行内的元素生效（`flex-wrap` 的多行按钮栏按各自那一行循环），
  游戏网格不循环——网格的横向边界是翻页。

- **多账号切换隔离**：库快照与游玩时长现在按账号失效，换号后不会看到上一个账号的库；
  标题与体积缓存按 Epic 全局 `app_name` 保留，换号不用重查。已知限制（Steam 快捷方式、
  已安装列表是全局的）写在 7.15。

- **体积显示为 0 / 一直「读取中」**：部分条目（如《龙腾世纪：审判》年度版）Epic 返回的是
  **残缺 manifest** —— `disk_size` 只有 4 字节、`download_size` 1109 字节、`num_files=1`，
  而不是取不到。旧逻辑只判「非 0 就算有效」，于是 4 字节被当成真实体积缓存下来，
  详情页显示成 `4 B`，兜底路径永远不会触发。现在：
  1. 体积校验看**数量级**（`MIN_PLAUSIBLE_SIZE = 1 MiB`，低于此值一律视为无效数据）；
  2. 判无效后按默认平台重试一次，再用 `--platform Windows` 重试一次；
  3. 仍取不到且**已安装**的，用 `du -sb` 实测安装目录的真实占用；
  4. 都没有则记 6 小时失败标记，界面显示「体积未知」而不是一直转圈；
  5. 旧缓存里的脏数据（那 4 字节）会被识别并重新测量，不需要手动清缓存。
- **详情页底部内容看不到**：「插帧」等说明文字与底部版本号被裁掉一半，且摇杆到不了。
  详情页是唯一没有用 `Scroller` 的页面（库/下载/设置页都有），内容超出后被
  `.ed-surface` 的 `overflow: hidden` 直接裁掉，也没有任何滚动条。现在补上 `Scroller`，
  并把底部版本号做成可聚焦（`tabIndex=0` + 边框高亮），左摇杆能一路滚到底。
- **下载页「下载设置」跳到设置页顶部**：按钮只切到了「设置」标签，停在账号区块。
  现在会带着「下载」意图跳转，设置页挂载后自动滚到「下载」区块。
## [0.8.8] - 2026-11-04

### 优化

- **启动链脱离插件目录**：启动脚本里的两阶段启动 shim 原来指向插件目录
  `plugins/EpicDeck/py_modules/launchshim.py`，而 Decky 卸载只删 plugins 目录，
  导致卸载后现有快捷方式静默退化成单段启动（不计游玩时长、拿不到退出码）。
  现在 shim 会按字节同步到 `data/EpicDeck/bin/`（内容相同则不重写，写失败回退
  插件内副本），并带 fsync + 长度校验 + per-pid 临时文件，避免断电留下空文件。
- **设置页新增「数据位置」区块**：列出游戏目录、存档/compatdata、插件数据、
  插件设置、诊断日志、Epic 登录记录六个路径，每行说明卸载后是否保留，按 A 复制。

### 修复

- 复制路径回退路径不再泄漏临时 textarea、也不再抢走手柄焦点；脏配置（install_dir
  被手改成非字符串）不再让整个设置面板报错；`~` 形式的安装路径正确展开。
- 统一了运行目录的解析逻辑（`py_modules/paths.runtime_dir()`），修复了 legendary
  安装器在缺失 `DECKY_PLUGIN_RUNTIME_DIR` 时与其余代码落到不同目录的隐患。

## [0.8.7] - 2026-11-04

### 修复

- **插件内「启动游戏」没反应**：后端以前自己拼 `legendary launch` 起进程，而它是
  `plugin_loader` 的 systemd 子进程、不继承桌面会话（没有 `DISPLAY`），游戏起不来。
  现在后端只做准备并返回 appid，前端用 Steam 自己的 **GameID** 调
  `SteamClient.Apps.RunGame(gameId, "", -1, 100)` —— 与在库里点「开始游戏」等价，
  会正常切屏、计入游玩时长、显示 overlay。
- **焦点导航「不符合常识」**：按向下会从工具栏跳到最右侧的翻页。根因是导航起点可能被认成
  容器（`usable()` 未过滤容器），`active.contains(el)` 把所有子元素跳过，`moveFocus`
  返回 false，事件被放行给 Steam 原生导航。现在容器永不作为起点：横向只在本行、纵向只在本列。
- **详情页打开时焦点停在顶部返回键**：改为直接落在主操作（启动游戏 / 安装 / 取消）。
- **L1/R1 切页时焦点不跟随**：按 L1/R1 内容切到了下一页，但光标还留在原来的标签
  （或上一页的按钮）上，看起来像"聚焦和当前页不同步"。现在切页后光标会跟到新标签。
- **QAM 打开时顶部账号信息被滚出视口**（约 95px）：焦点被交给面板里第一个按钮，Steam
  自动滚动到它。账号行现在可聚焦，并在挂载后把所在滚动容器归零。
- **启动日志泄露一次性授权码**：`-AUTH_PASSWORD`（Epic exchange code）与 `-epicuserid`
  会写进 `logs/launch-*.log`，现已脱敏为 `***`。
- **Windows 下部署中断**：`core.autocrlf` 打出的 `.sh` 是 CRLF，Linux 上
  `set -euo pipefail` 直接报 `invalid option name`；插件目录属主是 root 时
  `rm -rf py_modules` 会先删空内容、再因改不动父目录而失败。两处都已修，
  并新增 `.gitattributes` 锁定 `*.sh` 为 LF。

### 优化

- **顶栏合并为一行**：返回 / 游戏库 / 下载 / 设置 / 刷新 排在同一行，内容区跟随聚焦的
  标签切换；返回和刷新没有对应页面，聚焦它们时内容保持不动，光标在顶栏左右移动不会
  莫名其妙地换页。原先分两行（返回+刷新一行、标签一行），光标上下移动容易跨层跳。
- **Legendary 改为固定版本 0.21.1 + SHA-256 校验**（此前跟随 `releases/latest`，同一版本号
  可能拿到不同字节；镜像仍只用公开前缀代理，散列不符即拒绝安装）。
- **两阶段启动**：`legendary launch` 启动后立即返回，Steam 据此认为游戏已经结束，时长恒为 0。
  现在改为读取 `launch --json` 的启动计划、自己持有进程直到游戏退出（实测能拿到正确退出码）。
- 每次启动把命令、工作目录、信号与退出码写入 `runtime/logs/launch-<app>.log`，
  方便排查「点了没反应」。

### 文档

- HANDOFF 新增第十三章「参考项目与开发资料」（同类插件 + Decky 官方文档 + 排查负面清单），
  并把「遇到问题先查参考项目」写入铁律。
- 新增第十二章「验收结论分级」：结论必须落在某一级，并附设备与安装包 SHA-256。

## [0.8.6] - 2026-11-04

### 修复

- **按 B 返回后约一秒又自动打开 Steam 库页**：退出插件回到进入前页面后，兜底逻辑又跳到了
  Steam 自带库页。根因：大屏窗口是 SPA，`location.pathname` 恒为 `/index.html`、不随路由变化，
  用“路径是否变化”判断“是否已退出插件”永远为真，兜底定时器（`NavigateToLibraryTab`）必然开火。
  现在 `goBack` 就是纯粹的一次 `NavigateBack()`（它本就弹出进入时 `Navigate()` push 的那层），
  去掉了所有基于 pathname 的兜底判断；`onCancel` 显式 `preventDefault` + 返回 `true` 消费事件，
  避免 Steam 再叠加一次默认返回。

## [0.8.5] - 2026-11-04

### 修复

- **设置页底部显示的是旧版本号**：那一行「插件 0.8.x」是手写字符串，升版本时漏改——
  0.8.4 装到设备上仍然显示 0.8.3。现在版本号在**构建时**从 `package.json` 注入
  （`rollup.config.js` 把源码里的 `__EPICDECK_VERSION__` 替换掉），只有一个来源；
  CI 打 tag 时会先把 `package.json` 同步成 tag 版本再构建，所以产物里的版本总是对的。

## [0.8.4] - 2026-11-04

工程整理，不影响插件行为。

### 优化

- **目录结构**：根目录只留插件运行必需的文件与文档，构建 / 打包 / 部署脚本移入 `scripts/`
  （`build_zip.py` / `build_icon.py` / `deploy.sh` / `deploy_from_windows.bat` / `.ps1`）。
  `main.py` / `plugin.json` / `package.json` / `py_modules/` / `dist/` 位置不变——Decky 按这个
  结构加载，挪了插件就不认。
- **命令同步**：`python scripts/build_zip.py`、`./scripts/deploy.sh`；CI 与 `pnpm package` 已更新，
  README / CONTRIBUTING 补了目录约定。

### 修复

- **部署脚本会把整个仓库拷进插件目录**：原来同步的是整个项目（连 `src/`、`.github/`、脚本一起），
  设备上插件目录很乱。改为白名单复制——只传 `main.py` / `plugin.json` / `package.json` /
  `dist/` / `py_modules/` / `assets/` 和几份文档，并顺手清掉历史遗留的开发文件。
- **部署脚本不再依赖 rsync**：SteamOS 默认没有 rsync，原来那条分支从未真正生效，实际一直走 cp 兜底。
- **Windows 部署脚本的路径算错**：`deploy_from_windows.{bat,ps1}` 原本按「脚本在子目录」推导
  项目根目录，放在根目录时算成了仓库的**父目录**（打错包）。脚本移入 `scripts/` 后与推导一致。

## [0.8.3] - 2026-11-04

大屏页面正式可用。原 0.8.2 的重构没有单独发版，改动一并并入本版。

### 新增

- **全屏页面**：注册成 Steam 路由 `/epicdeck/library`，占满整屏、B 键返回，手柄焦点是 Steam 原生的。
  三个页签：**游戏库 / 下载 / 设置与账号**。
- **游戏库**：每页 15 个（5×3），筛选（全部 / 已安装 / 未安装）、搜索、排序，L1/R1 翻页。
- **详情页**：封面、启动 / 安装 / 取消 / 卸载、加入 Steam 开关、安装目录、启动参数。
- **QAM 瘦身**：面板只剩「启动器 + 实时状态」——账号一行、两个跳转入口、最多 3 条下载进度。
- **前端拆模块**：`api` / `store` / `components` / `login` / `fullscreen` / `qam` / `steammenu` /
  `viewport` / `routes` / `geomnav`；QAM 与大屏页共用一份状态与缓存，来回跳不重新拉库。

### 优化

- **尺寸自适应**：整套尺寸改用 em，按页面元素真实尺寸算缩放（0.82–1.5），窄窗口降为 4 列。
  之前按 `window` 算——插件跑在 Decky 的隐藏窗口里（`innerWidth=1`），实机被算成 4 列、字偏小。
- **焦点导航改为自研几何导航**：Steam 的导航树装不下「行里套行」的布局（没有容器时方向键退化成
  DOM 顺序，按下往右走；有容器时容器自己变成焦点、框住整块区域，Steam 也不认 `focusable={false}`）。
  现在按几何位置选目标：同排/同列带内取最近，带内没有才放宽到 60° 方向锥；行内左右、行间上下、
  网格横移全部一致，到边界停住不乱跳。所有页面共用这一套。
- **焦点高亮贴合按钮形状**：去掉 Steam 自带的近白色直角焦点环（`noFocusRing`），只保留控件自己的
  底色/描边变化；封面保留放大 + 投影。
- **聚焦即切页**：光标移到「游戏库 / 下载 / 设置」或「全部 / 已安装 / 未安装」上就直接切换，
  不用再按一次 A。
- **L1/R1 按当前层级生效**：焦点在游戏网格里时翻页，其他层级切页签。
- **滚动**：设置页、下载页、登录页改用 Steam 的 `ScrollPanelGroup` + `ScrollPanel`，
  右摇杆可连续滚动、松手即停，触摸也能拖。

### 修复

- **摇杆 / 触摸屏滚不动页面**：自建的 `overflow:auto` 容器在 Game Mode 里不参与 Steam 的滚动仲裁。
- **设置页账号区进不去**（整块被吞成一个大焦点框）：滚动面板加 `focusable={false}` 让焦点穿透。
- **手柄 A 键无效 / 一次按两下**：Steam 的 `Focusable` 会把一次按键同时报给 `onActivate`（手柄 A）
  和 `onClick`（鼠标/触摸），之前很多按钮只写了其中一个。新增 `ActionButton` 做统一防抖；
  A 键由页面接管、直接激活当前焦点元素（输入框、对话框、屏幕键盘仍交给 Steam）。
- **返回键出不去**：`NavigateBack()` 在路由栈为空时是**静默失败**（不抛异常），原来的 `try/catch`
  兜底永远不触发，表现成「返回只是回到上次选中的按钮」。现在回读真实路径，仍停在插件页就退到库页。
- **焦点在「返回」上、按下却跳到工具栏最右的翻页按钮**：方向计算的起点不可靠——Steam 有「虚拟焦点」
  （与 DOM 焦点可以不一致），`gpfocus` 高亮又会在旧元素上残留。现在只认自己维护的「当前元素」：
  打开页面时对准「返回」，每次移动后更新，真实焦点变化时同步。
- **设置页底部「维护」一栏显示不全**：滚动内容缺底部留白，最后一块贴住视口边缘。设置页 / 下载页已补。
- **手动重启 Steam 失败**：`steam://restart` 走 `xdg-open` 在游戏模式里没有 DBus 会话，
  改用 `steam -shutdown` 让 Gamescope 自动拉起。
- **账号隐私**：账号 ID 在前后端边界处做 SHA-256 哈希（明文只在 Python 内部使用），
  展示再脱敏（中间用星号，位数按长度自适应，邮箱保留域名），诊断日志同样处理。
- **部署脚本**：`deploy.sh` 的 `PLUGIN_NAME` 是小写 `epicdeck`，会装到与 `EpicDeck` 不同的目录
  （Linux 区分大小写），出现「部署成功但面板还是旧的」。
- README 重写（项目介绍 / 安装 / 架构 / 数据位置 / 版本规则 / 协议与第三方声明）。

### 已知问题

- **侧边栏菜单入口未生效**：按 STEAM 键后「库」下面还不会出现 EpicDeck 条目。新版 Steam 把菜单项
  改成了「数字键数组宿主 + 兄弟 fiber」，焦点字段也从 `onFocus` 变成 `onGamepadFocus`，现有注入
  逻辑失效。`steammenu.tsx` 保留但暂不生效，已记入待办。
- **账号详情页**（绑定邮箱 / 手机）暂未做，已记入待办。

## [0.8.1] - 2026-11-03

**修一个小 bug：切换账号后缓存写到旧账号头上**

- 刷新游戏库时，写入前端缓存用的账号键没有同步更新，导致换了 Epic 账号后
  上次的列表被记到前一个账号名下（下次登录旧账号会看到别人的库快照）。
  现在刷新流程会先更新账号键再写缓存。
- 版本号规则同步调整：修复类改动走小版本（`0.8.1`），新增功能走中版本（`0.9.0`），
  `1.0.0` 为正式发布版。

## [0.8.0] - 2026-11-03

**打开面板不再等 5 秒；连不上 Epic 会明确报错**

- **打开插件秒出内容**：QAM 面板每次关闭都会卸载，所以以前每次打开都要重新跑
  `legendary list` 和一个 playtime 请求，空白 5~6 秒。现在后端保留库快照
  （内存 + `library.json`），前端也用 `window` / `localStorage` 缓存上次渲染的列表：
  面板一挂载就有内容，后端在后台刷新完成后推送 `library_full` 事件覆盖。
- **插件加载即预热**：`_main` 里起后台任务，先把库刷一遍，第一次打开也命中缓存。
- **playtime 不再阻塞**：原来同步等 15 秒超时，现在只读缓存（TTL 1 小时），
  后台刷新后通过 `library_patch` 补进列表。
- **Epic 连不上有明确提示**：后端把失败分类成 `network` / `auth` / `unknown`，
  前端显示错误卡片（标题、原因、建议）+「重试」按钮；有缓存时不清空列表，
  只在顶部显示橙色提示条「显示的是上次加载的游戏库」。
- 登出时清空前端库缓存，避免换账号后串数据。

## [0.7.0] - 2026-11-03

**Windows 游戏能玩了：走 Steam 自带的 Proton；非 Steam 条目有封面了**

- **修复 Windows 版游戏启动必然失败**：设备上没有 `wine`，Legendary 启动 Windows 游戏时会 `exec wine`，直接 `FileNotFoundError` 秒退。现在新增 `py_modules/proton.py`，为每个 Windows 游戏生成一层包装脚本（`~/homebrew/data/EpicDeck/proton/<app_name>.sh`），通过 `legendary launch --wine <包装脚本>` 把游戏交给 Steam 自带的 Proton 运行。
  - Proton 选择顺序：设置里指定的路径 → `compatibilitytools.d` 里的 GE-Proton（版本号最大）→ Steam 自带的正式版 Proton（跳过 Beta / Experimental / Hotfix）。
  - 兼容层目录（compatdata）按 Steam 快捷方式的 appid 建，和库里那条目一一对应，存档落在 `compatdata/<appid>/pfx`。
  - 包装脚本会 `unset WINEPREFIX`：Proton 只认 `STEAM_COMPAT_DATA_PATH`，残留的 WINEPREFIX 会干扰容器初始化。
  - 首次启动要初始化兼容层，界面会提示「可能黑屏 1~2 分钟」。
  - 设置里可关掉（「Windows 游戏用 Proton 运行」），也可手动指定 Proton 版本。
- **修复非 Steam 条目没有封面**：插件以前只写 `icon` 字段，从没写过 Steam 的 grid 目录，所以竖版封面/横幅/图标全缺。现在新增 `py_modules/artwork.py`，从 Epic 库元数据里取图并写入 `userdata/<uid>/config/grid/`：
  - `<appid>p.jpg`（竖版封面，DieselGameBoxTall）、`<appid>.jpg`（横版，DieselGameBox）、`<appid>_hero.jpg`（详情页横幅，DieselStoreFrontWide）、`<appid>_icon.jpg`（小图标）。
  - 不转码：Steam 按扩展名解码，设备上也没有 Pillow；文件扩展名按图片魔数嗅探，CDN 给 PNG 也不会存成 `.jpg`。
  - 只补缺失的槽位，重复同步不会重新下载；同一张图被两个槽位复用时只下载一次。
  - 快捷方式的 `icon` 改为指向每个游戏自己的图标，不再人人共用插件 logo。
  - 设置里新增「补齐封面与图标」按钮，可给 Steam 里已有的条目补图。
- 启动参数保存后现在会无条件重写启动脚本（原来只在找不到快捷方式时才判断，条件写反了）。
- 插件加载时会重新生成启动脚本，Windows 游戏自动带上 Proton 包装，无需重新添加一次。

## [0.6.0] - 2026-11-02

**修掉「明明已登录却还让你登录」，登录改为直接从页面取码**

- **修复登录状态误判**：`auth_status` 原先调用 `legendary status --json`，该命令会联网刷新会话，实测耗时 26.5 秒，而界面的超时是 15 秒——于是已登录的账号被判成未登录，永远停在登录页。现在直接读 Legendary 自己的 `~/.config/legendary/user.json`（十几毫秒），再用 `refresh_expires_at` 判断会话是否有效。
- **登录不再依赖本地回调**：Epic 的 Web OAuth 只允许回调到客户端注册过的地址（即 `epicgames.com/id/api/redirect`），传 `127.0.0.1` 会被忽略，浏览器直接跳到账号设置页——这正是「登录完插件没反应」的原因。登录页改为返回 Legendary 自己的取码页，登录成功后会显示一段含 `authorizationCode` 的 JSON。
- **自动取码**：会话在页面空闲 3 秒后（且打开至少 20 秒）通过 XTest 向 Steam 窗口发送 Ctrl+A / Ctrl+C，把页面正文复制到 X11 剪贴板，插件再从剪贴板解析授权码并完成登录。全程不需要在选择文本上跟虚拟键盘较劲。
- 登录会话状态存到 `window`，关掉 QAM 去浏览器登录、再打开面板时会自动接上，不再从头开始或重复弹浏览器。
- 等待页新增「改用手动粘贴授权码」入口；自动取码失败时仍可自己复制那段 JSON，用「立即读取剪贴板」完成。
- 移除已无用的 `py_modules/localauth.py`（本地回调服务器）。

## [0.5.0] - 2026-11-02

**分类改成可切换列表，修掉切完就回弹的问题；Steam 快捷方式补图标**

- 分类从下拉框改为三个标签（全部 / 已安装 / 未安装），每个标签带数量。
- **修复切换分类后变回整个列表**：QAM 关闭会卸载插件面板，组件内状态随之丢失。分类、排序、搜索词改为保存在 `window` 上，重新打开面板仍保留上次选择。
- **新增 L1 / R1 肩键左右切换分类**（循环切换），底部按钮提示同步显示「上一类 / 下一类」。
- 写入 Steam 的快捷方式现在带上插件图标：此前 `icon` 为空，Steam 会在渲染「非 Steam 游戏」页时尝试从目标文件提取图标，而目标是 shell 脚本、没有图标资源，既慢又显示默认图标。已有条目会在下次同步时补上。
- 澄清一个排查结论：`shortcuts.vdf` 的 mtime 记录证明 Steam 退出时不会重写该文件，重启 Steam 不会丢掉插件写入的条目。

## [0.4.0] - 2026-11-02

**游戏列表新增「已安装 / 未安装」分类**

- 搜索框下方新增「显示范围」下拉：全部游戏 / 已安装 / 未安装，可与搜索、排序叠加使用。
- 该行同时显示两组数量（「已安装 X · 未安装 Y」），排序行的计数改为「显示 X / 共 Y 个游戏」。
- 筛选后为空时的提示分开写：搜不到关键词、还没有已安装的游戏、所有游戏都已安装。

**修复**

- 新建的 Steam 快捷方式补上 `sortas` 字段，与 Steam 自己写入的结构完全一致。

## [0.3.2] - 2026-11-02

**登录一旦完成，立即停止一切后台监听**

- 登录成功的瞬间就关闭本地回调端口，不等下一次轮询；会话结束时同时清掉剪贴板基线，避免下一次登录误用上一次的旧内容。
- 会话期间每 20 秒查一次 `legendary status`：如果账号是通过其它途径（手机扫码、另一个窗口）登录的，会话立刻判定完成并停止，不会继续读剪贴板。
- 进入登录前先查是否已登录：已登录就直接返回，不打开浏览器、不监听剪贴板、不占用端口（面板提示「已经登录」）。
- 会话收尾用任务身份比对，避免旧会话的清理逻辑误伤刚重启的新会话。

## [0.3.1] - 2026-11-02

**登录改成「只要输入账号密码」：授权码自动回流，不用复制、不用粘贴**

- 登录按钮现在开启一个后台登录会话：插件在本机回环地址（`127.0.0.1:8765`，占用则顺延）起一个一次性回调服务，把 Epic 登录页的 `redirectUrl` 指向它。用户在 Steam 浏览器里登录完成的一瞬间，授权码直接回到插件进程，登录当场完成。
- 回调页是插件自己渲染的：收到码后显示「✅ 登录完成，可以关闭这个页面」，不需要用户理解 JSON、也不需要选中任何文字。
- 兜底：同一会话在后台每约 2 秒读一次 X11 剪贴板，与进入登录前的剪贴板内容做对比。若 Epic 拒绝回跳（例如 CEF 拦住 localhost 导航），用户随手复制页面内容也会被自动识别并完成登录，仍然不用切回插件。
- 面板在等待期间显示「正在等待登录…」，1.5 秒轮询一次，成功后自动刷新到游戏库；提供「重新打开登录页」「立即读取剪贴板」「取消登录」。
- 会话 10 分钟超时，卸载插件或取消登录时立即关闭监听端口。

## [0.3.0] - 2026-11-02

**新增：在 Deck 上直接登录，不用手机、不用手动粘贴授权码**

- 登录页主按钮改为「在 Steam 浏览器中登录（推荐）」：直接唤起 Steam 内置浏览器打开 Epic 授权页，不需要切桌面模式。
- 登录完成后点「我已复制，读取剪贴板并登录」，插件自己从剪贴板取授权码并完成登录，不需要把授权码从手机传回 Deck，也不用在输入框里粘贴。
- 剪贴板读取用 ctypes 直连 X11（`DISPLAY=:0`，Steam 在游戏模式下跑在 XWayland 上），不依赖 `xclip`/`wl-paste`——SteamOS 是只读系统，装这类包既过不了系统更新也会给别的用户添麻烦。机器上装了外部工具时仍优先用它们。
- 原来的手机扫码 + 手动粘贴保留为第二条路径。

**新增：把已安装的游戏一键注册进 Steam**

- 设置页新增「把已安装的游戏全部加入 Steam」：读取 Legendary 的安装记录，逐个写入 Steam 的 `shortcuts.vdf`（与「添加非 Steam 游戏」对话框写的是同一个文件），重复执行只更新不重复。
- 「自动添加到 Steam」改为默认开启：装完就写，避免"装好了但库里找不到"。
- 写入成功后提示「重启 Steam 后出现在 库 → 非 Steam 游戏」——Steam 只在启动时读这个文件，这一步无法跳过。

**修复**

- `list_games` 与批量同步共用新的 `legendary.list_installed()`，批量添加不再需要先拉整份游戏库。

## [0.2.0] - 2026-11-02

**新增：首次运行选择下载安装文件夹**

- 插件第一次打开时先让用户选下载位置（内置存储 / SD 卡，带剩余空间），也可以手填完整路径；不想选就点「用默认位置（~/Games）」一键跳过。选完才进入登录界面，避免下到一半才发现内置盘满了。提示只出现一次，之后可在「设置 → 默认安装目录」修改。
- 首次运行提示里有「刷新磁盘列表」，插件打开后才插的 SD 卡不用重开。
- 设置页新增「自定义路径」输入框：目录不存在会自动创建，保存前先校验可写，路径写错当场提示，不会等到下载时才失败。

**修复：默认安装目录与实际落盘位置不一致**

- 之前设置里「默认安装目录」下拉框显示的是家目录 `/home/deck`（标签写着"内置存储"），但配置为空时并不会传 `--base-path`，Legendary 用的是自己的默认值 `/home/deck/Games`——显示和实际不是同一个地方。若用户真的在下拉框里选了「内置存储」，游戏反而会散落在 `/home/deck/<游戏名>` 下。
- 现在下拉框第一个选项就是真正的默认目录 `~/Games`，未选择时安装也显式传这个路径，两边永远一致。
- 默认目录会优先读 `~/.config/legendary/config.ini` 里的 `install_dir`（Heroic 的安装位置写在那里），没有才用 `~/Games`，已有的 Heroic 游戏库不会被绕开另建一份。
- 全新机器上 `~/Games` 不存在时，首次安装会自动创建（之前会因目标目录不存在而失败）。

## [0.1.9] - 2026-11-02

**严重修复：写入 Steam 快捷方式会清空用户所有非 Steam 游戏**

- 之前 `shortcuts.vdf` 是按自造的裸字节序列写入的（连续 null 结尾字符串 + 4 字节 appid），而 Steam 实际使用 KeyValues 二进制格式（`\x00 "shortcuts" \x00` 一级级嵌套、`\x08` 结尾）。Steam 读到不合法内容会判定整个文件损坏并丢弃，用户原有 18 个非 Steam 游戏全部消失。
- 现改为完整的 KeyValues 二进制读写：解析成嵌套字典、**保留不认识的字段**、只改动自己负责的那几项，样式与 Steam 自身写出的文件一致。
- 安全护栏：写入前先做时间戳备份（保留最近 8 份）；原文件解析失败时直接报错拒绝写入，绝不覆盖；写入内容先自行回读校验条目数，一致后才用原子重命名替换。
- 修复账号目录选择：`userdata` 下同时存在 `0`（空壳）和真实账号（如 `895559037`）时，原先按 `os.listdir` 顺序取第一个，可能写进 `0` 目录。现在按「是否已有 shortcuts.vdf / localconfig.vdf」打分，并排除 `0`。
- 修正条目顺序：`list_shortcuts` 原先按字符串排序，`10` 会排在 `2` 前面；改为按数字索引排序。
- appid 改用 Steam 同款算法（`crc32(exe+name) | 0x80000000`），保证稳定且不易冲突。

## [0.1.8] - 2026-11-02

- **修复「下载并安装」必然失败**：安装流程原先用 `shutil.which("legendary")` 找可执行文件，而插件自带的 Legendary 位于 `data/bin`、不在 `PATH` 里，查找恒为 `None`，于是每次点下载都直接报「Legendary 未安装」。现在统一走 `_resolve()`（绝对路径 → 内置目录 → `PATH`）
- **修复启动脚本可能指向错误的 Legendary**：生成 Steam 启动脚本时也存在同样的 `which` 问题，虽然靠回落侥幸正确，但若系统里另装过 Legendary 就会用错版本
- 诊断信息里的「Legendary 路径」改为显示实际解析结果，不再误报「未找到」

## [0.1.7] - 2026-11-02

- **修正游戏语言**：Game Mode 里 `LANG` 是空的，Legendary 的 locale 探测失败会回落到 en-US，导致中文游戏按英文启动。生成的启动脚本与插件自身调用现在都会注入由 Steam 语言推导出的 POSIX locale（`zh_CN.UTF-8` 等）
- 新增「启动参数」：游戏详情页可直接填写附加参数（如 `-windowed`），保存在插件配置里，并即时重写 Steam 快捷方式的启动脚本；留空表示不传
- 兼容 Legendary 自带配置：如果 `~/.config/legendary/config.ini` 的 `[app_name]` 已有 `args`（Heroic、`legendary launch --set-defaults` 写的），详情页会把它显示出来，且不会重复传参（Legendary 自己会应用）
- 启动脚本转发 `"$@"`：在 Steam「属性 → 启动选项」里手填的内容不再被丢弃，会追加到游戏命令行
- 插件加载时自动刷新已有快捷方式的启动脚本（补上 locale 与参数转发）

## [0.1.6] - 2026-11-02

- 游戏列表显示预计安装体积：`未安装 · 安装后 44.6 GB`，详情页另外给出「需下载」与「安装后占用」
- 体积来自 Epic 构建清单（`legendary info`），逐个后台读取并缓存 30 天，列表里以「体积读取中 42/138」显示进度；可在设置里关掉，避免流量消耗
- 游戏名按语言优先显示译名：默认跟随 Steam 界面语言（读 `registry.vdf` 的 `language`），简体中文下 9 个游戏显示中文名，其余无译名的保持英文原名；设置里可手动指定语言
- 详情页打开时如果体积还没读到，会立刻单独读取该游戏，不必等后台队列

## [0.1.5] - 2026-11-02

- 游戏列表当前选中项增加高亮：蓝色描边 + 渐亮背景 + 标题变白 + 右侧箭头点亮，手柄移动焦点时一眼能看出停在哪一行

## [0.1.4] - 2026-11-02

本次聚焦 Steam Deck 手柄操作体验：把每行两个按钮改成「整行可聚焦 + 详情页」，并补齐搜索、排序和安装目录选择。

### 新增
- **搜索**：游戏库顶部搜索框，按标题或 app_name 实时过滤，显示「找到 N / 总数」
- **排序**：字母 A→Z、字母 Z→A、游玩时间（长→短）、最近添加
- **游玩时长**：通过 Epic library-service 的 playtime 接口读取真实游玩时间（复用 Legendary 保存的 access token），显示在列表与详情页
- **最近添加排序**：Epic 未提供「添加日期」，改为插件首次见到该游戏时记录时间戳（`first_seen`），新领取的游戏自然排在前面
- **安装目录选择**：详情页可直接选择安装位置（内置存储 / SD 卡，显示各自剩余空间），单个游戏可覆盖全局默认值
- 列表内直接标注「已安装 / 未安装 / 下载中」「游玩时长」「是否已加入 Steam」

### 变更
- **重做游戏库交互**：原来每行有「下载」「加Steam」两个可聚焦按钮，手柄上下切换焦点时会停在按钮上，
  滚动视图随即把封面和标题挤出可视区。现在整行是**单一聚焦目标**，按 A 进入详情页，所有操作（下载/启动/卸载/加 Steam）集中在详情页
- `install` callable 增加第二个参数 `install_dir`，支持按游戏指定安装目录，并在启动前校验目录存在且可写
- `get_install_dir_options` 改为返回带剩余空间的选项（`{path, label, free}`），并修正 SD 卡挂载路径识别（`/run/media/<user>/<label>`）
- `list_games` 一次性读取 `shortcuts.vdf` 并标记 `in_steam`，替代原先每行 138 次 `is_in_steam` 调用
- 安装进度状态提升到页面级，列表与详情页共享同一份进度

### 修复
- 修复详情页「加 Steam」在未安装时仍可点击的问题
- 修复游戏库顶部信息排版拥挤、状态文字被截断的问题

## [0.1.3] - 2026-11-02

首个 **实机跑通** 的版本:通过 SSH 连接 Steam Deck 逐项调试,登录、游戏库读取均已验证。

### 新增
- **授权码登录**:界面显示 Epic 授权页二维码 + 输入框,用户粘贴 `authorizationCode` 即可完成登录;支持直接粘贴整段 JSON 或网址,自动提取 32 位授权码
- 新增 `get_login_url` / `login_with_code` 两个 callable

### 变更
- **移除 device code 登录方案**。该方案能拿到 token,但 Epic 把授权码绑定到签发它的 client,
  Legendary 用启动器 client 兑换必然失败(`authorization_code_not_for_your_client`),属机制限制
- `list_games` 不再包含 Unreal Engine 内容(138 个游戏而非 162 项),并按已安装优先排序

### 修复
- 修复插件后端无法启动:`ModuleNotFoundError: No module named 'py_modules'`（Decky 不把插件目录加入 `sys.path`）
- 修复 `DECKY_SETTINGS_DIR` / `DECKY_RUNTIME_DIR` 常量名错误（应为 `DECKY_PLUGIN_*`）
- 修复 `CERTIFICATE_VERIFY_FAILED`:Decky sandbox 找不到 CA 证书，改为 certifi → 系统 CA → 降级三级兜底
- 修复 Legendary 二进制下载失败:`github.com` 不可达,改为「直连 → 镜像 → API 资产端点」多源尝试,每个源 10 秒快速失败
- 修复 `legendary auth --status` / `list-games` 命令不存在（正确为 `status` / `list`），旧命令会掉进交互式登录导致卡死
- 修复游戏标题显示成哈希值:`list --json` 的字段是 `app_title` 而非 `title`
- 修复 JSON 解析失败:`[Core] WARNING:` 日志混入 stdout 后按首个 `[` 切分导致解析崩溃,改为逐位置尝试合法 JSON 解码
- 修复 `_unload` 在初始化未完成时抛 `AttributeError`
- 前端登录按钮增加进行中状态,避免点击后无反馈

## [0.1.2] - 2026-11-02

### 新增
- 新增 `push` 到 `main` 分支时自动构建 + 打包验证（CI 健康检查，不发布）
- 发版时自动将 `package.json` 版本号同步为 tag 版本号，zip 文件名与 tag 保持一致
- `build_zip.py` 新增 `--version` 参数，供 CI 覆盖版本号

### 修复
- 修复 Release 中残留旧版本 zip 文件的问题（版本号不同步导致）

## [0.1.1] - 2026-11-02

### 修复
- 修复插件首次部署时卡在「加载中」的问题
  - 前端初始化改为并行执行，并为每个阶段增加独立超时兜底，避免后端调用阻塞导致界面无限等待
  - `check_environment` 增加异常保护，避免 `_resolve` 异常导致 callable 不返回
  - `auth_status` 的 `--status` 超时从 30 秒缩短至 15 秒
  - 子进程创建失败（文件不存在 / 无执行权限）统一转为 `LegendaryNotFound`，避免异常冒泡

## [0.1.0] - 2026-11-02

### 新增
- 首个正式发布版本
- Epic Games 登录（扫码 / 验证码 / 浏览器登录）
- 游戏库浏览（含封面图）
- 游戏下载（含进度、速度、ETA 显示）
- 添加到 Steam 启动
- 内置 Legendary 自动安装（无需 pip，适配 SteamOS 不可变文件系统）
- 日志导出功能，方便排错

[0.9.1]: https://github.com/AvalonO98/EpicDeck/compare/v0.9.0...v0.9.1
[0.9.0]: https://github.com/AvalonO98/EpicDeck/compare/v0.8.8...v0.9.0
[0.1.2]: https://github.com/AvalonO98/EpicDeck/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/AvalonO98/EpicDeck/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/AvalonO98/EpicDeck/releases/tag/v0.1.0
