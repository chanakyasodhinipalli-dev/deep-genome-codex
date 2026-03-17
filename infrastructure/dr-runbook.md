# Deep Genome Research — Disaster Recovery Runbook

**Version:** 1.0
**Last Updated:** 2026-03-17
**Owner:** Platform Engineering Team, AI.MeD Technologies
**Classification:** Internal — Confidential

---

## Recovery Objectives

| Metric | Target | Measurement |
|--------|--------|-------------|
| **RTO** (Recovery Time Objective) | 4 hours | Time from incident declaration to full service restoration |
| **RPO** (Recovery Point Objective) | 1 hour | Maximum acceptable data loss window |

---

## 1. Escalation Chain

### Severity Levels

| Level | Description | Response Time | Escalation |
|-------|-------------|---------------|------------|
| **SEV-1** | Full platform outage, data loss risk | 15 minutes | CTO + On-call engineer + DevOps lead |
| **SEV-2** | Major service degradation, single region down | 30 minutes | On-call engineer + DevOps lead |
| **SEV-3** | Single component failure, no data loss | 1 hour | On-call engineer |

### Contact Chain

1. **On-call Engineer** — PagerDuty rotation (first responder)
2. **DevOps Lead** — Platform infrastructure owner
3. **CTO** — Final escalation, customer communication authority
4. **AWS TAM** — Infrastructure-level incidents (via AWS Support)

### Communication

- **Internal:** Slack `#incident-response` channel
- **Status page:** Update within 15 minutes of SEV-1/SEV-2 declaration
- **Customer notification:** Within 30 minutes for data-affecting incidents

---

## 2. PostgreSQL (RDS / Aurora Global Database)

### 2.1 Single-Region RDS Failover

**When:** Primary RDS instance failure, AZ outage

```bash
# Step 1: Check current instance status
aws rds describe-db-instances \
  --db-instance-identifier dgr-production-postgres \
  --query 'DBInstances[0].{Status:DBInstanceStatus,AZ:AvailabilityZone,MultiAZ:MultiAZ}'

# Step 2: Initiate failover (Multi-AZ automatic, but can be forced)
aws rds reboot-db-instance \
  --db-instance-identifier dgr-production-postgres \
  --force-failover

# Step 3: Monitor failover progress (typically 60-120 seconds)
watch -n 5 'aws rds describe-events \
  --source-identifier dgr-production-postgres \
  --source-type db-instance \
  --duration 30 \
  --query "Events[*].{Time:Date,Message:Message}" \
  --output table'

# Step 4: Verify new primary endpoint resolves
nslookup dgr-production-postgres.xxxx.us-east-1.rds.amazonaws.com

# Step 5: Verify application connectivity
kubectl exec -n deep-genome deploy/auth -- python -c "
import asyncpg, asyncio
async def check():
    conn = await asyncpg.connect(dsn='$DATABASE_URL')
    row = await conn.fetchrow('SELECT now(), pg_is_in_recovery()')
    print(f'Time: {row[0]}, In Recovery: {row[1]}')
    await conn.close()
asyncio.run(check())
"
```

**Expected duration:** 1-2 minutes (Multi-AZ failover)

### 2.2 Aurora Global Database — Cross-Region Promotion

**When:** Full region failure, regional disaster

```bash
# Step 1: Identify global cluster and secondary region
aws rds describe-global-clusters \
  --global-cluster-identifier dgr-global-cluster \
  --query 'GlobalClusters[0].GlobalClusterMembers[*].{ARN:DBClusterArn,Writer:IsWriter}'

# Step 2: Detach secondary cluster and promote
# WARNING: This is a one-way operation — the old primary cannot rejoin automatically
aws rds failover-global-cluster \
  --global-cluster-identifier dgr-global-cluster \
  --target-db-cluster-identifier arn:aws:rds:us-west-2:ACCOUNT:cluster:dgr-secondary-cluster

# Step 3: Monitor promotion (typically 1-5 minutes)
watch -n 10 'aws rds describe-db-clusters \
  --db-cluster-identifier dgr-secondary-cluster \
  --query "DBClusters[0].{Status:Status,Endpoint:Endpoint}" \
  --region us-west-2'

# Step 4: Update DNS to point to new primary
aws route53 change-resource-record-sets \
  --hosted-zone-id Z_HOSTED_ZONE_ID \
  --change-batch '{
    "Changes": [{
      "Action": "UPSERT",
      "ResourceRecordSet": {
        "Name": "db.deepgenome.ai",
        "Type": "CNAME",
        "TTL": 60,
        "ResourceRecords": [{"Value": "dgr-secondary-cluster.cluster-xxxx.us-west-2.rds.amazonaws.com"}]
      }
    }]
  }'

# Step 5: Update application configurations
kubectl set env deployment --all -n deep-genome \
  DATABASE_URL="postgresql+asyncpg://deepgenome:$DB_PASSWORD@db.deepgenome.ai:5432/deepgenome"

# Step 6: Restart application pods to pick up new connection
kubectl rollout restart deployment -n deep-genome
```

