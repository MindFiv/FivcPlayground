# Play 编排、场记与改本

**Date:** 2026-12-03
**Status:** 待审阅（修订版 v2）
**Scope:** 新增独立模块 `src/fivcplayground/plays/`，在现有 Agent 运行时之上增加 Play 编排层。v0 交付可执行的剧本、一场演出的调度、优化用场记，以及人审后的改本提案。不交付自动评测或自动接受。除本模块外不改动其他模块。

## 目标

让 Agent 能产出一份可执行的剧本，由运行时按依赖调度 Agent 场与指令场，并把每次演出记成可供后续改提示词、指令和剧本的账本。优化环停在「分析 → 提案 → 人批准 → 写回」。

## 决策

| 主题 | 选择 |
|------|------|
| 做法 | 独立 Play 层，叠在现有 Agent / Model 的公共抽象之上；只新增 `plays/` |
| 形状 | 有向无环图 |
| 开本 | 手写模板，或 Planner 直接生成已经拆好的简单 `PlayScript` |
| 场次 | `agent` 与 `instruction` |
| 指令 | plays 自持的 `PlayInstruction`，`kind` 为 `builtin` 或 `http` |
| Agent 引用 | 已注册 `agent_id`，或内联一份临时规格；二者互斥 |
| 会话 | 每场默认 `isolated`；可显式 opt-in `shared` |
| 控制流 | 就绪集并行；`PlayCue.when` 做分支；`PlayScene.join` 为 `any` 或 `all` |
| 复杂与或 | 拆成中间场。表达式里没有 `and` / `or` |
| 循环 | 不做。重复由 Planner 展开，或留在单个 Agent 场内部 |
| 数据流 | 固定 `SceneOutput` 信封 + 显式 `inputs` 绑定。不隐式管道，不自动合并上游 JSON |
| 场记 | `PlayRun` 保存解析后的输入和 `SceneOutput`、Cue 决策、指纹与成败。不复制 Agent 消息全量。读取时可截成摘要 |
| 改本 | Analyst 产出 `PlayPatch`，人批准后才写回 |
| 存储 | 先做文件仓库，接口按现有 Repository 模式做成异步 ABC |

## 词汇

| 概念 | 类型 | 含义 |
|------|------|------|
| 剧本 | `PlayScript` | 可版本化的图 |
| 场 | `PlayScene` | 一次 Agent 执行或一次指令执行 |
| 指令 | `PlayInstruction` | 由 plays 自己定义的一次确定性调用，`builtin` 或 `http` |
| 提词 | `PlayCue` | 从一场到另一场的边，可带条件 |
| 演出 | `PlayRun` | 按某个剧本版本的一次执行 |
| 场记 | `PlayTrace` | 从 `PlayRun` 派生的优化账本 |
| 改本 | `PlayPatch` | 待人审的结构化变更 |

包路径：`src/fivcplayground/plays/`。

「提词」在本设计里是一条**带条件的边**（edge + guard），不是戏剧里的一次性信号。以后不要按「信号」语义使用它。

## 非目标

- 演出过程中改剧本
- 循环、回边、`PlayGate`
- 逻辑计划编译器（AI 先写 `any_of` / `all_of` 树再展开）
- Skill 场、子 Play 场
- 完整布尔表达式语言、N-of-M 汇合、竞态取消
- 隐式「上一场输出就是下一场输入」，以及 `inherit: previous`
- 默认保存完整对话回放
- `cli` 指令：需要跑本地命令时走 Agent 场的工具，或以后单独加
- `mcp` 指令：需要 MCP 时走 Agent 场的工具，或以后单独加
- 引用 `tools.yaml` 里已配置的 MCP 服务器
- `SceneOutput` 携带 `files` / `images`
- 模型 token / 调用次数统计（`AgentRun` 目前没有该字段，见「场记」）
- RRSI 的泄漏审查、evolve set 评测、自动接受、剪枝
- 多进程共享的文件仓库

## 架构

```text
模板或 Planner Agent
        │ 产出并通过静态校验的 PlayScript
        ▼
PlayRuntime
  ├─ 按 PlayCue 调度 PlayScene
  ├─ agent 场：create_agent_async → run_async
  └─ instruction 场：plays 内置执行器，不经模型
        │
        ├─ AgentRun（现有仓库）
        └─ PlayRun + PlayTrace
                │
                ▼
         Analyst → PlayPatch → 人审 → 写回 AgentConfig 或 PlayScript
```

