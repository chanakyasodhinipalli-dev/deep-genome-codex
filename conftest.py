"""Root conftest.py — shared fixtures for Deep Genome Research test suite.

Provides:
- PostgreSQL and Redis testcontainers for integration tests
- Async SQLAlchemy session fixtures using a test database
- Common mock fixtures (mock_db_session, mock_redis, mock_settings)
- Custom pytest markers: integration, slow, e2e
- Autouse fixture for request-ID context cleanup
- AsyncClient factory fixture for any FastAPI app
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import uuid
from collections.abc import AsyncGenerator, Generator
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

# ---------------------------------------------------------------------------
# Custom pytest markers
# ---------------------------------------------------------------------------


def pytest_configure(config: pytest.Config) -> None:
    """Register custom markers so they do not produce warnings."""
    config.addinivalue_line("markers", "integration: marks tests requiring real containers (deselect with '-m \"not integration\"')")
    config.addinivalue_line("markers", "slow: marks tests that are expected to take a long time")
    config.addinivalue_line("markers", "e2e: marks end-to-end Playwright tests (run via playwright, not pytest)")


# ---------------------------------------------------------------------------
# Event-loop fixture — single loop per session for testcontainers
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def event_loop() -> Generator[asyncio.AbstractEventLoop, None, None]:
    """Create a session-scoped event loop for async fixtures."""
    policy = asyncio.DefaultEventLoopPolicy()
    loop = policy.new_event_loop()
    yield loop
    loop.close()


# ---------------------------------------------------------------------------
# Testcontainers — PostgreSQL
# ---------------------------------------------------------------------------

_POSTGRES_IMAGE = "postgres:16-alpine"
_REDIS_IMAGE = "redis:7-alpine"


@pytest.fixture(scope="session")
def postgres_container() -> Generator[Any, None, None]:
    """Start a PostgreSQL container for integration tests.

    The container is shared across the entire session and torn down at the end.
    Requires Docker to be available.  Tests that need this should be decorated
    with ``@pytest.mark.integration``.
    """
    from testcontainers.postgres import PostgresContainer

    container = (
        PostgresContainer(image=_POSTGRES_IMAGE, driver="asyncpg")
        .with_env("POSTGRES_DB", "test_deep_genome")
        .with_env("POSTGRES_USER", "test_user")
        .with_env("POSTGRES_PASSWORD", "test_password")
    )
    with container as pg:
        yield pg


@pytest.fixture(scope="session")
def postgres_url(postgres_container: Any) -> str:
    """Return the async connection URL for the test PostgreSQL instance."""
    host = postgres_container.get_container_host_ip()
    port = postgres_container.get_exposed_port(5432)
    return f"postgresql+asyncpg://test_user:test_password@{host}:{port}/test_deep_genome"


# ---------------------------------------------------------------------------
# Testcontainers — Redis
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def redis_container() -> Generator[Any, None, None]:
    """Start a Redis container for integration tests."""
    from testcontainers.redis import RedisContainer

    container = RedisContainer(image=_REDIS_IMAGE)
    with container as r:
        yield r


@pytest.fixture(scope="session")
def redis_url(redis_container: Any) -> str:
    """Return the connection URL for the test Redis instance."""
    host = redis_container.get_container_host_ip()
    port = redis_container.get_exposed_port(6379)
    return f"redis://{host}:{port}/0"


# ---------------------------------------------------------------------------
# Async SQLAlchemy engine / session (integration)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
async def async_engine(postgres_url: str) -> AsyncGenerator[Any, None]:
    """Create a session-scoped async SQLAlchemy engine bound to the test PG."""
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(
        postgres_url,
        echo=False,
        pool_size=5,
        max_overflow=10,
    )
    yield engine
    await engine.dispose()


@pytest.fixture
async def async_session(async_engine: Any) -> AsyncGenerator[Any, None]:
    """Per-test async SQLAlchemy session with automatic rollback.

    Each test gets its own transaction that is rolled back at the end, keeping
    the database state clean without needing to recreate tables.
    """
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    session_factory = async_sessionmaker(
        bind=async_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with session_factory() as session:
        async with session.begin():
            yield session
            await session.rollback()


# ---------------------------------------------------------------------------
# Common mock fixtures (unit tests — no containers needed)
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_db_session() -> AsyncMock:
    """A lightweight mock of an async DB session for unit tests."""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.execute = AsyncMock()
    session.scalar = AsyncMock()
    session.scalars = AsyncMock()
    session.add = MagicMock()
    session.delete = AsyncMock()

    # Support async context manager usage
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=False)

    return session


@pytest.fixture
def mock_redis() -> AsyncMock:
    """A lightweight mock of an async Redis client for unit tests."""
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=1)
    redis.setex = AsyncMock(return_value=True)
    redis.exists = AsyncMock(return_value=0)
    redis.expire = AsyncMock(return_value=True)
    redis.incr = AsyncMock(return_value=1)
    redis.decr = AsyncMock(return_value=0)
    redis.lpush = AsyncMock(return_value=1)
    redis.rpush = AsyncMock(return_value=1)
    redis.lrange = AsyncMock(return_value=[])
    redis.hset = AsyncMock(return_value=1)
    redis.hget = AsyncMock(return_value=None)
    redis.hgetall = AsyncMock(return_value={})
    redis.publish = AsyncMock(return_value=1)
    redis.ping = AsyncMock(return_value=True)
    redis.close = AsyncMock()
    redis.pipeline = MagicMock(return_value=redis)

    # Async context manager
    redis.__aenter__ = AsyncMock(return_value=redis)
    redis.__aexit__ = AsyncMock(return_value=False)

    return redis


@pytest.fixture
def mock_settings() -> MagicMock:
    """Mock application settings with sensible defaults."""
    settings = MagicMock()
    settings.DATABASE_URL = "postgresql+asyncpg://test:test@localhost:5432/test_db"
    settings.REDIS_URL = "redis://localhost:6379/0"
    settings.SECRET_KEY = "test-secret-key-not-for-production"
    settings.JWT_ALGORITHM = "HS256"
    settings.JWT_EXPIRATION_MINUTES = 60
    settings.AUTH0_DOMAIN = "test.auth0.com"
    settings.AUTH0_CLIENT_ID = "test-client-id"
    settings.AUTH0_CLIENT_SECRET = "test-client-secret"
    settings.AUTH0_AUDIENCE = "https://api.test.com"
    settings.QDRANT_URL = "http://localhost:6333"
    settings.ELASTICSEARCH_URL = "http://localhost:9200"
    settings.S3_BUCKET = "test-bucket"
    settings.AWS_REGION = "us-east-1"
    settings.LANGSMITH_API_KEY = ""
    settings.LANGSMITH_PROJECT = "test-project"
    settings.ANTHROPIC_API_KEY = "test-anthropic-key"
    settings.TRITON_URL = "localhost:8001"
    settings.ENVIRONMENT = "testing"
    settings.DEBUG = True
    settings.LOG_LEVEL = "DEBUG"
    return settings


# ---------------------------------------------------------------------------
# Request-ID context cleanup (autouse)
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_request_context() -> Generator[None, None, None]:
    """Reset any request-scoped context variables between tests.

    This prevents request IDs, tenant IDs, or user contexts from leaking
    across test boundaries.
    """
    # Clear before
    os.environ.pop("REQUEST_ID", None)
    os.environ.pop("TENANT_ID", None)
    yield
    # Clear after
    os.environ.pop("REQUEST_ID", None)
    os.environ.pop("TENANT_ID", None)


# ---------------------------------------------------------------------------
# AsyncClient factory for any FastAPI app
# ---------------------------------------------------------------------------


@pytest.fixture
def async_client_factory():
    """Factory fixture that creates an httpx AsyncClient for any FastAPI app.

    Usage in tests::

        async def test_something(async_client_factory):
            from services.auth.app.main import app
            async with async_client_factory(app) as client:
                response = await client.get("/health")
                assert response.status_code == 200
    """

    @contextlib.asynccontextmanager
    async def _factory(
        app: Any,
        base_url: str = "http://testserver",
        headers: dict[str, str] | None = None,
    ) -> AsyncGenerator[AsyncClient, None]:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url=base_url,
            headers=headers or {},
        ) as client:
            yield client

    return _factory


# ---------------------------------------------------------------------------
# Authenticated client helper
# ---------------------------------------------------------------------------


@pytest.fixture
def auth_headers() -> dict[str, str]:
    """Standard auth headers with a fake JWT for unit tests."""
    return {
        "Authorization": "Bearer test-jwt-token",
        "X-Request-ID": str(uuid.uuid4()),
    }


# ---------------------------------------------------------------------------
# Environment overrides for testing
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _set_testing_env() -> Generator[None, None, None]:
    """Ensure TESTING=true is set for all tests."""
    original = os.environ.get("TESTING")
    os.environ["TESTING"] = "true"
    yield
    if original is None:
        os.environ.pop("TESTING", None)
    else:
        os.environ["TESTING"] = original
