"""Event bus for inter-service communication over Redis Pub/Sub."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Any

import orjson
from pydantic import BaseModel, Field
from redis.asyncio import Redis


class Event(BaseModel):
    """Envelope for an inter-service event."""

    event_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    source_service: str
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def serialize(self) -> str:
        """Serialize the event to a JSON string using orjson."""
        return orjson.dumps(self.model_dump(), default=str).decode()

    @classmethod
    def deserialize(cls, raw: str | bytes) -> Event:
        """Deserialize a JSON string into an ``Event``."""
        data = orjson.loads(raw)
        return cls(**data)


# Type alias for handler coroutines
EventHandler = Callable[[Event], Coroutine[Any, Any, None]]


class EventBus:
    """Simple event bus backed by Redis Pub/Sub.

    Usage::

        bus = EventBus(redis_client, source_service="sequence")

        async def on_analysis_complete(event: Event) -> None:
            print(event.payload)

        await bus.subscribe("analysis.complete", on_analysis_complete)
        await bus.start()       # blocks, run in a background task
        ...
        await bus.stop()
    """

    def __init__(self, redis: Redis, source_service: str) -> None:
        self._redis = redis
        self._source_service = source_service
        self._handlers: dict[str, list[EventHandler]] = {}
        self._pubsub = redis.pubsub()
        self._running = False
        self._task: asyncio.Task[None] | None = None

    async def publish(self, event: Event) -> None:
        """Publish an event to the channel named after its ``event_type``."""
        await self._redis.publish(event.event_type, event.serialize())

    async def emit(self, event_type: str, payload: dict[str, Any] | None = None) -> None:
        """Convenience helper that builds an ``Event`` and publishes it."""
        event = Event(
            event_type=event_type,
            payload=payload or {},
            source_service=self._source_service,
        )
        await self.publish(event)

    async def subscribe(self, event_type: str, handler: EventHandler) -> None:
        """Register a handler for a given event type.

        The handler is an ``async def`` that receives an ``Event``.
        Multiple handlers can be registered for the same event type.
        """
        if event_type not in self._handlers:
            self._handlers[event_type] = []
            await self._pubsub.subscribe(event_type)
        self._handlers[event_type].append(handler)

    async def start(self) -> None:
        """Start the listening loop.

        This method runs indefinitely; launch it as an ``asyncio.Task``::

            task = asyncio.create_task(bus.start())
        """
        self._running = True
        async for raw_message in self._pubsub.listen():
            if not self._running:
                break
            if raw_message["type"] != "message":
                continue

            channel = raw_message["channel"]
            if isinstance(channel, bytes):
                channel = channel.decode()

            handlers = self._handlers.get(channel, [])
            if not handlers:
                continue

            event = Event.deserialize(raw_message["data"])
            for handler in handlers:
                try:
                    await handler(event)
                except Exception:
                    # Swallow handler errors so the bus keeps running.
                    # In production you would log this via structlog.
                    import traceback

                    traceback.print_exc()

    async def stop(self) -> None:
        """Signal the listening loop to stop and clean up."""
        self._running = False
        await self._pubsub.unsubscribe()
        await self._pubsub.aclose()