边界：

1. Play 运行时不替 Agent 决定是否调用工具。指令场由调度器直接执行。
2. Agent 场内部的工具调用仍记在 `AgentRun.tool_calls`。Play 场记只挂 `agent_run_id` 与 `agent_run_session_id`，需要明细时下钻。
3. 后端仍通过现有 `AgentBackend` 切换。Play 不绑定某一个框架的图 API。
4. Play **不依赖 `tools` 模块的运行时**（不取 `Tool`、不展开 `ToolBundle`、不复用 `tools.yaml`）。指令场由 plays 自己定义和执行；Agent 场的工具仍由 `AgentConfig.tool_ids` 决定，那是 agents 层的事。两者不互通。
5. Play 依赖的公共抽象只有：`AgentBackend` / `AgentRunnable` / `AgentConfig` / `AgentRun` / `AgentRunRepository` / `ModelConfigRepository` / `play` 自己的仓库 ABC。

三个适配缝，全部落在 plays 内：

| 缝 | 实现方式 |
|----|----------|
| Agent 执行 | `run_async(..., agent_run_id=, agent_run_session_id=, event_callback=)`；plays 自己生成 id，从 callback 的 FINISH 快照取 `status` / `error` / `reply` |
| 指令执行 | plays 内置注册表（`builtin`）与 `httpx` 调用（`http`） |
| Schema 校验 | `jambo.SchemaConverter.build` 生成 pydantic model 再校验，不引入新依赖 |

## 数据模型

标识符：`PlayScript.id`、`PlayScene.id` 匹配 `^[a-z][a-z0-9_]*$`。`PlayScript.version` 从 1 起的整数，由仓库在保存时分配。同一 `id` 的版本单调递增。

### PlayScript

| 字段 | 要求 |
|------|------|
| `id`, `version`, `description` | `description` 可空；`version` 由仓库分配 |
| `source` | `authored` 或 `planner`，默认 `authored`。见「静态校验」的门槛 |
| `scenes` | 至少一个 `PlayScene`，`id` 在剧本内唯一 |
| `cues` | `PlayCue` 列表，可空（单场剧本） |
| `input_schema` | 可选 JSON Schema，校验 `play.input` |
| `output` | 可选 `PlayInput` 列表。见「演出产出」 |
| `max_parallel` | 整数，默认 4，最小 1 |
| `timeout_seconds` | 可选，整场上限 |

### PlayScene

| 字段 | 要求 |
|------|------|
| `id` | 剧本内唯一 |
| `kind` | `agent` 或 `instruction` |
| `join` | `any` 或 `all`，默认 `any`。无入边时忽略 |
| `inputs` | `PlayInput` 列表，可空 |
| `session` | `isolated` 或 `shared`，默认 `isolated`。仅对 `kind: agent` 有意义 |
| `timeout_seconds` | 可选 |
| `retry` | 整数，默认 0。v0 最大接受 1 |
| `idempotent` | 布尔，默认 false。`retry > 0` 时必须为 true |
| `output_schema` | 可选 JSON Schema，校验 `output.structured` |

`kind: agent` 还要：

| 字段 | 要求 |
|------|------|
| `agent_id` | 与 `inline` 二选一 |
| `inline` | 临时规格，字段仅限 `model_id`、`tool_ids`、`skill_ids`、`system_prompt`、`response_format`、`description` |
| `query` | 字符串模板，用 `{{inputs.<name>}}` 引用已声明的输入 |

`inline.model_id` 必填：`create_model_async()` 拿到 `None` 会直接报 `Default model not found`。`output_schema` 与 `inline.response_format` 互斥——两者都驱动结构化输出，同时声明则静态校验拒绝。

`kind: instruction` 还要：

| 字段 | 要求 |
|------|------|
| `instruction` | 一份 `PlayInstruction` |

### PlayInstruction

`kind` 只有两种：

| 字段 | 要求 |
|------|------|
| `kind` | `builtin` 或 `http` |
| `timeout_seconds` | 可选。指令场自己计时，超时即本场失败 |

`kind: builtin`：

| 字段 | 要求 |
|------|------|
| `name` | plays 内置注册表里的名字。**不做点号导入，不解析任意模块路径** |
| `arguments` | JSON 对象。叶子是字面量，或字符串 `"{{inputs.<name>}}"` |

