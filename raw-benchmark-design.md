# 顶尖工具设计与效率标准对标（Linear / Notion / Raycast）

> 用途：AI 外贸工作台（单文件网页、简洁高效）对标升级。只吸收机制，不抄素材、商标、配色原样、文案。
> 查证方式：2026-12-16 browser.search 公开资料；多为第三方拆解，非官方规格，数字标“拆解称”。查不到写未核。

## 一、Linear

### 1. 命令面板（Cmd+K）
- Cmd+K 是全能入口：导航、执行动作、搜索都在一个面板，模糊搜索一切；界面 chrome 因此可以安静，因为负载由 Cmd+K 承担。出处：https://blakecrosley.com/guides/design/linear ；http://soidesmax.com/blog/linear-dashboard-design-teardown-2027
- 面板/右键菜单/工具栏暴露同一套动词、同名、同快捷键，学一处处处通。出处：https://github.com/samuraizac/web-ui-mastery/blob/HEAD/skills/web-ui-mastery/references/designers/karri-saarinen.md

### 2. 键盘优先与快捷键体系
- 单键助记：C 新建、S 状态、P 优先级、A 指派；两键序列 G→I 跳收件箱，像小语法可组合。出处：https://blakecrosley.com/guides/design/linear ；http://soidesmax.com/blog/linear-dashboard-design-teardown-2027
- 快捷键可发现：右键菜单里每项旁边印着键，鼠标用户在点之前就学会；不劫持浏览器自有键（Cmd+L/T/数字）。出处：http://soidesmax.com/blog/linear-dashboard-design-teardown-2027 ；https://github.com/samuraizac/web-ui-mastery/blob/HEAD/skills/web-ui-mastery/references/designers/karri-saarinen.md

### 3. 响应速度标准
- 拆解称交互 <100ms 感知、加载 <200ms、视图切换 <100ms；动效 120–180ms，只作状态反馈不拖人。出处：https://blakecrosley.com/guides/design/linear ；http://soidesmax.com/blog/linear-dashboard-design-teardown-2027
- 机制：本地优先（浏览器 IndexedDB 为 UI 数据源）+ 乐观更新（先改本地、后台同步、失败才回滚）+ 骨架屏代替转圈 + 无整页刷新。出处：https://news.herich.cloud/reader?u=https%3A%2F%2Fperformance.dev%2Fhow-is-linear-so-fast-a-technical-breakdown ；http://soidesmax.com/blog/linear-dashboard-design-teardown-2027

### 4. 视觉层级与排版密度
- 高密度不压迫：一行塞标题/状态/优先级/负责人/标签/项目/周期，元数据用弱色、悬停才露操作；4px 网格、行高 32/40px 节奏。出处：http://soidesmax.com/blog/linear-dashboard-design-teardown-2027 ；https://github.com/samuraizac/web-ui-mastery/blob/HEAD/skills/web-ui-mastery/references/designers/karri-saarinen.md
- 层级靠克制：近黑中性色阶分层、一个强调色只作标点（状态/优先级），颜色=含义不是装饰；一字体多字重、等宽只给数字代码。出处：https://oh-my-design.kr/design-systems/linear.app ；https://noirbook.org/topics/visual-design

### 5. 空状态
- 不装饰空状态，而是消灭它：新工作区预置示例项目/周期/任务，用真实内容教学；真空时短句+单个下一步动作。出处：https://www.decryptd.co/linears-onboarding-skips-the-empty-state-problem ；https://www.shaheermalik.com/blog/linear-onboarding-ux-design-case-study

### 6. 新手引导（渐进披露）
- 强默认代替配置向导：落地即能用，1 分钟内做第一个核心动作；引导清单是做任务（新建、用 Cmd+K、设优先级、完成），每项 ≤30 秒量级，先教命令面板再填内容。出处：https://www.shaheermalik.com/blog/linear-onboarding-ux-design-case-study ；https://supademo.com/blog/in-app-onboarding ；https://releaselens.org/blog/saas-onboarding-teardown/

### 7. 移动端适配
- 桌面侧边栏与移动底部栏是同一组主视图（收件箱/任务/项目）换形态，结构不变；底部 ≤5 项、一击可达，手势跟平台惯例。出处：https://www.orbix.studio/blogs/mobile-app-ux-design-guide ；https://www.orbix.studio/blogs/cross-platform-ux-design

## 二、Notion

### 1. 命令面板（Cmd+K）
- Cmd+K/Cmd+P 是 Quick Find，偏搜索找页面，不是动作面板——这是它的短板，Linear 用户会期待动作却只得到导航。出处：https://www.setproduct.com/blog/command-palette-ui-design-guide
- 真正的面板在编辑器内：`/` 斜杠菜单锚定光标处，输入即过滤（/h1、/todo），上下键+回车，命令集只给当前上下文能用的。出处：https://interfacelineage.com/slash-menu ；https://tutorialscenter.com/notion/keyboard-shortcuts-and-slash-menu

