"""Initialize Elasticsearch indices for the Deep Genome Research platform.

Creates the following indices if they do not already exist:
  - protein_metadata
  - variant_metadata
  - literature_metadata

Run as:
    python -m scripts.init_elasticsearch
"""

from __future__ import annotations

import logging
import sys

from elasticsearch import Elasticsearch

logger = logging.getLogger(__name__)

ES_HOST = "localhost"
ES_PORT = 9200

INDICES: dict[str, dict] = {
    "protein_metadata": {
        "mappings": {
            "properties": {
                "accession": {"type": "keyword"},
                "name": {"type": "text"},
                "description": {"type": "text"},
                "organism": {"type": "keyword"},
                "gene_names": {"type": "text"},
                "org_id": {"type": "keyword"},
                "dataset_id": {"type": "keyword"},
                "sequence_length": {"type": "integer"},
                "molecular_weight": {"type": "float"},
            }
        }
    },
    "variant_metadata": {
        "mappings": {
            "properties": {
                "chrom": {"type": "keyword"},
                "pos": {"type": "long"},
                "ref": {"type": "keyword"},
                "alt": {"type": "keyword"},
                "gene": {"type": "keyword"},
                "consequence": {"type": "keyword"},
                "org_id": {"type": "keyword"},
                "dataset_id": {"type": "keyword"},
                "quality": {"type": "float"},
            }
        }
    },
    "literature_metadata": {
        "mappings": {
            "properties": {
                "pmid": {"type": "keyword"},
                "title": {"type": "text"},
                "abstract": {"type": "text"},
                "authors": {"type": "text"},
                "journal": {"type": "keyword"},
                "year": {"type": "integer"},
                "doi": {"type": "keyword"},
                "mesh_terms": {"type": "keyword"},
                "org_id": {"type": "keyword"},
            }
        }
    },
}


def init_elasticsearch(host: str = ES_HOST, port: int = ES_PORT) -> None:
    """Connect to Elasticsearch and create indices with mappings."""
    es = Elasticsearch(hosts=[{"host": host, "port": port, "scheme": "http"}])

    try:
        for index_name, body in INDICES.items():
            if es.indices.exists(index=index_name):
                logger.info("Index '%s' already exists — skipping.", index_name)
                continue

            logger.info("Creating index '%s' ...", index_name)
            es.indices.create(index=index_name, body=body)
            logger.info("Index '%s' created successfully.", index_name)

        logger.info("Elasticsearch initialization complete.")
    finally:
        es.close()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    try:
        init_elasticsearch()
    except Exception:
        logger.exception("Failed to initialize Elasticsearch indices.")
        sys.exit(1)


if __name__ == "__main__":
    main()