`kind: http`：

| 字段 | 要求 |
|------|------|
| `method` | HTTP 方法，默认 `GET` |
| `url` | 字符串模板 |
| `headers`, `query`, `body` | 可选，值可模板化 |
| `ok_status` | 整数列表，默认 2xx 全部算成功 |

内置注册表 v0 只出两个：`noop`（原样返回入参）与 `const`（返回 `arguments.value`）。注册表的价值是扩展点，真正的确定性调用走 `http`。

### PlayInput

| 字段 | 要求 |
|------|------|
| `name` | 场内唯一，匹配 `^[a-z][a-z0-9_]*$` |
| `from` | 路径，见下文 |
| `required` | 默认 true |
| `schema` | 可选 JSON Schema，校验解析后的值 |

### PlayCue

| 字段 | 要求 |
|------|------|
| `from_scene`, `to_scene` | 必须是本剧本的场 id，且不能相同 |
| `when` | 可空。空表示恒真 |

`when` 只有比较，没有布尔组合：

| 字段 | 要求 |
|------|------|
| `path` | 路径。**只能是 `play.input.*` 或 `from_scene.output.*`**，见「静态校验」 |
| `op` | `eq`、`neq`、`gt`、`gte`、`lt`、`lte`、`exists`、`not_exists` |
| `value` | `exists` / `not_exists` 不需要；其余必填 |

比较不做类型强制转换。`eq` / `neq` 使用 JSON 相等。数值比较要求两边都是数字。路径缺失、值为 null，或类型不符合：`when` 为假，并在场记里记下 `missing` 或 `type_mismatch`。这不使来源场失败。

`when.path` 限定在 `from_scene` 是有意的：边被求值的那一刻，只有 `from_scene` 的输出是确定的。指向并行场或后继场没有可定义的语义。

## 数据流

每场成功结束后，向本场 `PlayRun` 写入一份 `SceneOutput`：

| 字段 | 含义 |
|------|------|
| `text` | 文本 |
| `structured` | JSON 对象 |
| `meta` | 传输相关的元信息，建议字典型（如 `status`、`duration`） |
| `structured_source` | `native` / `parsed` / `raw`，表示 `structured` 是原生对象还是从文本猜出来的 |

这是运行时唯一的场间信封。下游看不到上游的 `AgentRun`、指令的原始返回值或整个上下文。

`files` / `images` 不在此列：Agent 后端目前不填 `reply.files` / `reply.images`，指令场也产不出，留着只会变成一批永远为空的字段。

路径只允许：

- `play.input`
- `play.input.<点分字段>`
- `scenes.<scene_id>.output.text`
- `scenes.<scene_id>.output.structured`
- `scenes.<scene_id>.output.structured.<点分字段>`
- `scenes.<scene_id>.output.meta.<点分字段>`

`structured` 中间某一段不是对象时，路径视为缺失。

绑定规则：

1. 引用 `scenes.X` 时，X 必须是本场沿 `PlayCue` 的传递前驱。不能读自己、后继，也不能读可能与自己并行的场。
2. 必填路径缺失：本场失败，不执行 Agent 或指令。
3. 选填路径缺失：值是 JSON `null`。
4. 模板里对象和数组按 JSON 插入；`null` 插入 `null`；`text` 按原文插入。
5. 输入带 `schema` 时，解析后立即校验，失败则本场失败。

模板语法：

- `query`、`url`、`headers`、`query`、`body` 支持内联替换（`"prefix-{{inputs.a}}"`）。
- `builtin.arguments` 只支持**整值替换**：叶子必须恰好是 `"{{inputs.<name>}}"` 才替换，否则按字面量处理。
- 需要在文本里写 `{{` 时用 `{{{{` 转义。不含占位符的文本原样使用。

产出规则：