**Expected duration:** 5-15 minutes

### 2.3 Point-in-Time Restore from Snapshot

**When:** Data corruption, accidental deletion

```bash
# Step 1: List available snapshots
aws rds describe-db-snapshots \
  --db-instance-identifier dgr-production-postgres \
  --snapshot-type automated \
  --query 'DBSnapshots | sort_by(@, &SnapshotCreateTime) | [-5:].{ID:DBSnapshotIdentifier,Time:SnapshotCreateTime,Status:Status}' \
  --output table

# Step 2: Restore to a new instance for verification
aws rds restore-db-instance-from-db-snapshot \
  --db-instance-identifier dgr-restore-verification \
  --db-snapshot-identifier rds:dgr-production-postgres-2026-03-17-03-00 \
  --db-instance-class db.r6g.xlarge \
  --db-subnet-group-name dgr-production-db-subnet \
  --vpc-security-group-ids sg-XXXXXXXX

# Step 3: Wait for restore (typically 15-30 minutes depending on size)
aws rds wait db-instance-available \
  --db-instance-identifier dgr-restore-verification

# Step 4: Verify data integrity on restored instance
psql -h dgr-restore-verification.xxxx.rds.amazonaws.com -U deepgenome -d deepgenome \
  -c "SELECT schemaname, tablename, n_live_tup FROM pg_stat_user_tables ORDER BY n_live_tup DESC LIMIT 20;"

# Step 5: If verified, promote restored instance (swap DNS or update config)
# Step 6: Delete verification instance when no longer needed
aws rds delete-db-instance \
  --db-instance-identifier dgr-restore-verification \
  --skip-final-snapshot
```

**Expected duration:** 20-45 minutes

---

## 3. Redis (ElastiCache)

### 3.1 ElastiCache Failover

**When:** Primary node failure

```bash
# Step 1: Check replication group status
aws elasticache describe-replication-groups \
  --replication-group-id dgr-production-redis \
  --query 'ReplicationGroups[0].{Status:Status,Nodes:NodeGroups[0].NodeGroupMembers[*].{Role:CurrentRole,AZ:PreferredAvailabilityZone,Status:CacheClusterStatus}}'

# Step 2: Force failover (if automatic failover hasn't triggered)
aws elasticache test-failover \
  --replication-group-id dgr-production-redis \
  --node-group-id 0001

# Step 3: Monitor failover
watch -n 5 'aws elasticache describe-events \
  --source-type replication-group \
  --source-identifier dgr-production-redis \
  --duration 30 \
  --query "Events[*].{Time:Date,Message:Message}" \
  --output table'

# Step 4: Verify connectivity
kubectl exec -n deep-genome deploy/auth -- python -c "
import redis
r = redis.Redis.from_url('$REDIS_URL')
print(f'Ping: {r.ping()}')
info = r.info('replication')
print(f'Role: {info[\"role\"]}, Connected slaves: {info.get(\"connected_slaves\", 0)}')
"
```

**Expected duration:** < 1 minute (automatic failover)

### 3.2 Redis Restore from Snapshot

**When:** Data corruption, cache poisoning

