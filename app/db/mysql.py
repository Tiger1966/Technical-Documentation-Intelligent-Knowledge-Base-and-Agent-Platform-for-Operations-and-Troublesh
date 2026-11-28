from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings

# 全局异步连接池（pool_pre_ping=True：借连接前先探活，防隔夜断连）
engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

# 会话工厂：以后每次查库/写库，都用它从连接池借一条连接
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# 所有 ORM 表类的父类（作用类似 Pydantic 的 BaseModel）
class Base(DeclarativeBase):
    pass
