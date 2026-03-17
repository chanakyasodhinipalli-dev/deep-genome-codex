"""Auth service configuration."""

from services.core.config import BaseServiceSettings


class AuthSettings(BaseServiceSettings):
    """Settings specific to the auth service."""

    service_name: str = "auth"
    service_port: int = 8001

    # Auth0 verification
    auth0_client_id: str = ""
    auth0_client_secret: str = ""

    # Session / JWT
    session_secret_key: str = "change-me-in-production"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 30

    # Rate limiting
    login_rate_limit_per_minute: int = 10


settings = AuthSettings()
