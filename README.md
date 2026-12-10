# 跨服务多 Agent 行程编排平台

旅行咨询与行程编排项目。用户通过网页提问，主助手根据意图调用天气、票务和行程服务，再以流式对话返回结果。页面包含 Agent 状态和会话记忆面板。

## 架构

~~~mermaid
flowchart LR
    U[网页对话] --> API[FastAPI 对话服务]
    API --> MAIN[意图识别与行程编排]
    MAIN --> WEATHER[天气 Agent]
    MAIN --> TICKET[票务 Agent]
    MAIN --> TRIP[行程 Agent]
    WEATHER --> WMCP[天气 MCP]
    TICKET --> TMCP[票务 MCP]
    TRIP --> RMCP[行程 MCP]
    TMCP --> DB[(MySQL)]
    RMCP --> DB
    RMCP --> VDB[(Milvus)]
    VDB --> EMB[Ollama Embedding]
~~~

SmartVoyage/chat_service.py 处理对话、意图识别、规划和结果汇总。a2a_server 提供三个 Agent 服务，mcp_server 提供天气、票务与行程工具。memory.py 管理会话记忆，static 存放网页，sql 存放数据库初始化和旅游团知识库导入脚本。

## 本地运行

需要 Python、MySQL、Milvus、Ollama，以及可用的模型和天气服务配置。项目提供课程依赖清单 requirements.txt。不同系统上的依赖和版本兼容性需要根据运行环境验证。

在仓库根目录创建虚拟环境并安装依赖：

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
~~~

复制 SmartVoyage/.env.example 为 SmartVoyage/.env，填写 DeepSeek API Key、MySQL 密码、和风天气 API Key 和天气服务域名。MySQL 用户名、数据库名、Milvus 地址及 Embedding 模型配置见 SmartVoyage/config.py。

MySQL 需要初始化项目使用的表。先查看 SmartVoyage/sql/create_all_tables.sql，确认连接的数据库和已有数据，再执行相应初始化。旅游团语义检索需要运行 Milvus 和 Ollama，并按需执行 SmartVoyage/sql/init_tour_group_rag.py 导入数据。导入脚本会访问向量数据库，执行前请核对目标环境。

配置完成后，在仓库根目录运行：

~~~powershell
python SmartVoyage/start_all.py
~~~

启动脚本依次启动三个 MCP 服务、三个 A2A 服务和 FastAPI。打开 http://127.0.0.1:8080。按 Ctrl+C 停止启动脚本及其子服务。

## 使用示例

在对话框输入目的地、时间和需求，例如「杭州下周末天气怎么样」或「帮我规划三天的厦门行程」。页面右侧显示 Agent 信息和记忆，输入框支持 Enter 发送。天气、票务及行程查询结果取决于外部服务配置和本地数据。

## 配置和数据

- .env、日志、Python 缓存和虚拟环境被忽略，凭据只需填写在本地 .env 中。
- SmartVoyage/.env.example 仅包含配置名称。
- 风景图位于 SmartVoyage/static/travel-landscape.png。
- 数据库初始化和外部 API 调用依赖各自服务，本仓库不包含用户本地数据库和日志。
- 网页对话和多服务联调需要先配置并启动上述服务。
## 技术栈

| 层次 | 技术 | 项目中的作用 |
| --- | --- | --- |
| 前端 | HTML、CSS、原生 JavaScript | 聊天页面、流式消息展示、Agent 卡片和记忆面板 |
| Web 服务 | FastAPI 0.116.1、Uvicorn 0.35.0、Pydantic 2.11.7 | 提供网页、对话和记忆接口，校验请求并通过 SSE 返回流式回答 |
| Agent 与模型 | LangChain 0.3.26、langchain-openai 0.3.28、DeepSeek 兼容接口 | 意图识别、任务规划、工具调用和结果汇总 |
| 跨服务通信 | python-a2a 0.5.4、FastMCP、langchain-mcp-adapters 0.1.11 | 主助手与天气、票务、行程 Agent 通信，子 Agent 调用对应 MCP 工具 |
| 业务与记忆 | MySQL、mysql-connector-python 9.4.0 | 保存票务、天气等业务记录以及用户偏好和对话记忆 |
| 语义检索 | Milvus、pymilvus、Ollama、Qwen3-Embedding | 旅游团描述向量化、入库和相似度检索 |
| 外部数据 | 和风天气 API、Requests、python-dotenv | 请求天气数据并从本地配置读取凭据 |

版本来自仓库依赖清单。Milvus、MySQL 和 Ollama 需要单独安装启动，具体服务版本由部署环境决定。

## 一次请求的流程

1. 前端发送问题到流式对话接口。主助手结合对话历史识别意图。
2. 简单任务直接进入对应服务。存在依赖关系的复杂任务先生成计划，再逐步执行。
3. 天气、票务或行程 Agent 通过 MCP 工具读取业务数据。旅游团相关查询会向 Milvus 发起向量检索。
4. 主助手汇总服务结果，以 SSE 推送回答。页面展示会话内容、Agent 状态及记忆信息。

## 本地服务端口

| 服务 | 端口 |
| --- | --- |
| FastAPI 网页及对话接口 | 8080 |
| 票务、天气、行程 MCP | 8001、8012、8003 |
| 天气、票务、行程 A2A | 5005、5006、5007 |
| Milvus 默认端口 | 19530 |
| Ollama 默认端口 | 11434 |

运行前请确认端口可用。票务和行程 MCP 的监听配置可在对应启动文件中查看。

## 主要 HTTP 接口

| 方法和路径 | 作用 |
| --- | --- |
| GET / | 打开聊天网页 |
| POST /api/chat | 发送问题并获取完整回答 |
| POST /api/chat/stream | 发送问题并通过 SSE 接收回答 |
| GET /api/agents | 查询 Agent 信息 |
| GET /api/memory | 查看记忆状态 |
| POST /api/memory/profile | 更新用户偏好 |
| POST /api/memory/clear | 清空记忆 |

## 初始化注意事项

数据库表结构脚本包含创建数据库和业务表的语句。旅游团向量导入脚本会删除并重建同名 collection，执行前请确认目标数据库、备份和现有数据。运行 SQL 文件中的演示数据脚本后，页面能查询到什么取决于导入的数据和外部服务状态。

配置中的天气服务域名填写主机名，无需附带协议或路径。模型、数据库和天气服务的凭据填写在 SmartVoyage/.env。用户、数据库名和本地服务地址可在 SmartVoyage/config.py 中按环境调整。

依赖文件保留了课程环境的完整包清单。完整服务启动、外部天气查询和跨 Agent 联调需要在具备依赖和有效配置的环境中验证。