- **Agent 场**：`reply.text`、`reply.structured` 原样进入 `SceneOutput.text` / `structured`。声明了 `response_format` 或 `output_schema` 时，`structured` 必须是通过校验的对象；缺失或不符则本场失败。两者都没声明时，`structured` 允许为空对象，下游若要稳定数据，只能绑定 `text`。`structured_source` 为 `native`。成败判定看 FINISH 快照的 `status` / `error`，**不看 `run_async` 的返回值**——它在结构化解析失败时会静默返回空内容。
- **Builtin 指令场**：返回值是 str 时写 `text`；是对象时作为 `structured`（`native`）；是数组时包成 `{"items": [...]}`；是数字、布尔时包成 `{"value": ...}`；其他不可 JSON 化的值使本场失败。
- **HTTP 指令场**：响应的 JSON 对象 body 作为 `structured`（`native`）；非 JSON body 写 `text`，`structured` 为 `{"raw": "<文本>"}`（`raw`）。`meta` 记 `status` 与 `duration`。`status` 不在 `ok_status` 内时本场失败。
- 所有场的 `output_schema` 只校验 `structured`。

`join` 不合并数据。汇合场要使用多场结果时，在自己的 `inputs` 里分别绑定。

演出产出：

- 剧本写了 `output` 绑定时，`PlayRun.output` 是按这些绑定解析出的对象。绑定规则与 `PlayInput` 相同：必填路径的场被 `skipped` 时，演出 `failed`。
- 没写 `output` 且恰好有一个终端场时，`PlayRun.output` 等于该场的 `SceneOutput`。终端场是没有出边的场。该终端场被 `skipped` 时，演出 `failed`，`output` 为空。
- 没写 `output` 且终端场不是一个：静态校验失败，拒绝开演。

`play.input` 是 JSON 对象。剧本有 `input_schema` 时，开演前校验，失败则不创建执行中的场。

## 调度

场状态：`pending`、`ready`、`running`、`succeeded`、`failed`、`skipped`。

边状态：`pending`、`fired`、`skipped`。

演出状态：`running`、`succeeded`、`failed`、`cancelled`、`timed_out`。

1. 没有入边的场在开演时进入 `ready`。
2. 同一时刻处于 `running` 的场不超过 `max_parallel`。就绪场按 `scenes` 数组中的顺序启动。
3. 一场成功后评估它的出边。`when` 为真则边 `fired`，为假则边 `skipped`。
4. 一场被跳过时，它的所有出边都是 `skipped`。
5. 跳过沿出边传递，直到没有新的场被标成 `skipped`。
6. `join: any`：至少一条入边 `fired`，并且下面的数据等待也满足，才进入 `ready`。随后才 `fired` 的入边不重新启动它。
7. `join: all`：每条入边都已经是 `fired` 或 `skipped`，且至少一条 `fired`，并且数据等待也满足，才进入 `ready`。
8. 所有入边都是 `skipped` 的场进入 `skipped`，不执行。
9. 数据等待：`inputs` 引用的每一场都已经是 `succeeded` 或 `skipped`。被引用的场仍未结束时，本场保持 `pending`，即使 `join` 已经满足。被引用的场是 `skipped` 且该输入为必填：本场 `failed`。选填输入则解析为 `null`，本场可以继续。
10. 一场失败并耗尽 `retry`：不再调度新场。已经在跑的场不抢占，让它们自然结束，并照常写入各自的 `SceneRun`。这些迟到结果不参与 `PlayRun.output`。`PlayRun` 为 `failed`。
11. `retry` 使用同一次解析好的输入重跑本场。`isolated` 场重试时换一个新的 `agent_run_session_id`，避免读到上一次失败的记录。
12. 超时记为该场失败。未设置超时则不主动超时。

第 8 条与第 9 条的优先级：**先判 `skipped`**。一场如果所有入边都被跳过，它的状态就是 `skipped`，不因为「绑定了被跳过上游的必填输出」而变成 `failed`——`failed` 只在场已经进入 `ready`、开始解析输入之后才产生。

`join: any` 不会取消已经在跑的其他场。另一条 if/else 支线若其入边被标成 `skipped`，那条支线的场会按第 8 条被跳过，因此不会启动。

`join: any` 有个自相矛盾的组合要注意：如果本场绑定的必填输入正好来自那条迟到的边，它会在数据等待里失败。别这样写剧本；静态校验发现 `join: any` 的场绑定了非首条 `fired` 边的上游时不报错，但会在 `PlayTrace` 里留下记录，便于事后发现。

`session: shared` 的场必须串行。同一 session 下所有已结束的 run（含 FAILED）都会拼进后续 prompt，两个 shared 场并行跑会让结果依赖完成顺序。实现上给每场演出一把共享锁，shared 场在启动前申请、结束释放；并行度因此下降，这是可接受的代价。`shared` 与 `retry > 0` 在 v0 互斥（静态校验拒绝）。

