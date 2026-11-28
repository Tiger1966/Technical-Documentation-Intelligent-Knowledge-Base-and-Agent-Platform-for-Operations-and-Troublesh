import asyncio
import json
import logging
import time

from sqlalchemy import select

from app.db.mysql import AsyncSessionLocal, Base, engine
from app.models.audit import ChatAuditLog

logger = logging.getLogger(__name__)
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.responses import StreamingResponse
from openai import APITimeoutError, AsyncOpenAI
from pydantic import BaseModel, Field

from app.api.auth import (
    router as auth_router,
)
from app.core.config import settings
from app.core.security import get_current_user, require_roles
from app.core.security import get_current_user, require_roles
from app.db.redis_client import check_rate_limit, redis_client

llm_client = AsyncOpenAI(
    api_key=settings.llm_api_key,
    base_url=settings.llm_base_url,
    timeout=30.0,  # 30秒超时，避免大模型卡死接口
)
current_user_dependency = Depends(get_current_user)
admin_dependency = Depends(require_roles("admin"))


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 【服务启动时执行 1 次】验证 Redis 连通性
    await redis_client.ping()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)  # 创建 ORM 表结构（如果不存在）
    logger.info("Redis与MySQL连接池初始化成功")

    yield  # <--- 分界线：服务正常运行期间停在这里接待请求

    # 【Ctrl+C / kill -15 优雅停机时执行 1 次】释放底层连接池
    await redis_client.aclose()
    await llm_client.close()
    await engine.dispose()
    logger.info("已优雅关闭 Redis、MySQL 与 LLM 连接池")


app = FastAPI(title="AegisOps API", version="0.2.0", lifespan=lifespan)
app.include_router(auth_router)  # 注册 auth.py 的路由到主应用


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500, description="用户提问")


@app.get("/health")
async def health_check():
    redis_ok = await redis_client.ping()
    return {"status": "ok", "redis": redis_ok}


async def save_audit_log(
    user_role: str, query: str, answer: str, status: str, latency_ms: float
) -> None:
    async with AsyncSessionLocal() as session:
        try:
            log = ChatAuditLog(
                user_role=user_role,
                query=query,
                answer_preview=answer[:200],
                status=status,
                latency_ms=round(latency_ms, 2),
            )
            session.add(log)
            await session.commit()
        except Exception as e:
            await session.rollback()  # 写库失败必须显式回滚事务，保护连接池干净
            logger.error("审计日志写入 MySQL 失败（已回滚）| err=%s", e)


async def real_llm_stream(req: ChatRequest, user_role: str):
    start = time.perf_counter()
    chunks: list[str] = []
    try:
        stream = await llm_client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {
                    "role": "system",
                    "content": f"你是 AegisOps 研发运维排障助手。当前用户角色：{user_role}。回答要求简洁、准确、分点说明。",
                },
                {"role": "user", "content": req.query},
            ],
            stream=True,
        )

        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content
            if delta:
                chunks.append(delta)
                payload = json.dumps({"token": delta}, ensure_ascii=False)
                yield f"data: {payload}\n\n"

        yield "data: [DONE]\n\n"
        await save_audit_log(
            user_role,
            req.query,
            "".join(chunks),
            "success",
            (time.perf_counter() - start) * 1000,
        )

    except asyncio.CancelledError:
        logger.info("客户端主动断连，中止流式生成 | role=%s", user_role)
        raise
    except APITimeoutError:
        logger.error("LLM API 响应超时 | role=%s", user_role)
        await save_audit_log(
            user_role,
            req.query,
            "".join(chunks),
            "timeout",
            (time.perf_counter() - start) * 1000,
        )
        err_payload = json.dumps(
            {"error": "大模型响应超时，请稍后重试"}, ensure_ascii=False
        )
        yield f"event: error\ndata: {err_payload}\n\n"
    except Exception as e:
        logger.exception("LLM 流式调用未知异常: %s", e)
        await save_audit_log(
            user_role,
            req.query,
            "".join(chunks),
            "error",
            (time.perf_counter() - start) * 1000,
        )
        err_payload = json.dumps(
            {"error": "模型服务暂时不可用，请稍后重试"}, ensure_ascii=False
        )
        yield f"event: error\ndata: {err_payload}\n\n"
    finally:
        logger.info("流式请求结束 | role=%s", user_role)


@app.post("/api/v1/chat/stream")
async def stream_chat(
    req: ChatRequest,
    current_user: dict = current_user_dependency,
):
    role = current_user["role"]  # 角色只信任服务端验签后的 JWT，绝不信前端传参
    await check_rate_limit(role, limit=5, window_sec=60)
    return StreamingResponse(
        real_llm_stream(req, role),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/v1/audit/logs")
async def list_audit_logs(
    current_user: dict = admin_dependency,
):
    async with AsyncSessionLocal() as session:
        stmt = select(ChatAuditLog).order_by(ChatAuditLog.id.desc()).limit(10)
        result = await session.execute(stmt)
        rows = result.scalars().all()
        return [
            {
                "id": r.id,
                "user_role": r.user_role,
                "query": r.query,
                "answer_preview": r.answer_preview,
                "status": r.status,
                "latency_ms": r.latency_ms,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