```bash
# Step 1: List available snapshots
aws elasticache describe-snapshots \
  --replication-group-id dgr-production-redis \
  --query 'Snapshots | sort_by(@, &NodeSnapshots[0].SnapshotCreateTime) | [-5:].{Name:SnapshotName,Time:NodeSnapshots[0].SnapshotCreateTime,Status:SnapshotStatus}'

# Step 2: Create new cluster from snapshot
aws elasticache create-replication-group \
  --replication-group-id dgr-redis-restored \
  --replication-group-description "Restored from backup" \
  --snapshot-name dgr-production-redis-2026-03-17-00-00 \
  --cache-node-type cache.r6g.large \
  --cache-subnet-group-name dgr-production-cache-subnet \
  --security-group-ids sg-XXXXXXXX \
  --automatic-failover-enabled \
  --num-cache-clusters 2

# Step 3: Wait for cluster to be available
aws elasticache wait replication-group-available \
  --replication-group-id dgr-redis-restored

# Step 4: Update application config to use restored cluster
kubectl set env deployment --all -n deep-genome \
  REDIS_URL="redis://dgr-redis-restored.xxxx.cache.amazonaws.com:6379/0"

# Step 5: Restart pods
kubectl rollout restart deployment -n deep-genome
```

**Expected duration:** 10-20 minutes

---

## 4. Qdrant Recovery from S3 Snapshots

### 4.1 Full Qdrant Recovery

**When:** Qdrant persistent volume loss, data corruption

```bash
# Step 1: List available backups in S3
aws s3 ls s3://dgr-backups/qdrant-snapshots/ --recursive | sort | tail -20

# Step 2: Find latest manifest
LATEST=$(aws s3 ls s3://dgr-backups/qdrant-snapshots/ | sort | tail -1 | awk '{print $NF}')
aws s3 cp "s3://dgr-backups/qdrant-snapshots/${LATEST}manifest.json" /tmp/manifest.json
cat /tmp/manifest.json | python3 -m json.tool

# Step 3: Scale down Qdrant StatefulSet (if still running)
kubectl scale statefulset qdrant -n deep-genome --replicas=0

# Step 4: Provision new PVC (if the old one is corrupted)
kubectl delete pvc qdrant-storage-qdrant-0 -n deep-genome  # Only if corrupted
kubectl scale statefulset qdrant -n deep-genome --replicas=1
kubectl wait --for=condition=ready pod/qdrant-0 -n deep-genome --timeout=300s

# Step 5: Restore each collection from S3 snapshots
QDRANT_POD="qdrant-0"
QDRANT_URL="http://localhost:6333"

# Port-forward to Qdrant
kubectl port-forward -n deep-genome pod/${QDRANT_POD} 6333:6333 &
PF_PID=$!
sleep 3

# For each collection in the manifest:
for COLLECTION in $(cat /tmp/manifest.json | python3 -c "
import json, sys
data = json.load(sys.stdin)
for c in data['collections']:
    print(c['name'])
"); do
    echo "Restoring collection: ${COLLECTION}"

    # Download snapshot from S3
    S3_KEY=$(cat /tmp/manifest.json | python3 -c "
import json, sys
data = json.load(sys.stdin)
for c in data['collections']:
    if c['name'] == '${COLLECTION}':
        print(c['s3_key'])
        break
")
    aws s3 cp "s3://dgr-backups/${S3_KEY}" "/tmp/${COLLECTION}.snapshot"

    # Upload snapshot to Qdrant
    curl -X POST "${QDRANT_URL}/collections/${COLLECTION}/snapshots/upload?priority=snapshot" \
        -H "Content-Type: application/octet-stream" \
        --data-binary "@/tmp/${COLLECTION}.snapshot"

    # Verify collection
    curl -s "${QDRANT_URL}/collections/${COLLECTION}" | python3 -m json.tool

    rm -f "/tmp/${COLLECTION}.snapshot"
    echo "  ${COLLECTION} restored."
done

# Clean up port-forward
kill $PF_PID

# Step 6: Verify all collections
kubectl exec -n deep-genome pod/qdrant-0 -- curl -s http://localhost:6333/collections | python3 -m json.tool
```

**Expected duration:** 15-60 minutes (depending on data volume)

### 4.2 Single Collection Recovery

```bash
# Same as above but for a single collection:
COLLECTION="protein_embeddings"
SNAPSHOT_KEY="qdrant-snapshots/20260317T020000Z/protein_embeddings/snapshot_name.snapshot"

kubectl port-forward -n deep-genome pod/qdrant-0 6333:6333 &
sleep 3

aws s3 cp "s3://dgr-backups/${SNAPSHOT_KEY}" "/tmp/${COLLECTION}.snapshot"

# Delete corrupted collection first
curl -X DELETE "http://localhost:6333/collections/${COLLECTION}"

# Restore
curl -X POST "http://localhost:6333/collections/${COLLECTION}/snapshots/upload?priority=snapshot" \
    -H "Content-Type: application/octet-stream" \
    --data-binary "@/tmp/${COLLECTION}.snapshot"

# Verify
curl -s "http://localhost:6333/collections/${COLLECTION}" | python3 -m json.tool
```