### 2. 键盘优先与快捷键体系
- 三套并行、殊途同归：斜杠菜单、Markdown 记号（`# `、`- `、`[] ` 打完空格即变块）、快捷键（Ctrl+K 搜索、Ctrl+D 复制块、Tab 缩进、@ 提及、[[ 链页面）。出处：https://tutorialscenter.com/notion/keyboard-shortcuts-and-slash-menu
- 每项带小图+一句说明（如“大标题”），靠认不靠记命令名；关键词别名多（/h1、/title、/big 同达）。出处：https://interfacelineage.com/slash-menu ；https://dev.to/dev48v/i-rebuilt-notions-slash-menu-in-70-lines-of-javascript-2n9i

### 3. 响应速度标准
- Notion 官方/拆解的量化速度标准：未核（本次检索未见可引的 ms 级标准；其长板不在速度）。通用面板标准可借：空查询先给最近+建议、无结果给出口（清查询/放宽）。出处：https://www.setproduct.com/blog/command-palette-ui-design-guide

### 4. 视觉层级与排版密度
- 块模型：每行一个带类型的块，样式由类型派生；侧边栏可拖宽、Cmd+\ 折叠、悬停左缘浮出预览，分组收藏/团队区在前、共享/私人后，行悬停露操作。出处：https://dev.to/dev48v/i-rebuilt-notions-slash-menu-in-70-lines-of-javascript-2n9i ；https://www.setproduct.com/blog/sidebar-navigation-ui-design
- 密度取向与 Linear 相反：低密度、留白、文档感，靠标题层级和块间距分层，不靠一行塞满元数据。出处：https://releaselens.org/blog/saas-onboarding-teardown/（近空工作区、像干净文档编辑器）

### 5. 空状态
- 空页只给一句提示“按 / ”类单动作；新工作区不给白纸，给模板画廊+带样本数据的成品页（项目跟踪带样本记录），空状态当演示不当占位。出处：https://skillmd.com/skills/intense-visions/ux-empty-states ；https://userpilot.com/blog/saas-ux-design/
- 反面：模板太精致会吓退新手（“这是给比我有条理的人的”），窄而具体的模板留存更好。出处：https://am-ri.com/web/teardowns/onboarding/notion-first-run

### 6. 新手引导（渐进披露）
- 先问用途/角色再分流模板，先借别人的结构再自己发明；复杂能力（数据库/集成）在用户建立基础流程后才浮现，激活看“首会话建并编辑一页”不看走完导览。出处：https://am-ri.com/web/teardowns/onboarding/notion-first-run ；https://releaselens.org/blog/saas-onboarding-teardown/ ；https://thequietbrief.com/notion-onboarding-teardown/

### 7. 移动端适配
- 多列在移动端按左到右纵向堆叠，桌面左上=移动首屏，最重要的放左上；宽表/看板在窄屏横滚，是已知坑，移动优先页避开。出处：https://grasp.study/courses/0f01f4a1-8f49-4ed7-8c9e-e6753d1db1eb/modules/98a6c365-9aaf-4a86-8ffc-5e21fd78cf3b/lessons/58b87caf-0309-4473-8a80-663043c963a9
- 移动端新版顶部标签栏（Home/AI/Inbox 等）一滑切换，绕开侧边栏深挖，减少点按数。出处：https://matthiasfrank.de/en/notion-updates/new-tabbed-mobile-navigation/

## 三、Raycast

### 1. 命令面板（Cmd+K）
- 面板即产品本体：一个全局快捷键（⌥+Space 类）→打 3 字符→回车，模糊搜全部命令/扩展/文件；最近命令置顶、别名一词直达、⌘1–9 收藏直达。出处：https://builtux.com/raycast-command-bar-ux-keyboard-first-navigation-2026/ ；https://github.com/automaat/sybra/blob/HEAD/docs/ux-research.md
- 两级渐进披露：回车=最可能的主动作，Cmd+K 在选中项上滑出次级动作面板（复制链接/编辑/配置），主次不混排。出处：https://builtux.com/raycast-command-bar-ux-keyboard-first-navigation-2026/

### 2. 键盘优先与快捷键体系
- 快捷键印在结果行内（⌘1、⌘2），不在 tooltip/文档里藏；按修饰键分组、助记（⌘⇧F=Finder 类）、跟平台惯例。出处：https://blakecrosley.com/guides/design/raycast
- 扩展只有四种原语（List/Grid/Detail/Form），每种都自带动作面板和快捷键，第三方也长得像原生。出处：https://github.com/automaat/sybra/blob/HEAD/docs/ux-research.md

### 3. 响应速度标准
- 拆解称：启动 <50ms、50ms 是感知门槛当硬约束；另一拆解称 16ms 帧预算（60fps）、本地内存索引、模糊匹配 <2ms、固定行高免重排。出处：https://blakecrosley.com/guides/design/raycast ；https://builtux.com/raycast-command-bar-ux-keyboard-first-navigation-2026/
- 机制：预加载索引+激进缓存、先出 UI 后异步补数据、重操作骨架屏；本地过滤同步走、网络不挡列表。出处：https://blakecrosley.com/guides/design/raycast ；https://www.jsbits.com/frontend-design/design-a-command-palette

### 4. 视觉层级与排版密度
- 三级权重：命令面板最重、列表项带元数据+快捷键次之、控件最轻；4px 基准、固定行高保证可预测。出处：https://ego.cx/resources/global-brands/raycast/design.md ；https://builtux.com/raycast-command-bar-ux-keyboard-first-navigation-2026/
- 工具感不冷：空状态俏皮文案/成就小动效加个性，但零性能代价才加。出处：https://blakecrosley.com/guides/design/raycast

### 5. 空状态
- 以俏皮空状态+文案作个性点（拆解提及，无具体文案样本）；空查询给最近+建议是面板通用标准。出处：https://blakecrosley.com/guides/design/raycast ；https://www.setproduct.com/blog/command-palette-ui-design-guide
- Raycast 专属空状态文案/插画规格：未核。

### 6. 新手引导（渐进披露）
- 核心机制是动作面板两级披露（主动作回车、次动作 Cmd+K 才露），新手只学一条手势、深度后长。出处：https://builtux.com/raycast-command-bar-ux-keyboard-first-navigation-2026/
- 首次启动导览/清单细节：未核（本次检索未见可引拆解）。

### 7. 移动端适配
- iOS 版定位是桌面伴侣不是启动器替代：只搬 essentials（AI 对话/笔记/快捷链接/片段），首页为速度设计、收藏置顶，靠小组件/快捷指令/操作按钮从系统各处进，云同步接力。出处：https://www.rayca.st/blog/raycast-for-ios ；https://www.producthunt.com/p/raycast/raycast-for-ios
- 教训：移动端不复制桌面全功能，只留高频捕获与一击直达。Android 版：未核（检索称未宣布，https://netizenschoice.com/raycast-ios-review-2026-ai-chat-custom-keyboard-notes-and-pricing-tested ）。

## 四、给 AI 外贸工作台（单文件网页）的落地清单

按性价比排序，前 5 条单文件内可直接做：

1. **Cmd/Ctrl+K 全能面板**：搜客户/产品/工具+执行动作（新建询盘、生成报价、跳国家页）合一；空查询给最近使用+常用建议，无结果给“新建客户/放宽搜索”出口；上下键+回车、Esc 关、打开即聚焦。机制源 Linear/Raycast，见上。
2. **乐观更新+本地优先**：所有增删改先改 localStorage 并立刻渲染，后台再同步/导出，失败才提示回滚；本地操作零转圈，骨架屏只给真等待（AI 生成）。目标交互 <100ms 感知。机制源 Linear。
3. **单键助记+行内印键**：非输入态 N 新建客户、Q 报价、/ 搜索、? 快捷键表；菜单/按钮旁印键；不劫持浏览器键。机制源 Linear/Raycast。
4. **密度与层级**：客户列表一行塞公司/国家/状态/最近联系/金额，元数据弱色、悬停露 WA/邮件/报价动作；4/8px 间距阶梯、行高 36–40px、一个强调色只标状态与主动作，正文 13–14px、元数据 12px。机制源 Linear（字号阶梯参考 https://medium.com/@iosapps/how-to-design-a-web-app-that-looks-like-linear-step-by-step-guide-practical-examples-e79ec34b559b ，为仿作建议非官方）。
5. **空状态消灭法**：首次打开预置 3 条示例客户（标“示例，可删”）+一条带快捷键的任务提示；每个空列表=一句说明+一个主按钮+一个次链接（导入/看示例）。机制源 Linear/Notion；空状态五件套参考 https://www.davis-company.com/empty-state-design-best-practices-9-examples-that-turn-blank-screens-into-conversions/
6. **渐进披露**：首屏只露客户/报价/工具三主线，高级筛选、批量、模板在选中客户后或 Cmd+K 次级面板里露；引导=3 个真任务清单（加第一个客户→生成报价→发 WA），不做遮罩导览。机制源三家共识。
7. **移动端**：<768px 侧边栏收起，底部 3–4 标签（客户/报价/工具/我的）与桌面同结构；多列纵向堆、最重要的放最上；触控目标 ≥44px；宽表改卡片列表不横滚。机制源 Linear/Notion；44/48px 标准出处 https://maniruzzamanjubayer.com/blog/mobile-app-ui-design
8. **斜杠/记号输入（可选）**：备注/跟进输入框支持 `/报价`、`/样品`、`/交期` 插入模板，锚定光标过滤。机制源 Notion。

## 五、未核清单
- Notion 量化速度标准、Raycast 空状态具体规格与首次导览、Raycast Android 计划：未核。
- 各家 ms 数字均为第三方拆解称，非官方公布规格；落地时以自测（面板打开、列表渲染、保存反馈计时）为准。
