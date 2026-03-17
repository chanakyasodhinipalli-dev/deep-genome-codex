"""API Marketplace service configuration."""

from services.core.config import BaseServiceSettings


class MarketplaceSettings(BaseServiceSettings):
    """Settings specific to the API marketplace service."""

    service_name: str = "marketplace"
    service_port: int = 8017

    # API key limits
    max_api_keys_per_org: int = 25
    api_key_default_rate_limit: int = 1000  # requests per hour

    # Webhook settings
    webhook_timeout_seconds: int = 10
    webhook_max_retries: int = 3
    webhook_retry_delay_seconds: int = 60
    max_webhooks_per_org: int = 20

    # Rate limiting
    rate_limit_window_seconds: int = 3600  # 1 hour
    rate_limit_redis_prefix: str = "dgr:ratelimit"

    # Delivery log retention
    webhook_delivery_retention_days: int = 30


settings = MarketplaceSettings()