---

## 5. Elasticsearch Recovery

### 5.1 Restore from S3 Snapshot Repository

**When:** Index corruption, accidental deletion

```bash
# Step 1: Verify snapshot repository is registered
curl -s "http://elasticsearch:9200/_snapshot/dgr-s3-snapshots" | python3 -m json.tool

# If not registered:
curl -X PUT "http://elasticsearch:9200/_snapshot/dgr-s3-snapshots" \
    -H "Content-Type: application/json" \
    -d '{
      "type": "s3",
      "settings": {
        "bucket": "dgr-backups",
        "region": "us-east-1",
        "base_path": "elasticsearch-snapshots",
        "compress": true,
        "server_side_encryption": true
      }
    }'

# Step 2: List available snapshots
curl -s "http://elasticsearch:9200/_snapshot/dgr-s3-snapshots/_all" | \
    python3 -c "
import json, sys
data = json.load(sys.stdin)
for s in sorted(data['snapshots'], key=lambda x: x.get('end_time_in_millis', 0)):
    print(f\"{s['snapshot']}  state={s['state']}  indices={len(s['indices'])}  end={s.get('end_time', 'N/A')}\")
"

# Step 3: Close indices that need restoration (if they exist with conflicting data)
curl -X POST "http://elasticsearch:9200/sequences,pathways,literature/_close?ignore_unavailable=true"

# Step 4: Restore from latest snapshot
SNAPSHOT_NAME="snapshot-20260317-030000"
curl -X POST "http://elasticsearch:9200/_snapshot/dgr-s3-snapshots/${SNAPSHOT_NAME}/_restore" \
    -H "Content-Type: application/json" \
    -d '{
      "indices": "*,-.*",
      "ignore_unavailable": true,
      "include_global_state": false,
      "index_settings": {
        "index.number_of_replicas": 1
      }
    }'

# Step 5: Monitor restore progress
watch -n 5 'curl -s "http://elasticsearch:9200/_cat/recovery?active_only=true&v&h=index,shard,type,stage,files_percent,bytes_percent,translog_ops_recovered"'

# Step 6: Verify restored indices
curl -s "http://elasticsearch:9200/_cat/indices?v&h=index,health,docs.count,store.size" | sort
```

### 5.2 Full Cluster Rebuild

**When:** Complete Elasticsearch data loss

```bash
# Step 1: Scale down Elasticsearch StatefulSet
kubectl scale statefulset elasticsearch -n deep-genome --replicas=0

# Step 2: Delete corrupted PVCs
kubectl delete pvc -n deep-genome -l app=elasticsearch

# Step 3: Scale back up
kubectl scale statefulset elasticsearch -n deep-genome --replicas=3
kubectl wait --for=condition=ready pod/elasticsearch-0 -n deep-genome --timeout=600s

# Step 4: Register snapshot repository and restore (as in 5.1)

# Step 5: Re-run index initialization for any indices not in snapshot
python -m scripts.init_elasticsearch
```

**Expected duration:** 20-60 minutes

---

## 6. S3 Cross-Region Failover

**When:** Primary region S3 outage (extremely rare)

```bash
# Step 1: Verify cross-region replication status
aws s3api get-bucket-replication --bucket dgr-production-data \
    --query 'ReplicationConfiguration.Rules[*].{Status:Status,Destination:Destination.Bucket}'

# Step 2: Update application configs to use secondary region bucket
kubectl set env deployment --all -n deep-genome \
  MINIO_ENDPOINT="dgr-production-data-replica.s3.us-west-2.amazonaws.com" \
  AWS_REGION="us-west-2"

# Step 3: If using S3 access points, update to secondary region access point
# Step 4: Verify access to replicated data
aws s3 ls s3://dgr-production-data-replica/ --region us-west-2 | head -20
```

---

## 7. DNS Failover via Route53

**When:** Regional outage requiring full traffic redirect

