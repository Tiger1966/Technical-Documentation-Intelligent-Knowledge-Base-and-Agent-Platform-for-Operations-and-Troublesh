from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    llm_api_key: str = "ollama"
    llm_base_url: str = "http://127.0.0.1:11434/v1"
    llm_model: str = "qwen2.5:7b"
    redis_url : str = "redis://127.0.0.1:6379/0"
    database_url: str = "mysql+aiomysql://root:aegisops_root_pass@127.0.0.1:3306/aegisops"
    jwt_secret_key: str = "dev-only-change-in-production-aegisops-2026"
    jwt_expire_minutes: int = 120
    # 固定写法：指定从根目录的 .env 文件加载配置，遇到多余未定义的配置项直接忽略
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


# 全局单例配置对象，其他文件直接 import settings 使用
settings = Settings()
