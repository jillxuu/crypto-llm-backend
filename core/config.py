import os
from typing import Optional
from pydantic import BaseSettings, Field


class Settings(BaseSettings):
    # Temporal Configuration
    temporal_host: str = Field(default="localhost:7233", env="TEMPORAL_HOST")
    temporal_namespace: str = Field(default="default", env="TEMPORAL_NAMESPACE")
    temporal_task_queue: str = Field(default="crypto-news-analysis", env="TEMPORAL_TASK_QUEUE")
    
    # AI Service Configuration
    openai_api_key: str = Field(env="OPENAI_API_KEY")
    perplexity_api_key: str = Field(env="PERPLEXITY_API_KEY")
    
    # Database Configuration
    postgres_host: str = Field(default="localhost", env="POSTGRES_HOST")
    postgres_port: int = Field(default=5432, env="POSTGRES_PORT")
    postgres_db: str = Field(default="crypto_news", env="POSTGRES_DB")
    postgres_user: str = Field(default="postgres", env="POSTGRES_USER")
    postgres_password: str = Field(env="POSTGRES_PASSWORD")
    
    # Redis Configuration
    redis_host: str = Field(default="localhost", env="REDIS_HOST")
    redis_port: int = Field(default=6379, env="REDIS_PORT")
    redis_db: int = Field(default=0, env="REDIS_DB")
    redis_password: Optional[str] = Field(default=None, env="REDIS_PASSWORD")
    
    # Delivery Configuration
    webhook_timeout: int = Field(default=30, env="WEBHOOK_TIMEOUT")
    slack_bot_token: Optional[str] = Field(default=None, env="SLACK_BOT_TOKEN")
    smtp_host: str = Field(default="smtp.gmail.com", env="SMTP_HOST")
    smtp_port: int = Field(default=587, env="SMTP_PORT")
    smtp_username: Optional[str] = Field(default=None, env="SMTP_USERNAME")
    smtp_password: Optional[str] = Field(default=None, env="SMTP_PASSWORD")
    
    # Application Configuration
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    max_concurrent_workflows: int = Field(default=10, env="MAX_CONCURRENT_WORKFLOWS")
    workflow_timeout: int = Field(default=120, env="WORKFLOW_TIMEOUT")
    cache_ttl_chatgpt: int = Field(default=86400, env="CACHE_TTL_CHATGPT")
    cache_ttl_perplexity: int = Field(default=3600, env="CACHE_TTL_PERPLEXITY")
    
    @property
    def postgres_url(self) -> str:
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
    
    @property
    def redis_url(self) -> str:
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"
    
    class Config:
        env_file = ".env"


settings = Settings()