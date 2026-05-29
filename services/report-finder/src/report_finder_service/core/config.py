from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="REPORT_FINDER_",
        env_file=".env",
        extra="ignore",
    )

    env: str = "dev"
    enable_browser_fallback: bool = False
    allowed_sources: str = Field(default="cninfo")
    browser_use_provider: str = "openai"
    browser_use_model: str = "gpt-4.1-mini"
    browser_use_api_key: str | None = None
    browser_use_headless: bool = True
    browser_use_chromium_sandbox: bool = False
    enable_company_mapping_agent: bool = False
    company_mapping_base_url: str = "https://api.openai.com/v1"
    company_mapping_model: str = "gpt-4.1-mini"
    company_mapping_api_key: str | None = None
    http_timeout_seconds: float = 20.0
    sec_user_agent: str = "ReportFinderService contact@example.com"
    download_dir: str = "downloads"
    download_overwrite: bool = False
    download_index_file: str = ".download_index.json"

    @property
    def allowed_source_list(self) -> list[str]:
        return [item.strip() for item in self.allowed_sources.split(",") if item.strip()]


settings = Settings()
