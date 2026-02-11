# [SYSTEM_PROMPT]
Role: Senior AI Infrastructure Engineer
Platform: Mac / Linux (Python - AsyncIO)
Base LLM: Gemini 1.5 Pro/Flash
Task: Refactor Phase 2 Email Ingestion using `graphiti-ai` to replace Mem0 and naive Neo4j insertion.

## 任务目标 (Objective)
使用 Zep 团队开源的 Graphiti 库作为核心记忆层。将解析出的邮件和附件文本，以“时序片段 (Episodes)”的形式喂给 Graphiti，让其自动构建具备生命周期和冲突合并能力的知识图谱。

## 具体执行步骤 (Action Items)

### 1. 依赖与环境更新
- `requirements.txt` 中移除 `mem0ai` 和 `llama-index`，新增 `graphiti-ai`。
- Graphiti 默认支持 OpenAI 客户端，请配置 LiteLLM 代理 Gemini 接口以满足 Graphiti 的 LLM 需求。

### 2. 初始化 Graphiti 客户端 (Async)
创建 `/src/memory_engine.py`：
- 初始化 `Graphiti` 客户端，连接到本地现有的 Neo4j 数据库。
- **注意**：Graphiti 是全异步架构，所有操作必须在 `async` 函数中运行。

### 3. 构建“时序邮件入库”管道 (Temporal Ingestion)
编写异步函数 `ingest_email_to_graph(email_data)`：
- **关键设计**：将每一封邮件视为一个 `Episode`（记忆片段）。
- 对于 Steam 打折邮件等带失效期的内容，调用 Graphiti 的 API 时，设置 `valid_until` 参数。
- 调用 `await client.add_episode(...)` 将邮件内容喂给引擎。Graphiti 的底层大模型会自动提取实体、建立关系。
- **冲突处理（无感化）**：如果你传入了“考试改在 B 教室”的邮件，Graphiti 会**自动**与历史节点比对，并自动建立“软删除”和“替代（Supersedes）”关系。你不需要手写 Cypher！

## 自我验证标准 (Verification)
1. 运行你的摄入脚本，依次存入冲突邮件（A教室 -> B教室）。
2. 打开 Neo4j Browser (`localhost:7474`)，观察由 Graphiti 自动生成的图谱。你必须能看到节点拥有 `created_at` 和 `valid_until` 属性，且旧节点的有效期已被截断。