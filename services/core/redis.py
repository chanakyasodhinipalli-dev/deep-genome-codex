"""Redis async client and caching utilities."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import redis.asyncio as aioredis

from services.core.config import BaseServiceSettings


def create_redis_client(settings: BaseServiceSettings) -> aioredis.Redis:
    """Create and return an async Redis client configured from *settings*."""
    return aioredis.from_url(
        settings.redis_url,
        decode_responses=True,
        max_connections=20,
    )


class RedisCache:
    """Convenience wrapper providing common cache operations."""

    def __init__(self, client: aioredis.Redis) -> None:
        self._client = client

    async def get(self, key: str) -> str | None:
        """Retrieve a value by key, or ``None`` if the key does not exist."""
        return await self._client.get(key)

    async def set(self, key: str, value: str, ttl: int = 300) -> None:
        """Set a key/value pair with an expiration in seconds."""
        await self._client.set(key, value, ex=ttl)

    async def delete(self, key: str) -> None:
        """Delete a key."""
        await self._client.delete(key)

    async def publish(self, channel: str, message: str) -> None:
        """Publish a message to a Redis Pub/Sub channel."""
        await self._client.publish(channel, message)

    async def subscribe(self, channel: str) -> AsyncGenerator[str, None]:
        """Subscribe to *channel* and yield messages as they arrive.

        Usage::

            async for msg in cache.subscribe("events"):
                print(msg)
        """
        pubsub = self._client.pubsub()
        await pubsub.subscribe(channel)
        try:
            async for raw_message in pubsub.listen():
                if raw_message["type"] == "message":
                    data = raw_message["data"]
                    yield data if isinstance(data, str) else data.decode()
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()