```bash
# Step 1: Check current health check status
aws route53 get-health-check-status --health-check-id HC_PRIMARY_ID
aws route53 get-health-check-status --health-check-id HC_SECONDARY_ID

# Step 2: Route53 failover records should auto-switch if health checks are configured
# To force manual failover:
aws route53 change-resource-record-sets \
    --hosted-zone-id Z_HOSTED_ZONE_ID \
    --change-batch '{
      "Changes": [
        {
          "Action": "UPSERT",
          "ResourceRecordSet": {
            "Name": "api.deepgenome.ai",
            "Type": "A",
            "AliasTarget": {
              "HostedZoneId": "Z_ALB_HOSTED_ZONE",
              "DNSName": "dgr-secondary-alb-xxxx.us-west-2.elb.amazonaws.com",
              "EvaluateTargetHealth": true
            },
            "SetIdentifier": "primary",
            "Failover": "PRIMARY"
          }
        }
      ]
    }'

# Step 3: Verify DNS resolution
dig api.deepgenome.ai +short
dig app.deepgenome.ai +short

# Step 4: Verify end-to-end connectivity
curl -sf https://api.deepgenome.ai/health | python3 -m json.tool
```

---

## 8. Full Stack Recovery Procedure

**When:** Complete region failure requiring full DR activation

### Phase 1: Triage (0-15 minutes)

1. Declare incident in `#incident-response`
2. Identify scope: which components are affected?
3. Assign roles: Incident Commander, Communications Lead, Technical Leads
4. Update status page: "Investigating"

### Phase 2: Database Recovery (15-60 minutes)

1. **PostgreSQL:** Promote Aurora secondary (Section 2.2) or restore from snapshot (Section 2.3)
2. **Redis:** Create cluster from snapshot in secondary region (Section 3.2)
3. Verify database connectivity from secondary region

### Phase 3: Storage Recovery (30-60 minutes)

1. **S3:** Switch to cross-region replica (Section 6)
2. **Qdrant:** Deploy in secondary region, restore from S3 snapshots (Section 4.1)
3. **Elasticsearch:** Deploy in secondary region, restore from S3 snapshots (Section 5.2)

### Phase 4: Application Recovery (60-120 minutes)

1. Deploy Kubernetes workloads to secondary EKS cluster:
   ```bash
   kubectl config use-context dgr-secondary-cluster
   argocd app sync --force deep-genome-production
   ```
2. Update all service environment variables to point to recovered databases
3. Roll out all deployments:
   ```bash
   kubectl rollout restart deployment -n deep-genome
   kubectl rollout status deployment -n deep-genome --timeout=300s
   ```

### Phase 5: Traffic Switchover (120-180 minutes)

1. Update Route53 to point to secondary region (Section 7)
2. Verify health checks are passing
3. Monitor error rates and latency in Grafana

### Phase 6: Validation (180-240 minutes)

1. Run post-recovery checklist (Section 9)
2. Update status page: "Resolved"
3. Notify customers of recovery

---

## 9. Post-Recovery Validation Checklist

Run after any recovery operation:

- [ ] **API Health:** `curl https://api.deepgenome.ai/health` returns 200
- [ ] **Auth Service:** Login and token generation work
- [ ] **Database Connectivity:** All services can reach PostgreSQL
- [ ] **Redis Connectivity:** Session store and cache operational
- [ ] **Qdrant Connectivity:** Vector search returns results
- [ ] **Elasticsearch:** Text search returns results
- [ ] **S3/MinIO:** File uploads and downloads work
- [ ] **Agent Orchestrator:** Can start and complete a research workflow
- [ ] **MCP Servers:** Tool calls succeed (BLAST, UniProt lookup, etc.)
- [ ] **Monitoring:** Prometheus scraping all targets, Grafana dashboards loading
- [ ] **Tracing:** Jaeger receiving spans
- [ ] **Backup Jobs:** CronJobs scheduled and not in failure state
- [ ] **SSL Certificates:** All endpoints serving valid certificates
- [ ] **Data Integrity:** Run `make backup-verify` — all checks pass
- [ ] **Multi-tenancy:** Tenant isolation verified (`make verify-isolation`)

### Automated Validation