整场超时（`PlayScript.timeout_seconds`）：取消所有在跑的场，`PlayRun` 记为 `timed_out`。按第 10 条的措辞处理迟到结果。

取消：`PlayRuntime` 提供独立的取消入口，取消在跑的场并把 `PlayRun` 记为 `cancelled`。`stream_async` 已经处理 `CancelledError` 并把 `AgentRun` 落成 FAILED，所以 agent 场不需要额外处理。

`PlayRun` 增量落盘：每场结束写一次快照（agent 场在 FINISH 之后写）。进程中断时保留最后一次快照，状态停在 `running`，由读取方按「未完成」处理。

图必须无环。静态校验拒绝回边。

## 静态校验

开演和接受 Planner 产物前运行。失败时返回全部错误，不启动场：

- 标识符合法，场 id 唯一，输入名在场内唯一
- Agent 场恰好有 `agent_id` 或 `inline` 之一；`agent_id` 能在 Agent 配置仓库解析
- `inline.model_id` 必填，且能在 Model 配置仓库解析
- `output_schema` 与 `inline.response_format` 不同时出现
- 指令场 `instruction.kind` 为 `builtin` 或 `http`；`builtin.name` 在 plays 注册表内
- `builtin.arguments`、`http` 各模板字段、`query` 里的 `{{inputs.<name>}}` 都有对应输入
- Cue 的两端存在、不是自环；从任意场沿 Cue 出发不能回到自己
- 每个非入口场至少有一条入边
- 数据路径指向传递前驱，或指向 `play.input`
- `when.path` 指向 `play.input` 或本 Cue 的 `from_scene.output`
- 多个终端场时必须声明 `output`
- `retry` 为 0 或 1；`retry > 0` 时 `idempotent` 必须为 true
- `session` 为 `isolated` 或 `shared`；`shared` 不能与 `retry > 0` 同时出现
- `max_parallel` ≥ 1
- `when.op` 与 `value` 的组合符合上一节
- `source: planner` 的剧本不得含 `http` 指令场

最后一条是有意的门槛。`http` 指令场能让剧本向任意地址发请求，而 Planner 产出的剧本是静态校验通过就直接开演的，中间没有人。v0 规定：**Planner 只能产 `agent` 与 `builtin` 场**，`http` 必须手写。以后若要放开，加 allowlist，别直接删这条。

Planner 生成失败时，把这份错误列表交回 Planner 再生成。v0 最多再试 3 次。三次后仍非法则这次开本失败，不执行。

## 存储与接口

沿用异步 Repository。文件实现的布局：

```text
~/.fivcplayground/plays/
├── scripts/<script_id>/<version>.yaml
├── runs/<play_run_id>.json
└── patches/<patch_id>.json
```

`PlayScriptRepository`：

- `create_async(script)` 分配 `version`（首次为 1）并落盘，返回带 version 的剧本。Planner 产物与手写模板都走这条。
- 按 `(id, version)` 读取、列出。
- `save_async(script)` 只用于追加新版本；已存在的 `(id, version)` 直接失败。

`PlayRunRepository` 保存完整 `PlayRun`，内嵌每场 `SceneRun`。`SceneRun` 包含：场 id、kind、状态、起止时间、解析后的输入、`SceneOutput`、错误、`retry` 次数、`session` 模式。Agent 场另存 `agent_run_id`、`agent_run_session_id` 和实际使用的规格摘要（注册 id，或内联规格的规范 JSON）。指令场另存 `instruction` 的规范 JSON。

`PlayPatchRepository` 保存提案及审阅状态。

开演时计算 `harness_fingerprint`：对下列内容做 SHA-256，键排序、UTF-8、无多余空白的规范 JSON：

1. 剧本本身
2. 每场解析到的配置：注册 Agent 场用仓库里的 `AgentConfig`，内联场用 `inline` 对象，指令场用 `instruction` 对象
3. 上述 `AgentConfig` / `inline` 引用的 `ModelConfig`（去掉 api key 等敏感字段）
4. 按场 id 排序的 `tool_id`、`skill_id` 列表

指纹不包含工具实现源码，也不包含指令底层服务或 API 的版本——这是已知盲区。

模型配置必须进指纹：调温度是最常见的实验变量，指纹不变的话场记就无法解释结果漂移。

