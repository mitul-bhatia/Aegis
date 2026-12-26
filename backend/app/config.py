import os
from typing import Optional
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    # App
    PROJECT_NAME: str = "Aegis 2.0"
    VERSION: str = "2.0.0"
    DEBUG: bool = False
    
    # URLs
    FRONTEND_URL: str = Field(default="http://localhost:3000", env="FRONTEND_URL")
    API_BASE_URL: str = Field(default="http://localhost:8000", env="API_BASE_URL")
    
    # Database
    DATABASE_URL: str = Field(default="sqlite:///./aegis.db", env="DATABASE_URL")
    
    # Redis & Task Queue
    REDIS_URL: str = Field(default="redis://localhost:6379/0", env="REDIS_URL")
    
    # Groq LLM API
    GROQ_API_KEY: str = Field(default="", env="GROQ_API_KEY")
    GROQ_API_KEYS: Optional[str] = Field(default=None, env="GROQ_API_KEYS")
    GEMINI_API_KEY: Optional[str] = Field(default=None, env="GEMINI_API_KEY")
    GROQ_MODEL: str = Field(default="openai/gpt-oss-120b", env="GROQ_MODEL")
    GROQ_ENGINEER_MODEL: str = Field(default="openai/gpt-oss-120b", env="GROQ_ENGINEER_MODEL")

    
    # GitHub App & OAuth
    GITHUB_APP_ID: Optional[str] = Field(default=None, env="GITHUB_APP_ID")
    GITHUB_APP_PRIVATE_KEY: Optional[str] = Field(default=None, env="GITHUB_APP_PRIVATE_KEY")
    GITHUB_CLIENT_ID: Optional[str] = Field(default=None, env="GITHUB_CLIENT_ID")
    GITHUB_CLIENT_SECRET: Optional[str] = Field(default=None, env="GITHUB_CLIENT_SECRET")
    GITHUB_WEBHOOK_SECRET: Optional[str] = Field(default=None, env="GITHUB_WEBHOOK_SECRET")
    
    # Security
    SESSION_SECRET: str = Field(default="aegis-super-secret-session-key-32chars-min", env="SESSION_SECRET")
    
    # Scanner
    # Five rule packs over a large repository need more than a minute. This is the
    # wall clock for the whole semgrep process, not per rule (that is --timeout 20).
    SEMGREP_TIMEOUT: int = Field(default=300, env="SEMGREP_TIMEOUT")
    
    # Cloud Deployment Check
    RENDER: Optional[str] = Field(default=None, env="RENDER")

    # CLI Auth
    CLI_API_KEY: str = Field(default="aegis-cli-dev-key-123", env="CLI_API_KEY")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }

    @property
    def normalized_database_url(self) -> str:
        url = self.DATABASE_URL.strip().strip("'\"")
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        
        # Automatically rewrite IPv6-only Supabase direct host to IPv4 pooler
        if "db.ktprbekovcegnmyqidxh.supabase.co" in url:
            url = url.replace("db.ktprbekovcegnmyqidxh.supabase.co", "aws-0-ap-southeast-1.pooler.supabase.com")
            if "://postgres:" in url:
                url = url.replace("://postgres:", "://postgres.ktprbekovcegnmyqidxh:")
        return url


settings = Settings()