```bash
# Run automated backup verification
make backup-verify

# Run tenant isolation check
make verify-isolation

# Smoke test core endpoints
ENDPOINTS=(
    "https://api.deepgenome.ai/health"
    "https://api.deepgenome.ai/api/v1/auth/status"
    "https://api.deepgenome.ai/api/v1/sequences/health"
    "https://api.deepgenome.ai/api/v1/structures/health"
)
for ep in "${ENDPOINTS[@]}"; do
    STATUS=$(curl -sf -o /dev/null -w "%{http_code}" "$ep")
    echo "$ep -> $STATUS"
done
```

---

## 10. RTO/RPO Measurement Procedure

### Measuring RPO

1. Check the timestamp of the latest backup for each component:
   ```bash
   python scripts/backup_verify.py --format summary
   ```
2. The `last_backup_age_hours` field for each component indicates current RPO gap
3. RPO is met if all components show age < 1 hour (for Redis/PostgreSQL WAL) or < 24 hours (for nightly snapshot systems with WAL coverage)

### Measuring RTO

1. Run the restore test in staging:
   ```bash
   python scripts/backup_restore_test.py --output /tmp/rto-report.json
   ```
2. The `total_restore_time_seconds` field shows cumulative restore time
3. Individual component times are in each test result's `restore_time_seconds`
4. RTO target: total recovery < 4 hours including coordination overhead

### Key Metrics to Track

| Component | Backup Frequency | Max Age (RPO) | Restore Time (contributes to RTO) |
|-----------|-----------------|---------------|-----------------------------------|
| PostgreSQL (RDS snapshots) | Daily + continuous WAL | 5 minutes (WAL) | 20-45 min |
| PostgreSQL (Aurora Global) | Continuous replication | ~1 second | 5-15 min |
| Redis (AOF + snapshots) | Continuous AOF, daily snapshot | ~1 second (AOF) | 10-20 min |
| Qdrant (S3 snapshots) | Nightly | 24 hours | 15-60 min |
| Elasticsearch (S3 snapshots) | Nightly | 24 hours | 20-60 min |
| S3 (cross-region replication) | Near-real-time | ~15 minutes | < 5 min (DNS switch) |

---

## 11. Monthly DR Drill Checklist

Perform on the **first Monday of each month** in the staging environment.

### Pre-Drill

- [ ] Notify team via `#incident-response` that a DR drill is starting
- [ ] Ensure staging environment mirrors production topology
- [ ] Verify all backup CronJobs have run successfully in the last 24 hours
- [ ] Record current state: table counts, collection counts, index doc counts

### Drill Execution

- [ ] **PostgreSQL:** Restore latest snapshot to test database, verify row counts
  ```bash
  python scripts/backup_restore_test.py --components postgres
  ```
- [ ] **Qdrant:** Restore snapshot to test collection, verify vector counts
  ```bash
  python scripts/backup_restore_test.py --components qdrant
  ```
- [ ] **Elasticsearch:** Restore snapshot to test index, verify doc counts
  ```bash
  python scripts/backup_restore_test.py --components elasticsearch
  ```
- [ ] **Redis:** Verify BGSAVE and AOF persistence
  ```bash
  python scripts/backup_restore_test.py --components redis
  ```
- [ ] **S3:** Verify cross-region replication lag
- [ ] **DNS:** Verify Route53 health checks and failover configuration
- [ ] **Full backup verification:**
  ```bash
  make backup-verify
  ```

### Post-Drill

- [ ] Record total restore time for each component
- [ ] Compare against RTO target (4 hours)
- [ ] Document any issues or improvements needed
- [ ] Update this runbook if procedures have changed
- [ ] File drill report in `#dr-drills` channel
- [ ] Schedule follow-up for any remediation items

### Drill Report Template

```
## DR Drill Report — YYYY-MM-DD

**Participants:** [names]
**Duration:** [total time]

### Results
| Component | Restore Time | Data Verified | Status |
|-----------|-------------|---------------|--------|
| PostgreSQL | X min | Yes/No | Pass/Fail |
| Qdrant | X min | Yes/No | Pass/Fail |
| Elasticsearch | X min | Yes/No | Pass/Fail |
| Redis | X min | Yes/No | Pass/Fail |

### Total RTO: X hours Y minutes (target: 4 hours)

### Issues Found
- [issue 1]
- [issue 2]

### Action Items
- [ ] [action 1] — owner: [name] — due: [date]
```