运行时可选事件回调，事件为 `start`、`scene_start`、`scene_finish`、`cue`、`finish`。回调拿到当时的 `PlayRun` 快照。Agent 场内部的流式事件仍走现有 `AgentRunEvent`，Play 不转发 token 流。

## 场记

`PlayTrace` 是一场已结束 `PlayRun` 的只读视图，不另存一套会漂移的副本。查询场记时由 `PlayRun` 投影出：

- `script_id`、`script_version`、`source`、`harness_fingerprint`
- 演出状态、总耗时、各场耗时
- 每场：kind、`session`、规格摘要、输入、`SceneOutput`、`structured_source`、状态、错误、`agent_run_id` + `agent_run_session_id` 或 `instruction`
- 每条 Cue：`when` 结果与 `missing` / `type_mismatch` / `fired` / `skipped`
- 可选标签：`succeeded` 或失败类别。v0 只存调用方传入的标签，不自动分类

不记「模型调用次数」：`AgentRun` 没有 usage / token / 模型调用计数字段，从事件回调也拿不到。要记这一列只能改 `AgentRun`，v0 不做。场级耗时已经足够定位瓶颈。

默认投影包含完整的解析输入和 `SceneOutput`。调用方要摘要视图时，文本截断到 2000 个字符，`structured` 只保留键和值的类型。截断发生在读取侧，落盘的 `PlayRun` 仍保留解析结果。`PlayRun` 落盘时可配置 `max_output_chars`，超过则按摘要形态保存，避免上游长文本被每个下游场重复存一遍。

## 改本

`PlayPatch`：

| 字段 | 要求 |
|------|------|
| `id` | UUID |
| `target` | `agent_config`、`play_script`、`instruction` 之一 |
| `target_id` | Agent id，或 `script_id` |
| `base_version` | 目标剧本的版本。`target` 为 `play_script` 时必填 |
| `base_digest` | 提案时目标文档规范 JSON 的 SHA-256。应用前重算比对 |
| `hypothesis` | 这条改动要验证的判断 |
| `diff` | RFC 6902 JSON Patch |
| `evidence_run_ids` | 至少一个 `PlayRun` id |
| `status` | `proposed`、`approved`、`rejected`、`applied`、`stale` |
| `review` | 可空。`reviewer`、`decided_at`、`note` |

`instruction` 表示修改某个 `PlayScene.instruction` 的字段，或某份 `AgentConfig.tool_ids`。目标文档仍是 Agent 配置或剧本，`target` 只说明提案意图。

状态只允许 `proposed → approved|rejected|stale`，以及 `approved → applied|stale`。`rejected`、`applied`、`stale` 不可再迁移。

`base_digest` 是「应用前文档已被另一次写入改变就失败」这条规则的实现依据。没有它，文件仓库的整文件覆写会让两条并发的改本互相静默覆盖。

patch 的作用域是规范 JSON：`AgentConfig` 用 `model_dump(mode="json")` 去掉 computed 字段（`name`），应用后 `model_validate` 校验；剧本用其规范 JSON 形态，应用后跑静态校验。

应用规则：

- `agent_config`：对当前 `AgentConfig` 应用 patch，校验后经 `AgentConfigRepository` 保存
- `play_script`：对 `base_version` 指定的版本应用 patch，静态校验通过后由仓库分配成下一个 version
- 应用前重算目标文档的 `base_digest` 并与提案比对，不一致则置 `stale`，不改动任何文档，不部分写入

Analyst 是一个普通 Agent 场或独立调用，输入是若干 `PlayTrace` 投影，输出必须符合 `PlayPatch` 的结构。v0 不内置自动调用；库提供保存提案和应用已批准提案的接口。

## 与 RRSI 的对应

| RRSI | v0 |
|------|----|
| 读取执行记录并分析 | Analyst 读 `PlayTrace` |
| 提出 harness 编辑 | `PlayPatch.diff` |
| 编辑前的泄漏审查 | 由人审承担；开本一侧由 `source: planner` 的指令门槛兜住 |
| 在固定题集上评测 | 不做 |
| 按噪声、成本和剪枝决定去留 | 不做 |

以后若接自动接受，评测对象是新版本 `PlayScript` 或更新后的 `AgentConfig`，不改调度器。

## 分步实现

