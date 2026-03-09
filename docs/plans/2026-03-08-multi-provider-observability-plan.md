# 多 Provider LLM 与 Langfuse 集成实施计划

## 实施范围

- Python 运行时：`agents/s01` 到 `agents/s12` 与 `agents/s_full.py`
- 配置文件：`.env.example`
- 依赖文件：`requirements.txt`
- 文档：`README.md`、`README-zh.md`、`README-ja.md`

## 分阶段计划

### Phase 1：统一 LLM 入口

1. 新增 `agents/llm.py`
2. 实现配置加载：
   - 新变量优先：`LLM_*`
   - 旧变量回退：`ANTHROPIC_*`、`MODEL_ID`
3. 实现 Provider 路由：
   - `anthropic` 走 Anthropic SDK
   - `openai/gemini/glm/minimax/deepseek` 走 OpenAI 兼容 SDK

## Phase 2：消息与工具调用格式转换

1. Anthropic 风格消息 -> OpenAI 消息
2. OpenAI 响应 -> Anthropic 风格 block
3. 统一 stop reason：
   - `tool_calls` 映射为 `tool_use`
   - 其他结束态映射为非 `tool_use`

## Phase 3：接入 Langfuse 可观测性

1. 在统一入口记录每次 `messages.create` 调用
2. 记录字段：
   - provider/model
   - 输入消息数量与 tools 数量
   - 耗时、错误信息
3. 通过环境变量启用：
   - `LANGFUSE_PUBLIC_KEY`
   - `LANGFUSE_SECRET_KEY`
   - `LANGFUSE_HOST`（可选）

## Phase 4：批量迁移脚本

1. 13 个 agent 文件替换初始化方式
2. 保持业务逻辑不变，仅替换：
   - import
   - client/model/max_tokens/temperature 来源
3. 确保子线程与子 agent 场景也使用统一 client

## Phase 5：配置与文档

1. 更新 `.env.example` 到 `LLM_*` 主配置
2. README 三语更新迁移说明
3. 添加 Provider 默认 base URL 参考

## Phase 6：验证与回归

1. 运行 Python 语法编译检查
2. 执行项目已有测试命令（如存在）
3. 用一个 session 脚本做最小运行验证（不依赖真实 key）

## 交付清单

- 统一 LLM 适配层代码
- 全部 agent 脚本迁移
- Langfuse 观测埋点
- 配置与文档更新
- 验证结果与已知限制说明
