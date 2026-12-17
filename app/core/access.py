"""本机应用的可选鉴权和 Redis 原子固定窗口限流。"""
import hashlib
import secrets
import time

from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.errors import ServiceError

_LIMIT_SCRIPT = """
local n = redis.call('INCR', KEYS[1])
if n == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return n
"""


async def check_access(request: Request) -> None:
    if request.url.path == "/healthz":
        return
    if settings.api_token:
        supplied = request.headers.get("authorization", "")
        if not secrets.compare_digest(supplied.encode(), ("Bearer " + settings.api_token).encode()):
            raise ServiceError("需要有效的 Bearer token", 401, "unauthorized")
    if not settings.rate_limit_enabled or request.url.path == "/api/documents/upload":
        return
    # 不信任 X-Forwarded-For；反向代理必须自行处理可信来源。
    host = request.client.host if request.client else "unknown"
    identity = hashlib.sha256(host.encode()).hexdigest()
    window = int(time.time()) // 60
    key = f"knowbase:rate:{identity}:{window}"
    client = Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2)
    try:
        count = await client.eval(_LIMIT_SCRIPT, 1, key, 120)
    except (RedisError, OSError, ValueError):
        raise ServiceError("限流服务暂不可用", 503, "rate_limit_unavailable") from None
    finally:
        await client.aclose()
    if count > settings.rate_limit_per_minute:
        raise ServiceError("请求过于频繁，请稍后重试", 429, "rate_limit_exceeded")
