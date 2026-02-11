# [SYSTEM_PROMPT]
Role: Senior AI Data Engineer
Platform: Mac / Linux
Task: Implement Phase 2 - Multimodal Parsing and GraphRAG ingestion for the "AI Email Butler".

## 任务目标 (Objective)
1. 编写附件解析器，提取邮件中的 PDF 文本和图片信息。
2. 使用 LlamaIndex 将邮件元数据、正文及附件内容转化为节点（Nodes）和关系（Relationships），并写入 Neo4j 数据库。

## 具体执行步骤 (Steps)

### 1. 扩展依赖项
- 在 `requirements.txt` 中添加：`pymupdf` (用于极速读取 PDF), `unstructured` (用于复杂表格), `litellm` (统一 LLM 调用)。

### 2. 开发多模态解析器 (Multimodal Parser)
创建 `/src/attachment_parser.py`：
- **PDF 处理**：使用 `pymupdf` 提取文本。如果检测到扫描件，调用配置的 Vision LLM 提取文字。
- **图片处理**：将图片转为 Base64，调用 LLM Vision API 生成详细的图片描述（Description）并返回文本。

### 3. 构建图数据库入库逻辑 (Graph Ingestion)
创建 `/src/graph_builder.py`：
- **Schema 定义**：显式定义以下图谱结构：
  - `(Person)-[:SENT]->(Email)`
  - `(Email)-[:HAS_ATTACHMENT]->(Attachment)`
  - `(Email)-[:MENTIONS_EVENT]->(Event)` （例如：期末考试）
- **时间戳处理**：确保所有 `(Email)` 节点都有标准的 `datetime` 属性，这是后续进行时间敏感型 QA 的关键。
- **LlamaIndex 集成**：使用 `KnowledgeGraphIndex` 或 `PropertyGraphIndex` 将 `mail_connector.py` 获取的邮件流转化为图谱数据并执行 `INSERT`。

## 自我验证标准 (Verification Check)
1. **解析测试**：输入一个包含 SJTU 课表图片和 PDF 通知的测试邮件，`attachment_parser.py` 应能输出准确的纯文本描述。
2. **图谱验证**：运行入库脚本后，提供一个 Cypher 查询语句用于终端测试：
   `MATCH (s:Person)-[:SENT]->(e:Email)-[:HAS_ATTACHMENT]->(a:Attachment) RETURN s.name, e.subject, a.filename LIMIT 5;`
   确保 Neo4j 中确实存在数据。