1.项目目录

aegisops/
├── app/
│   ├── api/            # 路由层 (chat, docs, auth, health)
│   ├── core/           # 配置 (pydantic-settings), 安全/JWT, 日志, 异常
│   ├── db/             # MySQL (SQLAlchemy async) & Redis 客户端
│   ├── models/         # ORM 数据库表模型
│   ├── schemas/        # Pydantic 请求/响应/结构化输出模型
│   ├── rag/            # 文档解析、切分、Qdrant 混合检索、Rerank
│   ├── agent/          # LangGraph 状态机、Tools/MCP、安全护栏
│   └── main.py         # FastAPI 入口与生命周期管理
├── eval/               # 评测数据集 (golden_set.jsonl) 与评测脚本
├── deploy/             # Dockerfile, docker-compose.yml, nginx.conf
├── frontend/           # 轻量 Web UI (第 4 周 AI 辅助生成)
├── tests/              # pytest 异步接口与核心逻辑单测
├── pyproject.toml      # uv 依赖与项目配置
└── .env.example        # 环境变量模板（严禁将真实 Key 提交 Git）
