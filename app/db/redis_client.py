import logging
import redis.asyncio as redis
from redis.exceptions import RedisError
from fastapi import HTTPException
from app.core.config import settings

logger = logging.getLogger("aegisops.redis")

# 生产铁律：连接池必须配超时（1秒连不上立刻快速失败，绝不干等30秒卡死接口）
redis_client = redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_connect_timeout=1.0,
    socket_timeout=1.0,
)

# 5行 Redis Lua 脚本：Redis 是单线程执行，把 INCR 和 EXPIRE 打包成一个 Lua 脚本发过去，
# 保证两条命令“要么全成功、要么全不执行”（原子性），彻底杜绝永不过期死锁，还少一次网络往返！
# KEYS[1] = 传进去的第 1 个键名（rate_limit:dev），ARGV[1] = 第 1 个参数（60秒）
RATE_LIMIT_LUA = """
local current = redis.call("INCR", KEYS[1])
if current == 1 then
    redis.call("EXPIRE", KEYS[1], ARGV[1])
end
return current
"""


async def check_rate_limit(
    key_suffix: str, limit: int = 3, window_sec: int = 60
) -> None:
    key = f"rate_limit:{key_suffix}"
    try:
        # eval(脚本文本, key的个数, key1, arg1)
        current = int(await redis_client.eval(RATE_LIMIT_LUA, 1, key, window_sec))
        if current > limit:
            ttl = await redis_client.ttl(key)
            raise HTTPException(
                status_code=429,
                detail=f"请求过于频繁（{window_sec}秒内限{limit}次），请 {ttl} 秒后重试",
            )
    except RedisError as e:
        # Fail-Open（故障开放降级）：限流是旁路保护组件，Redis 宕机时记录 ERROR 告警并放行，
        # 绝不让缓存故障拖垮主对话业务！
        # （对比：鉴权/RBAC 权限校验必须 Fail-Closed 故障拒绝，绝不能放行！）
        logger.error("Redis 限流异常，已触发 Fail-Open 降级放行 | err=%s", e)
