# 多 Provider LLM 与可观测性需求文档

## 背景

当前 `agents/s01` 到 `agents/s12` 以及 `s_full` 都直接依赖 Anthropic SDK，调用形态为 `client.messages.create(...)`，并使用 Anthropic 的 `tool_use/tool_result` 内容块格式。  
这导致：

- Provider 固定在 Anthropic 协议
- 环境变量命名以 Anthropic 为中心（`ANTHROPIC_*`, `MODEL_ID`）
- 没有统一链路级可观测性（调用耗时、成功率、模型/Provider 维度）

## 目标

1. 增加多 Provider 支持：`anthropic`、`openai`、`gemini`、`glm`、`minimax`、`deepseek`
2. 统一环境变量：
   - `LLM_PROVIDER`
   - `LLM_BASE_URL`（可选）
   - `LLM_API_KEY`
   - `LLM_MODEL`
   - `LLM_TEMPERATURE`
   - `LLM_MAX_TOKENS`
3. 引入可观测性能力，优先集成 Langfuse
4. 保持现有 agent loop 与工具协议尽量不变，避免破坏教学主线

## 非目标

- 不重写 s01-s12 的教学逻辑
- 不改动工具定义与工具执行流程
- 不引入复杂部署依赖（如独立 tracing collector）

## 关键约束

- 现有代码基于 Anthropic block 结构处理工具调用，兼容层必须做消息双向转换
- 兼容旧环境变量，避免历史用户配置立刻失效
- 缺失可选依赖时应降级而不是崩溃

## 方案对比

### 方案 A：每个脚本内写 Provider 分支

- 优点：改动直观、单文件可读
- 缺点：13 个脚本重复逻辑，维护成本高，后续扩展困难

### 方案 B：统一 LLM 适配层 + 统一消息格式转换（推荐）

- 优点：一次实现、全局复用；脚本仅保留配置注入与调用；便于加入 observability
- 缺点：需要设计适配层对象，初次开发工作量略高

### 方案 C：强制切换到某个中间框架（如 LiteLLM）

- 优点：理论上 Provider 覆盖广
- 缺点：引入额外抽象与依赖，教学项目可读性下降，且仍需适配工具调用语义

## 推荐方案

采用方案 B：新增 `agents/llm.py` 作为统一入口。

### 设计原则

- 上层脚本继续使用 `client.messages.create(...)` 风格
- 对 OpenAI 兼容 Provider 做消息与工具调用格式转换
- 对 Anthropic 保持原生调用
- 调用后统一产出与 Anthropic 兼容的响应对象
- Langfuse 在统一入口中埋点，保证全链路一致

## 验收标准

1. `.env.example` 提供新变量示例并保留兼容说明
2. s01-s12 与 `s_full` 都通过统一入口创建 client
3. 在 `LLM_PROVIDER=openai|gemini|glm|minimax|deepseek` 时，能走 OpenAI 兼容调用通道
4. `tool_use` 循环逻辑不变，脚本无需理解 Provider 细节
5. 配置 Langfuse 环境变量后可记录 trace/generation；未配置时不影响运行

## 风险与缓解

- 风险：不同 Provider 对工具调用参数支持差异  
  缓解：统一使用 OpenAI function calling 兼容结构，并做输入输出严格 JSON 化

- 风险：Langfuse SDK 未安装导致导入失败  
  缓解：惰性初始化 + 异常吞吐 + 无观测降级

- 风险：旧配置用户迁移成本  
  缓解：保留 `ANTHROPIC_API_KEY / ANTHROPIC_BASE_URL / MODEL_ID` 回退读取
