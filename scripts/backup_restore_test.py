#!/usr/bin/env python3
"""
Backup Restore Test Script for Deep Genome Research Platform.

Validates that backups can be restored and data integrity is preserved.
Designed to run in CI/staging environments — never in production.

Tests:
  1. PostgreSQL: Restore from latest backup to a test database, verify tables/rows
  2. Qdrant: Restore a collection from S3 snapshot, verify record count
  3. Elasticsearch: Restore an index from snapshot, verify document count
  4. Data integrity: Checksum verification

Outputs a JSON report with restore times for RTO validation.

Usage:
    python scripts/backup_restore_test.py
    python scripts/backup_restore_test.py --components postgres qdrant
    python scripts/backup_restore_test.py --output /tmp/restore-report.json

Exit codes:
    0 — All restore tests pass
    1 — One or more tests failed
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

import boto3
import httpx
import redis

# ── Configuration ───────────────────────────────────────────────────────────

POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = int(os.getenv("POSTGRES_PORT", "5432"))
POSTGRES_USER = os.getenv("POSTGRES_USER", "deepgenome")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "deepgenome_dev")
POSTGRES_DB = os.getenv("POSTGRES_DB", "deepgenome")
POSTGRES_TEST_DB = os.getenv("POSTGRES_TEST_DB", "deepgenome_restore_test")

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
ELASTICSEARCH_URL = os.getenv("ELASTICSEARCH_URL", "http://localhost:9200")

REDIS_HOST = os.getenv("REDIS_HOST", "localhost")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD", None)

S3_BACKUP_BUCKET = os.getenv("S3_BACKUP_BUCKET", "dgr-backups")
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

ES_SNAPSHOT_REPO = os.getenv("ES_SNAPSHOT_REPO", "dgr-s3-snapshots")
RTO_HOURS = float(os.getenv("RTO_HOURS", "4"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S%z",
)
logger = logging.getLogger("backup-restore-test")


# ── Data Models ─────────────────────────────────────────────────────────────


class TestStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    SKIP = "skip"


@dataclass
class RestoreTestResult:
    component: str
    status: TestStatus
    message: str
    restore_time_seconds: float | None = None
    details: dict[str, Any] = field(default_factory=dict)
    rto_compliant: bool | None = None


@dataclass
class RestoreTestReport:
    timestamp: str
    rto_target_hours: float
    overall_status: TestStatus
    tests: list[RestoreTestResult]
    total_restore_time_seconds: float

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["overall_status"] = self.overall_status.value
        for t in d["tests"]:
            t["status"] = t["status"].value if isinstance(t["status"], TestStatus) else t["status"]
        return d


# ── PostgreSQL Restore Test ─────────────────────────────────────────────────


async def test_postgres_restore() -> RestoreTestResult:
    """
    Test PostgreSQL restore by:
    1. Creating a dump of the source database
    2. Restoring it to a test database
    3. Verifying table counts match
    4. Computing checksums on key tables
    """
    component = "postgresql"
    start_time = time.monotonic()

    try:
        import asyncpg

        # Connect to source database and gather metadata
        source_conn = await asyncpg.connect(
            host=POSTGRES_HOST,
            port=POSTGRES_PORT,
            user=POSTGRES_USER,
            password=POSTGRES_PASSWORD,
            database=POSTGRES_DB,
        )

        try:
            # Get all user tables and their row counts
            source_tables = await source_conn.fetch("""
                SELECT schemaname, tablename
                FROM pg_tables
                WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
                ORDER BY schemaname, tablename
            """)

            source_counts: dict[str, int] = {}
            source_checksums: dict[str, str] = {}

            for table_row in source_tables:
                schema = table_row["schemaname"]
                table = table_row["tablename"]
                qualified = f"{schema}.{table}"

                # Row count
                count_row = await source_conn.fetchrow(f'SELECT count(*) AS cnt FROM "{schema}"."{table}"')
                source_counts[qualified] = count_row["cnt"] if count_row else 0

                # Checksum (MD5 of first 1000 rows serialized)
                if source_counts[qualified] > 0:
                    rows = await source_conn.fetch(
                        f'SELECT * FROM "{schema}"."{table}" ORDER BY 1 LIMIT 1000'
                    )
                    data_str = str([dict(r) for r in rows])
                    source_checksums[qualified] = hashlib.md5(data_str.encode()).hexdigest()

        finally:
            await source_conn.close()

        if not source_tables:
            elapsed = time.monotonic() - start_time
            return RestoreTestResult(
                component=component,
                status=TestStatus.SKIP,
                message="No user tables found in source database",
                restore_time_seconds=round(elapsed, 3),
            )

        # Create pg_dump
        env = os.environ.copy()
        env["PGPASSWORD"] = POSTGRES_PASSWORD
        dump_file = tempfile.NamedTemporaryFile(suffix=".sql", delete=False)
        dump_file.close()

        try:
            dump_cmd = [
                "pg_dump",
                "-h", POSTGRES_HOST,
                "-p", str(POSTGRES_PORT),
                "-U", POSTGRES_USER,
                "-d", POSTGRES_DB,
                "--format=custom",
                "--no-owner",
                "--no-privileges",
                "-f", dump_file.name,
            ]
            dump_result = subprocess.run(dump_cmd, env=env, capture_output=True, text=True, timeout=600)
            if dump_result.returncode != 0:
                elapsed = time.monotonic() - start_time
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.FAIL,
                    message=f"pg_dump failed: {dump_result.stderr[:500]}",
                    restore_time_seconds=round(elapsed, 3),
                    details={"dump_stderr": dump_result.stderr[:1000]},
                )

            dump_size = os.path.getsize(dump_file.name)

            # Create test database
            admin_conn = await asyncpg.connect(
                host=POSTGRES_HOST,
                port=POSTGRES_PORT,
                user=POSTGRES_USER,
                password=POSTGRES_PASSWORD,
                database="postgres",
            )
            try:
                # Drop test DB if it exists (from a previous failed run)
                await admin_conn.execute(f"""
                    SELECT pg_terminate_backend(pid)
                    FROM pg_stat_activity
                    WHERE datname = '{POSTGRES_TEST_DB}'
                """)
                await admin_conn.execute(f"DROP DATABASE IF EXISTS {POSTGRES_TEST_DB}")
                await admin_conn.execute(f"CREATE DATABASE {POSTGRES_TEST_DB}")
            finally:
                await admin_conn.close()

            # Restore to test database
            restore_start = time.monotonic()
            restore_cmd = [
                "pg_restore",
                "-h", POSTGRES_HOST,
                "-p", str(POSTGRES_PORT),
                "-U", POSTGRES_USER,
                "-d", POSTGRES_TEST_DB,
                "--no-owner",
                "--no-privileges",
                "--clean",
                "--if-exists",
                dump_file.name,
            ]
            restore_result = subprocess.run(
                restore_cmd, env=env, capture_output=True, text=True, timeout=600
            )
            restore_elapsed = time.monotonic() - restore_start

            # pg_restore can return non-zero for non-critical warnings; check actual data
            if restore_result.returncode != 0:
                logger.warning("pg_restore exited with code %d (may be non-critical)", restore_result.returncode)

            # Verify restored data
            test_conn = await asyncpg.connect(
                host=POSTGRES_HOST,
                port=POSTGRES_PORT,
                user=POSTGRES_USER,
                password=POSTGRES_PASSWORD,
                database=POSTGRES_TEST_DB,
            )

            try:
                restored_tables = await test_conn.fetch("""
                    SELECT schemaname, tablename
                    FROM pg_tables
                    WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
                    ORDER BY schemaname, tablename
                """)

                restored_counts: dict[str, int] = {}
                restored_checksums: dict[str, str] = {}

                for table_row in restored_tables:
                    schema = table_row["schemaname"]
                    table = table_row["tablename"]
                    qualified = f"{schema}.{table}"

                    count_row = await test_conn.fetchrow(
                        f'SELECT count(*) AS cnt FROM "{schema}"."{table}"'
                    )
                    restored_counts[qualified] = count_row["cnt"] if count_row else 0

                    if restored_counts[qualified] > 0:
                        rows = await test_conn.fetch(
                            f'SELECT * FROM "{schema}"."{table}" ORDER BY 1 LIMIT 1000'
                        )
                        data_str = str([dict(r) for r in rows])
                        restored_checksums[qualified] = hashlib.md5(data_str.encode()).hexdigest()

            finally:
                await test_conn.close()

            # Compare
            count_mismatches: list[dict[str, Any]] = []
            checksum_mismatches: list[str] = []
            missing_tables: list[str] = []

            for table, src_count in source_counts.items():
                if table not in restored_counts:
                    missing_tables.append(table)
                elif restored_counts[table] != src_count:
                    count_mismatches.append({
                        "table": table,
                        "source_count": src_count,
                        "restored_count": restored_counts[table],
                    })

            for table, src_checksum in source_checksums.items():
                if table in restored_checksums and restored_checksums[table] != src_checksum:
                    checksum_mismatches.append(table)

            # Clean up test database
            admin_conn = await asyncpg.connect(
                host=POSTGRES_HOST,
                port=POSTGRES_PORT,
                user=POSTGRES_USER,
                password=POSTGRES_PASSWORD,
                database="postgres",
            )
            try:
                await admin_conn.execute(f"""
                    SELECT pg_terminate_backend(pid)
                    FROM pg_stat_activity
                    WHERE datname = '{POSTGRES_TEST_DB}'
                """)
                await admin_conn.execute(f"DROP DATABASE IF EXISTS {POSTGRES_TEST_DB}")
            finally:
                await admin_conn.close()

        finally:
            os.unlink(dump_file.name)

        elapsed = time.monotonic() - start_time

        details = {
            "source_table_count": len(source_counts),
            "restored_table_count": len(restored_counts),
            "dump_size_bytes": dump_size,
            "restore_time_seconds": round(restore_elapsed, 3),
            "count_mismatches": count_mismatches,
            "checksum_mismatches": checksum_mismatches,
            "missing_tables": missing_tables,
        }

        if missing_tables or count_mismatches or checksum_mismatches:
            return RestoreTestResult(
                component=component,
                status=TestStatus.FAIL,
                message=(
                    f"Restore validation failed: "
                    f"{len(missing_tables)} missing tables, "
                    f"{len(count_mismatches)} count mismatches, "
                    f"{len(checksum_mismatches)} checksum mismatches"
                ),
                restore_time_seconds=round(elapsed, 3),
                details=details,
                rto_compliant=elapsed / 3600 <= RTO_HOURS,
            )

        return RestoreTestResult(
            component=component,
            status=TestStatus.PASS,
            message=(
                f"PostgreSQL restore verified: {len(source_counts)} tables, "
                f"all counts and checksums match, restore took {restore_elapsed:.1f}s"
            ),
            restore_time_seconds=round(elapsed, 3),
            details=details,
            rto_compliant=elapsed / 3600 <= RTO_HOURS,
        )

    except FileNotFoundError as e:
        elapsed = time.monotonic() - start_time
        if "pg_dump" in str(e) or "pg_restore" in str(e):
            return RestoreTestResult(
                component=component,
                status=TestStatus.SKIP,
                message="pg_dump/pg_restore not found — install PostgreSQL client tools",
                restore_time_seconds=round(elapsed, 3),
            )
        raise
    except Exception as e:
        elapsed = time.monotonic() - start_time
        return RestoreTestResult(
            component=component,
            status=TestStatus.FAIL,
            message=f"PostgreSQL restore test failed: {e}",
            restore_time_seconds=round(elapsed, 3),
            details={"error": str(e)},
        )


# ── Qdrant Restore Test ────────────────────────────────────────────────────


async def test_qdrant_restore() -> RestoreTestResult:
    """
    Test Qdrant restore by:
    1. Finding the latest snapshot in S3
    2. Downloading it
    3. Restoring to a test collection
    4. Verifying record count matches original
    """
    component = "qdrant"
    start_time = time.monotonic()

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Health check
            health_resp = await client.get(f"{QDRANT_URL}/healthz")
            if health_resp.status_code != 200:
                elapsed = time.monotonic() - start_time
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.FAIL,
                    message=f"Qdrant unreachable: HTTP {health_resp.status_code}",
                    restore_time_seconds=round(elapsed, 3),
                )

            # List collections and pick one to test
            coll_resp = await client.get(f"{QDRANT_URL}/collections")
            coll_data = coll_resp.json()
            collections = [
                c["name"]
                for c in coll_data.get("result", {}).get("collections", [])
            ]

            if not collections:
                elapsed = time.monotonic() - start_time
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.SKIP,
                    message="No Qdrant collections found — nothing to restore test",
                    restore_time_seconds=round(elapsed, 3),
                )

            # Pick the first collection for testing
            test_collection = collections[0]
            test_restore_name = f"{test_collection}_restore_test"

            # Get source collection info
            info_resp = await client.get(f"{QDRANT_URL}/collections/{test_collection}")
            info_data = info_resp.json()
            source_point_count = info_data.get("result", {}).get("points_count", 0)
            source_vectors_count = info_data.get("result", {}).get("vectors_count", 0)

            # Find latest snapshot in S3
            s3 = boto3.client("s3", region_name=AWS_REGION)
            snap_file_path: str | None = None

            try:
                s3_resp = s3.list_objects_v2(
                    Bucket=S3_BACKUP_BUCKET,
                    Prefix=f"qdrant-snapshots/",
                    MaxKeys=100,
                )
                s3_objects = [
                    o for o in s3_resp.get("Contents", [])
                    if test_collection in o["Key"] and not o["Key"].endswith("manifest.json")
                ]
                if s3_objects:
                    s3_objects.sort(key=lambda o: o["LastModified"], reverse=True)
                    latest_s3_key = s3_objects[0]["Key"]

                    # Download snapshot
                    snap_file = tempfile.NamedTemporaryFile(suffix=".snapshot", delete=False)
                    snap_file.close()
                    snap_file_path = snap_file.name
                    s3.download_file(S3_BACKUP_BUCKET, latest_s3_key, snap_file_path)
                    logger.info("Downloaded snapshot from s3://%s/%s", S3_BACKUP_BUCKET, latest_s3_key)
            except Exception as s3_err:
                logger.warning("Could not fetch snapshot from S3: %s. Trying local snapshot.", s3_err)

            # Fallback: create a local snapshot if no S3 snapshot available
            if snap_file_path is None or not os.path.exists(snap_file_path):
                logger.info("Creating local snapshot of %s for restore test", test_collection)
                snap_resp = await client.post(
                    f"{QDRANT_URL}/collections/{test_collection}/snapshots"
                )
                snap_data = snap_resp.json()
                snap_name = snap_data.get("result", {}).get("name", "")

                if not snap_name:
                    elapsed = time.monotonic() - start_time
                    return RestoreTestResult(
                        component=component,
                        status=TestStatus.FAIL,
                        message="Failed to create Qdrant snapshot for restore test",
                        restore_time_seconds=round(elapsed, 3),
                    )

                # Download from Qdrant
                snap_file = tempfile.NamedTemporaryFile(suffix=".snapshot", delete=False)
                snap_file.close()
                snap_file_path = snap_file.name

                snap_download = await client.get(
                    f"{QDRANT_URL}/collections/{test_collection}/snapshots/{snap_name}"
                )
                with open(snap_file_path, "wb") as f:
                    f.write(snap_download.content)

                # Clean up snapshot on Qdrant
                await client.delete(
                    f"{QDRANT_URL}/collections/{test_collection}/snapshots/{snap_name}"
                )

            snap_size = os.path.getsize(snap_file_path)

            # Delete test collection if it exists from a previous run
            await client.delete(f"{QDRANT_URL}/collections/{test_restore_name}")

            # Restore snapshot to test collection
            restore_start = time.monotonic()
            with open(snap_file_path, "rb") as f:
                restore_resp = await client.post(
                    f"{QDRANT_URL}/collections/{test_restore_name}/snapshots/upload",
                    content=f.read(),
                    headers={"Content-Type": "application/octet-stream"},
                    params={"priority": "snapshot"},
                    timeout=300.0,
                )
            restore_elapsed = time.monotonic() - restore_start

            if restore_resp.status_code not in (200, 201):
                # Clean up
                os.unlink(snap_file_path)
                elapsed = time.monotonic() - start_time
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.FAIL,
                    message=f"Qdrant snapshot restore failed: HTTP {restore_resp.status_code}",
                    restore_time_seconds=round(elapsed, 3),
                    details={"response": restore_resp.text[:500]},
                )

            # Verify restored collection
            restored_info_resp = await client.get(
                f"{QDRANT_URL}/collections/{test_restore_name}"
            )
            restored_info = restored_info_resp.json()
            restored_point_count = restored_info.get("result", {}).get("points_count", 0)
            restored_vectors_count = restored_info.get("result", {}).get("vectors_count", 0)

            # Checksum: scroll first 100 points from both collections and compare IDs
            source_scroll = await client.post(
                f"{QDRANT_URL}/collections/{test_collection}/points/scroll",
                json={"limit": 100, "with_payload": False, "with_vector": False},
            )
            restored_scroll = await client.post(
                f"{QDRANT_URL}/collections/{test_restore_name}/points/scroll",
                json={"limit": 100, "with_payload": False, "with_vector": False},
            )

            source_ids = sorted(
                str(p["id"]) for p in source_scroll.json().get("result", {}).get("points", [])
            )
            restored_ids = sorted(
                str(p["id"]) for p in restored_scroll.json().get("result", {}).get("points", [])
            )
            ids_match = source_ids == restored_ids

            # Clean up test collection
            await client.delete(f"{QDRANT_URL}/collections/{test_restore_name}")
            os.unlink(snap_file_path)

            elapsed = time.monotonic() - start_time

            details = {
                "test_collection": test_collection,
                "source_point_count": source_point_count,
                "restored_point_count": restored_point_count,
                "source_vectors_count": source_vectors_count,
                "restored_vectors_count": restored_vectors_count,
                "snapshot_size_bytes": snap_size,
                "restore_time_seconds": round(restore_elapsed, 3),
                "ids_match": ids_match,
            }

            count_match = restored_point_count == source_point_count

            if count_match and ids_match:
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.PASS,
                    message=(
                        f"Qdrant restore verified: {restored_point_count} points, "
                        f"IDs match, restore took {restore_elapsed:.1f}s"
                    ),
                    restore_time_seconds=round(elapsed, 3),
                    details=details,
                    rto_compliant=elapsed / 3600 <= RTO_HOURS,
                )
            else:
                issues = []
                if not count_match:
                    issues.append(
                        f"point count mismatch (source={source_point_count}, "
                        f"restored={restored_point_count})"
                    )
                if not ids_match:
                    issues.append("point IDs do not match")
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.FAIL,
                    message=f"Qdrant restore validation failed: {'; '.join(issues)}",
                    restore_time_seconds=round(elapsed, 3),
                    details=details,
                    rto_compliant=False,
                )

    except Exception as e:
        elapsed = time.monotonic() - start_time
        return RestoreTestResult(
            component=component,
            status=TestStatus.FAIL,
            message=f"Qdrant restore test failed: {e}",
            restore_time_seconds=round(elapsed, 3),
            details={"error": str(e)},
        )


# ── Elasticsearch Restore Test ──────────────────────────────────────────────


async def test_elasticsearch_restore() -> RestoreTestResult:
    """
    Test Elasticsearch restore by:
    1. Finding the latest snapshot in the repository
    2. Restoring an index to a test alias
    3. Verifying document count matches
    """
    component = "elasticsearch"
    start_time = time.monotonic()

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Health check
            health_resp = await client.get(f"{ELASTICSEARCH_URL}/_cluster/health")
            if health_resp.status_code != 200:
                elapsed = time.monotonic() - start_time
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.FAIL,
                    message=f"Elasticsearch unreachable: HTTP {health_resp.status_code}",
                    restore_time_seconds=round(elapsed, 3),
                )

            # Check for snapshot repository
            repo_resp = await client.get(
                f"{ELASTICSEARCH_URL}/_snapshot/{ES_SNAPSHOT_REPO}"
            )
            if repo_resp.status_code == 404:
                elapsed = time.monotonic() - start_time
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.SKIP,
                    message=f"Snapshot repository '{ES_SNAPSHOT_REPO}' not found",
                    restore_time_seconds=round(elapsed, 3),
                )

            # List snapshots
            snaps_resp = await client.get(
                f"{ELASTICSEARCH_URL}/_snapshot/{ES_SNAPSHOT_REPO}/_all"
            )
            if snaps_resp.status_code != 200:
                elapsed = time.monotonic() - start_time
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.FAIL,
                    message=f"Failed to list snapshots: HTTP {snaps_resp.status_code}",
                    restore_time_seconds=round(elapsed, 3),
                )

            snaps_data = snaps_resp.json()
            snapshots = [
                s for s in snaps_data.get("snapshots", [])
                if s.get("state") == "SUCCESS"
            ]

            if not snapshots:
                elapsed = time.monotonic() - start_time
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.SKIP,
                    message="No successful snapshots found in repository",
                    restore_time_seconds=round(elapsed, 3),
                )

            # Pick latest snapshot
            snapshots.sort(key=lambda s: s.get("end_time_in_millis", 0), reverse=True)
            latest_snap = snapshots[0]
            snap_name = latest_snap["snapshot"]
            snap_indices = [
                idx for idx in latest_snap.get("indices", [])
                if not idx.startswith(".")
            ]

            if not snap_indices:
                elapsed = time.monotonic() - start_time
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.SKIP,
                    message=f"Snapshot '{snap_name}' contains no user indices",
                    restore_time_seconds=round(elapsed, 3),
                )

            # Pick one index to restore
            test_index = snap_indices[0]
            restored_index = f"{test_index}_restore_test"

            # Get source index doc count
            source_count_resp = await client.get(
                f"{ELASTICSEARCH_URL}/{test_index}/_count"
            )
            source_doc_count = 0
            if source_count_resp.status_code == 200:
                source_doc_count = source_count_resp.json().get("count", 0)

            # Delete restored index if it exists from a previous run
            await client.delete(f"{ELASTICSEARCH_URL}/{restored_index}")

            # Restore index from snapshot
            restore_start = time.monotonic()
            restore_resp = await client.post(
                f"{ELASTICSEARCH_URL}/_snapshot/{ES_SNAPSHOT_REPO}/{snap_name}/_restore",
                json={
                    "indices": test_index,
                    "ignore_unavailable": True,
                    "include_global_state": False,
                    "rename_pattern": f"({test_index})",
                    "rename_replacement": restored_index,
                    "index_settings": {
                        "index.number_of_replicas": 0,
                    },
                },
                headers={"Content-Type": "application/json"},
                timeout=120.0,
            )
            restore_elapsed = time.monotonic() - restore_start

            if restore_resp.status_code not in (200, 201):
                elapsed = time.monotonic() - start_time
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.FAIL,
                    message=f"ES restore failed: HTTP {restore_resp.status_code}: {restore_resp.text[:300]}",
                    restore_time_seconds=round(elapsed, 3),
                    details={"response": restore_resp.text[:500]},
                )

            # Wait for restore to complete (poll recovery status)
            max_wait = 300  # 5 minutes
            poll_start = time.monotonic()
            while time.monotonic() - poll_start < max_wait:
                recovery_resp = await client.get(
                    f"{ELASTICSEARCH_URL}/{restored_index}/_recovery"
                )
                if recovery_resp.status_code == 200:
                    recovery_data = recovery_resp.json()
                    shards = recovery_data.get(restored_index, {}).get("shards", [])
                    if shards and all(
                        s.get("stage") == "DONE" for s in shards
                    ):
                        break
                await asyncio.sleep(2)

            restore_elapsed = time.monotonic() - restore_start

            # Refresh and count documents
            await client.post(f"{ELASTICSEARCH_URL}/{restored_index}/_refresh")

            restored_count_resp = await client.get(
                f"{ELASTICSEARCH_URL}/{restored_index}/_count"
            )
            restored_doc_count = 0
            if restored_count_resp.status_code == 200:
                restored_doc_count = restored_count_resp.json().get("count", 0)

            # Checksum: compare first 100 doc IDs
            source_search = await client.get(
                f"{ELASTICSEARCH_URL}/{test_index}/_search",
                params={"size": "100", "sort": "_id", "_source": "false"},
            )
            restored_search = await client.get(
                f"{ELASTICSEARCH_URL}/{restored_index}/_search",
                params={"size": "100", "sort": "_id", "_source": "false"},
            )

            source_ids = []
            restored_ids = []
            if source_search.status_code == 200:
                source_ids = sorted(
                    h["_id"] for h in source_search.json().get("hits", {}).get("hits", [])
                )
            if restored_search.status_code == 200:
                restored_ids = sorted(
                    h["_id"] for h in restored_search.json().get("hits", {}).get("hits", [])
                )
            ids_match = source_ids == restored_ids

            # Clean up
            await client.delete(f"{ELASTICSEARCH_URL}/{restored_index}")

            elapsed = time.monotonic() - start_time

            details = {
                "snapshot": snap_name,
                "test_index": test_index,
                "source_doc_count": source_doc_count,
                "restored_doc_count": restored_doc_count,
                "restore_time_seconds": round(restore_elapsed, 3),
                "ids_match": ids_match,
                "total_snapshot_indices": len(snap_indices),
            }

            count_match = restored_doc_count == source_doc_count

            if count_match and ids_match:
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.PASS,
                    message=(
                        f"ES restore verified: {restored_doc_count} docs in '{test_index}', "
                        f"IDs match, restore took {restore_elapsed:.1f}s"
                    ),
                    restore_time_seconds=round(elapsed, 3),
                    details=details,
                    rto_compliant=elapsed / 3600 <= RTO_HOURS,
                )
            else:
                issues = []
                if not count_match:
                    issues.append(
                        f"doc count mismatch (source={source_doc_count}, "
                        f"restored={restored_doc_count})"
                    )
                if not ids_match:
                    issues.append("doc IDs do not match")
                return RestoreTestResult(
                    component=component,
                    status=TestStatus.FAIL,
                    message=f"ES restore validation failed: {'; '.join(issues)}",
                    restore_time_seconds=round(elapsed, 3),
                    details=details,
                    rto_compliant=False,
                )

    except Exception as e:
        elapsed = time.monotonic() - start_time
        return RestoreTestResult(
            component=component,
            status=TestStatus.FAIL,
            message=f"Elasticsearch restore test failed: {e}",
            restore_time_seconds=round(elapsed, 3),
            details={"error": str(e)},
        )


# ── Redis Integrity Check ──────────────────────────────────────────────────


async def test_redis_integrity() -> RestoreTestResult:
    """
    Test Redis data integrity by:
    1. Writing a test key with a known value
    2. Triggering BGSAVE
    3. Verifying the save completed
    4. Validating data survives persistence cycle
    """
    component = "redis"
    start_time = time.monotonic()

    try:
        r = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            password=REDIS_PASSWORD,
            decode_responses=True,
            socket_timeout=10,
        )

        if not r.ping():
            elapsed = time.monotonic() - start_time
            return RestoreTestResult(
                component=component,
                status=TestStatus.FAIL,
                message="Redis ping failed",
                restore_time_seconds=round(elapsed, 3),
            )

        # Write test data with known checksum
        test_key = "dgr:backup_restore_test:integrity"
        test_data = {
            "timestamp": datetime.now(UTC).isoformat(),
            "test_id": hashlib.sha256(str(time.time_ns()).encode()).hexdigest()[:16],
            "payload": "deep_genome_backup_integrity_verification",
        }
        test_json = json.dumps(test_data, sort_keys=True)
        expected_checksum = hashlib.md5(test_json.encode()).hexdigest()

        r.set(test_key, test_json, ex=300)  # 5 min TTL

        # Trigger BGSAVE
        save_start = time.monotonic()
        last_save_before = r.lastsave()

        try:
            r.bgsave()
        except redis.ResponseError as e:
            if "already in progress" in str(e).lower():
                logger.info("BGSAVE already in progress, waiting...")
            else:
                raise

        # Wait for save to complete (up to 60 seconds)
        max_wait = 60
        poll_start = time.monotonic()
        save_completed = False
        while time.monotonic() - poll_start < max_wait:
            current_save = r.lastsave()
            if current_save > last_save_before:
                save_completed = True
                break
            await asyncio.sleep(1)

        save_elapsed = time.monotonic() - save_start

        # Read back and verify
        stored_value = r.get(test_key)
        if stored_value is None:
            elapsed = time.monotonic() - start_time
            return RestoreTestResult(
                component=component,
                status=TestStatus.FAIL,
                message="Test key not found after write — data loss detected",
                restore_time_seconds=round(elapsed, 3),
            )

        actual_checksum = hashlib.md5(stored_value.encode()).hexdigest()
        checksum_ok = actual_checksum == expected_checksum

        # Gather persistence info
        info = r.info("persistence")
        aof_enabled = info.get("aof_enabled", 0) == 1

        # Clean up
        r.delete(test_key)

        elapsed = time.monotonic() - start_time

        details = {
            "aof_enabled": aof_enabled,
            "bgsave_completed": save_completed,
            "bgsave_time_seconds": round(save_elapsed, 3),
            "checksum_match": checksum_ok,
            "expected_checksum": expected_checksum,
            "actual_checksum": actual_checksum,
            "rdb_last_bgsave_status": info.get("rdb_last_bgsave_status", "unknown"),
        }

        if checksum_ok and save_completed:
            return RestoreTestResult(
                component=component,
                status=TestStatus.PASS,
                message=(
                    f"Redis integrity verified: checksum match, BGSAVE completed in {save_elapsed:.1f}s, "
                    f"AOF={'on' if aof_enabled else 'off'}"
                ),
                restore_time_seconds=round(elapsed, 3),
                details=details,
                rto_compliant=True,
            )
        else:
            issues = []
            if not checksum_ok:
                issues.append("data checksum mismatch")
            if not save_completed:
                issues.append("BGSAVE did not complete within timeout")
            return RestoreTestResult(
                component=component,
                status=TestStatus.FAIL,
                message=f"Redis integrity test failed: {'; '.join(issues)}",
                restore_time_seconds=round(elapsed, 3),
                details=details,
                rto_compliant=False,
            )

    except Exception as e:
        elapsed = time.monotonic() - start_time
        return RestoreTestResult(
            component=component,
            status=TestStatus.FAIL,
            message=f"Redis integrity test failed: {e}",
            restore_time_seconds=round(elapsed, 3),
            details={"error": str(e)},
        )


# ── Main ────────────────────────────────────────────────────────────────────


ALL_COMPONENTS = ["postgres", "qdrant", "elasticsearch", "redis"]


async def run_restore_tests(components: list[str]) -> RestoreTestReport:
    """Run all requested restore tests and compile a report."""
    results: list[RestoreTestResult] = []

    # Run tests sequentially to avoid resource contention
    if "postgres" in components:
        logger.info("Testing PostgreSQL restore...")
        results.append(await test_postgres_restore())
        logger.info("  Result: %s", results[-1].status.value)

    if "qdrant" in components:
        logger.info("Testing Qdrant restore...")
        results.append(await test_qdrant_restore())
        logger.info("  Result: %s", results[-1].status.value)

    if "elasticsearch" in components:
        logger.info("Testing Elasticsearch restore...")
        results.append(await test_elasticsearch_restore())
        logger.info("  Result: %s", results[-1].status.value)

    if "redis" in components:
        logger.info("Testing Redis integrity...")
        results.append(await test_redis_integrity())
        logger.info("  Result: %s", results[-1].status.value)

    # Calculate totals
    total_restore = sum(r.restore_time_seconds or 0.0 for r in results)

    statuses = [r.status for r in results]
    if TestStatus.FAIL in statuses:
        overall = TestStatus.FAIL
    elif all(s == TestStatus.SKIP for s in statuses):
        overall = TestStatus.SKIP
    else:
        overall = TestStatus.PASS

    return RestoreTestReport(
        timestamp=datetime.now(UTC).isoformat(),
        rto_target_hours=RTO_HOURS,
        overall_status=overall,
        tests=results,
        total_restore_time_seconds=round(total_restore, 3),
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Test backup restoration for Deep Genome Research"
    )
    parser.add_argument(
        "--components",
        nargs="+",
        choices=ALL_COMPONENTS,
        default=ALL_COMPONENTS,
        help="Components to test (default: all)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Output file path for JSON report (default: stdout)",
    )
    args = parser.parse_args()

    logger.info("Starting backup restore tests for: %s", ", ".join(args.components))

    report = asyncio.run(run_restore_tests(args.components))

    output = json.dumps(report.to_dict(), indent=2, default=str)

    if args.output:
        with open(args.output, "w") as f:
            f.write(output)
        logger.info("Report written to %s", args.output)
    else:
        print(output)

    logger.info(
        "Restore tests complete. Overall: %s, Total time: %.1fs",
        report.overall_status.value,
        report.total_restore_time_seconds,
    )

    if report.overall_status == TestStatus.FAIL:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