1. **骨架。** 类型、静态校验、`PlayScript` 文件仓库。能加载一份手写剧本并拒绝非法图。
2. **演出。** 调度、绑定、Agent 场、`builtin` / `http` 指令场、失败与一次重试、`PlayRun` 落盘（含增量与取消）。
3. **场记。** 从 `PlayRun` 投影 `PlayTrace`，含 Cue 决策和指纹。
4. **开本。** Planner 用结构化输出产生 `PlayScript`，校验失败则带错误再试，最多 3 次。
5. **改本。** `PlayPatch` 的保存、批准/拒绝、过期判定，以及批准后的写回。

第 4 步和第 5 步依赖前三步，彼此不依赖。实现计划按这五步拆开，每步一份 plan。

## 测试

- 两场并行：互不依赖的场可以同时处于 `running`，且不超过 `max_parallel`
- `when` 为假的支线场状态是 `skipped`，其 Agent 或指令不被调用
- `join: all` 在两条前驱都成功后才启动汇合场；`join: any` 在第一条 `fired` 后启动一次
- 汇合场只拿到自己绑定的字段，拿不到未绑定的上游字段
- 所有入边都被跳过的场是 `skipped`，即使它绑定了被跳过上游的必填输出（规则 8 优先于规则 9）
- 必填路径缺失、`output_schema` 不符、`builtin` 返回不可序列化值、`http` 状态码不在 `ok_status`：该场 `failed`，后续场不再启动
- `builtin` 返回对象时 `structured` 保真，`structured_source` 为 `native`
- `http` 返回非 JSON body 时 `text` 有值、`structured` 为 `raw`、`meta.status` 有值
- `http` 场超时被取消，该场 `failed`，进程不残留
- 数据路径指向非前驱：静态校验失败
- `when.path` 指向并行场：静态校验失败
- 有环、多个终端却没有 `output`、Agent 场同时写了 `agent_id` 和 `inline`：静态校验失败
- `source: planner` 的剧本含 `http` 场：静态校验失败
- `retry > 0` 但 `idempotent` 为 false：静态校验失败
- `session: shared` 且 `retry > 0`：静态校验失败
- 两个 `session: shared` 的场不会同时处于 `running`
- Agent 场的 `agent_run_id` 与 `agent_run_session_id` 能在 `AgentRunRepository` 找到；`isolated` 场每次尝试的 session id 不同
- 指令场不调用模型
- 指纹随剧本、`AgentConfig`、`ModelConfig` 变化
- 整场超时把 `PlayRun` 记为 `timed_out`；取消记为 `cancelled`
- `PlayPatch` 在 `approved` 之前不能写回；`base_digest` 不符时置 `stale` 且目标文档不变；应用后的剧本版本是 `base_version + 1`

## 成功标准

- 一份手写的 `PlayScript` 能按 DAG、条件提词和 `any`/`all` 演完，Agent 场与 `builtin` / `http` 指令场都可用
- 一场演出能还原出剧本版本、指纹、每场输入输出、每条 Cue 的判定
- Planner 产出的剧本在非法时不会开演，且不会带上 `http` 指令场
- 未批准的改本不会修改 Agent 配置或剧本
- `plays/` 之外没有文件被改动

## 修订记录（v1 → v2）

- 场次从 `agent` / `tool` 改为 `agent` / `instruction`；新增 `PlayInstruction`，`kind` 为 `builtin` / `http`
- 去掉对 `tools` 模块运行时的依赖、bundle 展开与 `tools.yaml` 复用；`cli` / `mcp` 传输列入非目标
- 新增 `PlayScene.session`（`isolated` / `shared`）与共享锁、重试换 session 规则
- 新增 `PlayScene.idempotent`，收紧 `retry`
- `SceneOutput` 去掉 `files` / `images`，新增 `meta`、`structured_source`
- 补全 Agent 场的执行契约（id 自行生成、经 `event_callback` 判成败）、`inline.model_id` 必填、`output_schema` 与 `response_format` 互斥
- 补 `PlayRun` 状态机、取消、整场超时、增量落盘
- 明确规则 8 优先于规则 9；`when.path` 限定 `from_scene`
- 场记去掉模型调用次数；指纹补 `ModelConfig`、`skill_ids`、指令对象
- `PlayPatch` 加 `base_version`、`base_digest`、`stale`、`review`；明确 patch 作用域为规范 JSON
- 新增 `PlayScript.source` 与 Planner 的 `http` 门槛
- 仓库负责分配 `version`，补 `create_async`
