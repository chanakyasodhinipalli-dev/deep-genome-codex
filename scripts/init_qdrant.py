"""Initialize Qdrant collections for the Deep Genome Research platform.

Creates the following collections if they do not already exist:
  - protein_embeddings  (dim=1280, Cosine)
  - dna_embeddings      (dim=768,  Cosine)
  - literature_embeddings (dim=768, Cosine)

Run as:
    python -m scripts.init_qdrant
"""

from __future__ import annotations

import asyncio
import logging
import sys

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    PayloadSchemaType,
    VectorParams,
)

logger = logging.getLogger(__name__)

QDRANT_HOST = "localhost"
QDRANT_PORT = 6333

COLLECTIONS: list[dict] = [
    {
        "name": "protein_embeddings",
        "vectors": VectorParams(size=1280, distance=Distance.COSINE),
        "payload_indices": [
            ("org_id", PayloadSchemaType.KEYWORD),
            ("dataset_id", PayloadSchemaType.KEYWORD),
            ("organism", PayloadSchemaType.KEYWORD),
            ("accession", PayloadSchemaType.KEYWORD),
        ],
    },
    {
        "name": "dna_embeddings",
        "vectors": VectorParams(size=768, distance=Distance.COSINE),
        "payload_indices": [
            ("org_id", PayloadSchemaType.KEYWORD),
            ("dataset_id", PayloadSchemaType.KEYWORD),
            ("chromosome", PayloadSchemaType.KEYWORD),
        ],
    },
    {
        "name": "literature_embeddings",
        "vectors": VectorParams(size=768, distance=Distance.COSINE),
        "payload_indices": [
            ("org_id", PayloadSchemaType.KEYWORD),
            ("pmid", PayloadSchemaType.KEYWORD),
            ("doi", PayloadSchemaType.KEYWORD),
            ("year", PayloadSchemaType.INTEGER),
        ],
    },
]


async def init_qdrant(host: str = QDRANT_HOST, port: int = QDRANT_PORT) -> None:
    """Connect to Qdrant and create collections with payload indices."""
    client = AsyncQdrantClient(host=host, port=port)

    try:
        existing = await client.get_collections()
        existing_names = {c.name for c in existing.collections}

        for spec in COLLECTIONS:
            name: str = spec["name"]
            if name in existing_names:
                logger.info("Collection '%s' already exists — skipping.", name)
                continue

            logger.info("Creating collection '%s' ...", name)
            await client.create_collection(
                collection_name=name,
                vectors_config=spec["vectors"],
            )

            for field_name, field_type in spec["payload_indices"]:
                logger.info(
                    "  Creating payload index '%s' (%s) on '%s'.",
                    field_name,
                    field_type,
                    name,
                )
                await client.create_payload_index(
                    collection_name=name,
                    field_name=field_name,
                    field_schema=field_type,
                )

            logger.info("Collection '%s' created successfully.", name)

        logger.info("Qdrant initialization complete.")
    finally:
        await client.close()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    try:
        asyncio.run(init_qdrant())
    except Exception:
        logger.exception("Failed to initialize Qdrant collections.")
        sys.exit(1)


if __name__ == "__main__":
    main()
