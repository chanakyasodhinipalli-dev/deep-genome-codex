"""Admin console service configuration."""

from services.core.config import BaseServiceSettings


class AdminSettings(BaseServiceSettings):
    """Settings specific to the admin console service."""

    service_name: str = "admin"
    service_port: int = 8015

    # Stripe price IDs for plan upgrades
    stripe_price_academic: str = ""
    stripe_price_starter: str = ""
    stripe_price_professional: str = ""
    stripe_price_enterprise: str = ""

    # Credit pack Stripe price IDs
    stripe_price_credits_100: str = ""
    stripe_price_credits_500: str = ""
    stripe_price_credits_1000: str = ""

    # Usage aggregation
    usage_trend_max_days: int = 90
    usage_cache_ttl_seconds: int = 300

    # Admin pagination defaults
    admin_default_page_size: int = 25
    admin_max_page_size: int = 100


settings = AdminSettings()
