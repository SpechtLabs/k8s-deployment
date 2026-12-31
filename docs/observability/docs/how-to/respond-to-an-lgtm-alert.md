# Respond to an LGTM alert

Use this when Grafana notifies about Mimir, Loki, Tempo, Pyroscope or Redpanda (Tempo's Kafka) on specht-labs. Each rule's `runbook_url` points at its section: the anchor is the rule's uid (`#lgtm-mimir-tenant-series-limit`), and for an SLO's burn-rate alerts it's `#slo-<SLO name>` (`#slo-mimirquerylatency`). The rules are in group `specht-labs-lgtm` (folder *Infrastructure › Observability*), the two ingest rules in `specht-labs-platform`, the SLO alerts in *Grafana SLO*. The full list with thresholds: [Alerts and SLOs](../reference/alerts-and-slos.md).

**Before you start:** kubectl access to specht-labs (`KUBECONFIG=~/.kube/configs/specht-labs`, which the k8s-deployment `mise.toml` sets) and Grafana at <https://spechtlabs.grafana.net>. To ask a system directly, port-forward it as in [Query a tenant from your machine](query-a-tenant.md).

Three things hold for every section below:

- Every pod in `lgtm` has a hard memory limit and no CPU limit. An OOM kill of one pod is the design working, not a node problem.
- The zone-aware StatefulSets (Mimir's, Loki's and Tempo's ingesters, Mimir's store-gateways) use `updateStrategy: OnDelete`, and the rollout-operator (`deploy/mimir-rollout-operator`) rolls them one zone at a time after a change. A zone that won't get ready stops every later zone, of all three systems: see [Roll out a change to a stateful component](roll-out-a-stateful-change.md).
- `kubectl -n lgtm logs <pod> --since=30m | grep -E 'level=(error|warn)'` is the first look for any of them.

## The whole stack

### LGTM — workload missing replicas {#lgtm-workload-degraded}

A Deployment or StatefulSet in `lgtm` has had fewer ready replicas than it wants for 15m. The alert names it (`mimir-ingester-zone-b`, `loki-querier`, ...).

```sh
kubectl -n lgtm get pods -l app.kubernetes.io/component=<component> -o wide
kubectl -n lgtm describe pod <pod>     # Events: scheduling, probes, OOMKilled
```

- **Pending:** the volume's node is gone or full (zone StatefulSets have PVCs bound to a region), or requests don't fit. `kubectl describe` says which.
- **CrashLoopBackOff:** the logs of the previous container (`--previous`) say why. A querier or query-frontend that can't resolve a cache (`no memcached server addresses were resolved`) recovers on its own once the cache pod is up.
- **Running but not ready:** ingesters replay their WAL before they're ready; Tempo's compactor waits for its ring. Both take minutes after a restart.

Zone-aware ingesters write with a quorum of two out of three, so one zone down doesn't lose writes; two zones down do. A `*-cache` pod down only slows queries.

### LGTM — pod near its memory limit {#lgtm-memory-near-limit}

A container's working set has been above 90% of its limit for 15m. Next comes an OOM kill of that pod.

Look at the pod on the system's resources dashboard (Mimir / Writes resources, Loki / Writes resources, Tempo / Resources). What grows depends on the component: Mimir ingesters with in-memory series ([lgtm-mimir-tenant-series-limit](#lgtm-mimir-tenant-series-limit) usually fires too), Loki ingesters with streams, Tempo ingesters with live traces, queriers with one big query. If the growth is real and lasting, raise the limit in the system's `helm-values.yaml` with a comment saying what it peaked at, as the existing comments do, then roll it out.

### LGTM — object storage errors {#lgtm-object-storage-errors}

More than 5% of one component's calls of one kind to Hetzner Object Storage failed over 10m, for 15m.

```sh
kubectl -n lgtm logs <pod from the alert's job> --since=30m | grep -iE 's3|bucket|objstore' | tail
```

A wave of 5xx or timeouts across all four systems at once is Hetzner (check <https://status.hetzner.com>); there's nothing to fix here, and the ingesters keep data in their WALs and retry. Errors in one system only, or `403`/`AccessDenied`, point at its credentials: the `*-objstore` secret in `apps/<system>/cluster/specht-labs/` (SOPS). A `404` storm on reads usually means a compactor deleted blocks that a store-gateway or querier still lists ([lgtm-mimir-store-gateway-stale](#lgtm-mimir-store-gateway-stale)).

## Mimir

### Mimir — tenant near its series limit {#lgtm-mimir-tenant-series-limit}

A tenant holds more than 80% of `max_global_series_per_user` in memory. At 100% Mimir rejects every new series for that tenant (`err-mimir-max-series-per-user`), SLO recordings and span metrics included.

The number counts series in the ingesters' heads, and a head keeps stale series until the next compaction (every 2h). A day of rollouts or relabeling therefore raises it without more active series: on 2026-11-29 spechtlabs had 238k active series and 359k in memory. Compare the two:

```promql
max by (user) (cortex_ingester_active_series{job="lgtm/ingester"})
max by (user) (cortex_ingester_memory_series_created_total{job="lgtm/ingester"} - cortex_ingester_memory_series_removed_total{job="lgtm/ingester"})
```

If active series grew, find out where on [Mimir / Tenants](https://spechtlabs.grafana.net/d/35fa247ce651ba189debf33d7ae41611) or with `topk(20, count by (__name__) ({__name__=~".+"}))` against the tenant. If the growth is wanted, [raise the limit](change-a-limit.md). If memory series are far above active ones, it's churn and it passes with the next head compaction; raise the limit anyway if that leaves little room, since the next rollout day does it again.

### Mimir — rejecting samples {#lgtm-mimir-rejecting-samples}

Mimir has discarded samples for 15m for a reason that loses data. The `reason` label says which limit:

- `per_user_series_limit`: see [the series limit](#lgtm-mimir-tenant-series-limit).
- `rate_limited`, `ingestion_rate_limited`: a sender pushes more samples per second than the tenant's ingestion rate allows. Usually a replay after a collector was down; it passes. If it doesn't, raise `ingestion_rate` for the tenant.
- `label_value_too_long`, `max_label_names_per_series`, `invalid_label`: one exporter emits something odd. `kubectl -n lgtm logs deploy/mimir-distributor | grep <reason>` shows the series.

Duplicates and out-of-order samples from collector retries don't count here.

### Mimir — unhealthy ring member {#lgtm-mimir-ring-unhealthy}

A ring has a member that stopped heartbeating but never left, usually a pod whose node died or that someone force-deleted. A stale ingester still counts: writes need two of the remaining healthy replicas, and the series limit is divided among more ingesters than really exist.

```sh
kubectl -n lgtm port-forward svc/mimir-distributor 8080
# open http://localhost:8080/ingester/ring (or /store-gateway/ring, /compactor/ring)
```

If the unhealthy member's pod still exists and is starting, wait. If it's gone for good, press **Forget** on its row.

### Mimir — queries waiting in the queue {#lgtm-mimir-query-queueing}

p99 queue time in the query-scheduler is above 5s: all querier workers are busy. At 30s the query-frontend cancels the query and Grafana's rule evaluations and SLO recordings fail with it. That happened on 2026-11-29 at 03:00, when the SLO plugin's 28-day queries arrived at the top of the hour and waited on object storage.

Check [Mimir / Reads](https://spechtlabs.grafana.net/d/e327503188913dc38ad571c647eef643) (querier and scheduler rows) and [Mimir / Queries](https://spechtlabs.grafana.net/d/b3abe8d5c040395cc36615cb4334c92d). Busy workers with low querier CPU mean they wait on the store-gateways or object storage: check the cache hit rates on [Caches](../reference/caches.md) and that the cache pods run. Busy workers with high CPU mean expensive queries: [Mimir / Slow queries](https://spechtlabs.grafana.net/d/6089e1ce1e678788f46312a0a1e647e6) names them. The lever is `querier.replicas` and `mimir.structuredConfig.querier.max_concurrent` in `apps/mimir/base/helm-values.yaml`; both roll out without touching the ingesters.

### Mimir — compactor not completing {#lgtm-mimir-compactor-stalled}

No successful compaction for 6h. Blocks pile up in the bucket: queries over older data read more of them, and nothing gets deleted.

```sh
kubectl -n lgtm logs mimir-compactor-0 --since=2h | grep -E 'level=(error|warn)' | tail -20
```

Out of disk on its volume (`storage-mimir-compactor-0`) or out of memory are the usual causes; both show in the logs and on [Mimir / Compactor resources](https://spechtlabs.grafana.net/d/09a5c49e9cdb2f2b24c6d184574a07fd). A block it can't read is logged with its ULID.

### Mimir — ingester not shipping blocks {#lgtm-mimir-blocks-not-shipped}

An ingester hasn't uploaded a block for 4h; it should every 2h. Until it does, that data exists only on the ingesters' volumes. Look in that ingester's logs for `upload` errors; if they're object storage errors, see [object storage errors](#lgtm-object-storage-errors). Don't delete the ingester's PVC: the unshipped blocks are on it.

### Mimir — store-gateway not syncing {#lgtm-mimir-store-gateway-stale}

A store-gateway last listed the bucket more than an hour ago (it does every 15m). It answers queries from an old block list. Its logs show why the sync fails; a restart (`kubectl -n lgtm delete pod <pod>`, one zone at a time) makes it sync at startup.

### Mimir — ingestion availability (SLO) {#slo-mimiringestavail}

*Mimir — Ingestion availability* burns when pushes through the gateway fail. Check [Mimir / Writes](https://spechtlabs.grafana.net/d/8280707b8f16e7b87b840fc1cc92d4c5): 5xx from the distributors mean the ingesters can't take writes (two zones down, out of memory), 4xx `429` mean a tenant hit a limit ([lgtm-mimir-rejecting-samples](#lgtm-mimir-rejecting-samples)).

### Mimir — query availability (SLO) {#slo-mimirqueryavail}

Queries through the gateway fail. Usually [queries waiting in the queue](#lgtm-mimir-query-queueing) past 30s (499s) or store-gateways that can't read the bucket.

### Mimir — query latency (SLO) {#slo-mimirquerylatency}

Too many queries take longer than 2.5s. Same path as [queueing](#lgtm-mimir-query-queueing): check the queue first, then cache hit rates, then slow queries.

## Loki

### Loki — no logs accepted {#pf-loki-ingest-stalled}

The Loki gateway hasn't answered a push with 2xx for 15m. Either nothing arrives (the collectors or the tailnet gateway) or Loki refuses everything. `kubectl -n lgtm get pods -l app.kubernetes.io/instance=loki` first; three ingesters not ready means no writes, since the quorum is two. Then the distributors' logs.

### Loki — ingestion availability (SLO) {#slo-lokiingestavail}

*Loki — Ingestion availability* burns when pushes fail. Same checks as [no logs accepted](#pf-loki-ingest-stalled), plus 429s from [discarded logs](#lgtm-loki-discarding-logs).

### Loki — discarding logs {#lgtm-loki-discarding-logs}

Loki has refused lines for 15m; they're lost. The `reason` label says why:

- `rate_limited`, `per_stream_rate_limit`, `stream_limit`: a tenant or one stream sends more than its limits allow. Raise them under `loki.limits_config` in `apps/loki/base/helm-values.yaml` if the volume is legitimate; find the stream first ([Loki / Operational](https://spechtlabs.grafana.net/d/loki-operational)).
- `greater_than_max_sample_age`, `too_far_behind`: a collector replays old lines, typically after it was down. It stops when the replay is done.

### Loki — ingesters failing to flush {#lgtm-loki-flush-failing}

An ingester can't write chunks to object storage. They stay in memory and in its WAL meanwhile. Its logs show the error; object storage errors are [this one](#lgtm-object-storage-errors). Don't restart all three ingesters at once while flushes fail: that's what Loki's RollingUpdate zones do on any config change.

### Loki — queries failing {#lgtm-loki-query-errors}

More than 10% of queries through the query-frontend answered 5xx over 30m. Grafana's log-based alert rules run through here. The query-frontend and querier logs name the failing query; out-of-memory queriers (`loki-querier`, 512Mi) are the common cause for wide queries.

### Loki — compactor not completing {#lgtm-loki-compactor-stalled}

No successful index compaction for 3h. Queries get slower as small index files pile up. `kubectl -n lgtm logs loki-compactor-0 --since=3h | grep -E 'level=(error|warn)'`. Loki has no retention configured, so the compactor deletes nothing.

## Tempo

Tempo 3 has no ingesters. Distributors write every push to the Kafka topic `tempo-traces` on Redpanda (three partitions, three replicas); per partition one block-builder turns it into blocks in the bucket, one live-store keeps the last minutes queryable, and the metrics-generator reads it for span metrics. The backend-scheduler and -worker compact. A consumer that stops loses nothing as long as it catches up within Redpanda's retention (4h): the topic is the write-ahead log.

```sh
kubectl -n redpanda exec redpanda-0 -c redpanda -- rpk topic describe tempo-traces -p   # offsets per partition
kubectl -n lgtm get pods -l app.kubernetes.io/instance=tempo
```

### Tempo — no traces accepted {#pf-tempo-ingest-stalled}

tempo-distributor hasn't answered an OTLP/HTTP push with 2xx for 15m. Check the tempo-distributor pods and logs (`failed to write to kafka` points at [Redpanda](#lgtm-tempo-kafka-produce-failing)), then whether the collectors send at all (alloy-receiver in `monitoring`).

### Tempo — ingestion availability (SLO) {#slo-tempoingestavail}

*Tempo — Ingestion availability* burns when pushes fail: the same checks as [no traces accepted](#pf-tempo-ingest-stalled), and [discarded spans](#lgtm-tempo-discarding-spans) for refusals.

### Tempo — spans not written to Kafka {#lgtm-tempo-kafka-produce-failing}

More than 5% of the distributors' writes to `tempo-traces` fail, so their pushes fail. `kubectl -n lgtm logs deploy/tempo-distributor --since=10m | grep 'failed to write to kafka'` gives the error:

- Connection errors or `NOT_LEADER`: Redpanda is down or a partition has no leader ([partitions without a leader](#lgtm-redpanda-unavailable-partitions)).
- `invalid record partitioning choice of N from M available`: the topic has fewer partitions than Tempo expects (3). On 2026-11-29 the broker created it with one; `rpk topic add-partitions tempo-traces --num <missing>` fixes it, and Redpanda's `default_topic_partitions` is 3 since.
- `UNKNOWN_TOPIC_OR_PARTITION`: the topic is gone. The distributors create it again (`auto_create_topic_enabled`).

### Tempo — discarding spans {#lgtm-tempo-discarding-spans}

Tempo has refused spans for 15m; they're lost. By `reason`:

- `trace_too_large`: a trace past 5MB. Almost always one trace that never ends: a long-running loop whose spans all share one context. The distributor and live-store logs name it (`msg=TRACE_TOO_LARGE ... trace=<id>`); search it in Grafana (`{ trace:id = "<id>" }` over the last 7 days) to see its root service. On 2026-11-29 it was Pyroscope's metastore raft loop, traced by Beyla, at 62MB; Beyla now skips Pyroscope (`autoInstrumentation.beyla.config.data.discovery.exclude_instrument` in `apps/grafana-k8s-monitoring/base/helm-values.yaml`). Exclude the offender there rather than raising `max_bytes_per_trace`.
- `live_traces_exceeded`: more live traces per live-store than `max_traces_per_user` (50000, `overrides.defaults.ingestion` in `apps/tempo/base/helm-values.yaml`). A span surge; raise it if it lasts.
- `rate_limited`: the tenant's ingestion rate limit.

### Tempo — block-builders falling behind {#lgtm-tempo-block-builder-lag}

A block-builder is more than 5 minutes behind its partition (averaged over 6m). Some lag is normal: it consumes in cycles and writes a block per cycle. Lasting lag means traces reach the bucket late, and past Redpanda's 4h retention they're gone. Check the pod (`kubectl -n lgtm logs tempo-block-builder-<partition>`): out of memory on a big cycle shows as restarts, object storage errors as failed flushes ([object storage errors](#lgtm-object-storage-errors)).

### Tempo — live-stores falling behind {#lgtm-tempo-live-store-lag}

A live-store is more than 5 minutes behind its partition. Recent traces don't show up in searches yet; nothing is lost. After a restart it replays from its last committed offset, which shows as lag for a few minutes. Lasting lag: its logs and memory ([pod near its memory limit](#lgtm-memory-near-limit)).

### Tempo — metrics-generator falling behind {#lgtm-tempo-generator-lag}

The metrics-generator is more than 15 minutes behind. Span metrics and service graphs arrive late, and Mimir may reject samples that old. One replica reads all three partitions; if it stays behind, give it more memory or a second replica.

### Tempo — Kafka partitions without a consumer {#lgtm-tempo-partitions-unowned}

A partition in the live-store partition ring has no live-store or no block-builder. Each partition N belongs to `tempo-live-store-N` and `tempo-block-builder-N`, so this is almost always one of those pods down or pending ([workload missing replicas](#lgtm-workload-degraded)). If the topic gained partitions, both StatefulSets need as many replicas (`blockBuilder.replicas`, `liveStore.replicas`).

### Tempo — compaction jobs failing {#lgtm-tempo-backend-jobs-failing}

More than 20% of the backend-scheduler's jobs (compaction, retention) failed over 2h, for 30m. A few failures a night are Hetzner Object Storage timeouts; they're retried and don't fire this. `kubectl -n lgtm logs tempo-backend-worker-0 --since=1h | grep -E 'level=(error|warn)'`. Out of memory on a big block shows as a restart instead ([pod near its memory limit](#lgtm-memory-near-limit)).

### Tempo — blocklist polls failing {#lgtm-tempo-polls-failing}

Queriers or the backend-scheduler failed to list the bucket more than twice in an hour, so they work from a stale block list. Nearly always [object storage](#lgtm-object-storage-errors).

### Tempo — span metrics not written {#lgtm-tempo-generator-write-failing}

The metrics-generator can't remote-write service graphs and span metrics to Mimir (`mimir-gateway`, tenant spechtlabs). Check its logs for the HTTP status: 429 or `err-mimir-max-series-per-user` is [the series limit](#lgtm-mimir-tenant-series-limit), 5xx is Mimir's write path ([slo-mimiringestavail](#slo-mimiringestavail)).

## Redpanda

Tempo's Kafka, in namespace `redpanda` (`apps/redpanda`): three brokers, one per region, every partition on all three. `rpk` inside any broker answers for the cluster:

```sh
kubectl -n redpanda exec redpanda-0 -c redpanda -- rpk cluster health
kubectl -n redpanda exec redpanda-0 -c redpanda -- rpk cluster partitions list --all
```

### Redpanda — partitions without a leader {#lgtm-redpanda-unavailable-partitions}

Partitions have no leader and take no writes; Tempo's pushes for them fail. A partition needs two of its three replicas, so two brokers are down or can't reach each other. `kubectl -n redpanda get pods -o wide`, then the brokers' logs. Pending brokers usually wait for their volume's region (`topologySpreadConstraints` keeps one per region, and a PVC can't move regions).

### Redpanda — partitions under-replicated {#lgtm-redpanda-under-replicated}

Some partition has fewer than three replicas in sync for 15m: one broker is down or still catching up after a restart. Writes continue; one more broker lost and they stop. `rpk cluster health` names the nodes down.

### Redpanda — disk space low {#lgtm-redpanda-disk-low}

Redpanda's own alert on a broker's data volume: 1 is low, 2 is degraded, where it stops accepting writes. Retention is 4h and 6Gi per partition (`config.cluster` in `apps/redpanda/base/helm-values.yaml`), well under the 20Gi volumes; if they fill, check `rpk cluster config get log_retention_ms` and whether a topic other than `tempo-traces` appeared (`rpk topic list`). The volumes can grow in place (`storage.persistentVolume.size`, hcloud-volumes allows expansion).

## Pyroscope

### Pyroscope — metastore without a leader {#lgtm-pyroscope-no-leader}

Pyroscope runs as one pod whose metastore is a one-node raft group; that node has to lead, or no block metadata gets written and new profiles can't be queried. Right after a restart it takes a few seconds. If it lasts:

```sh
kubectl -n lgtm logs pyroscope-0 --since=30m | grep -iE 'raft|metastore' | tail -20
```

Restart the pod once (`kubectl -n lgtm delete pod pyroscope-0`). If it still doesn't lead, the log says why. Leave the volume `data-pyroscope-0` alone: it holds the raft state under `data-metastore/` and the profiles not yet uploaded.
