#!/usr/bin/env python3
"""Generate the LGTM stack's alert rules (Mimir, Loki, Tempo, Pyroscope on specht-labs).

Run: python3 hack/gen-lgtm-alert-rules.py [out-file]
  out-file defaults to apps/grafana-operator/cluster/specht-labs/grafanaalertrules-lgtm.yaml
Edit this, not the YAML. Runbook: docs/observability, how-to/respond-to-an-lgtm-alert.md,
one section per uid (the anchor).

What the SLOs (slos/{mimir,loki,tempo}-*.yaml) and the platform rules
(pf-loki-ingest-stalled, pf-tempo-ingest-stalled, pf-pod-restarting,
pf-pvc-filling) already cover isn't repeated: these rules look for what breaks
before an SLO burns, or where no SLO looks: limits, the long-term storage path,
compaction, discarded data.

The metrics come from the stack's own ServiceMonitors (jobs lgtm/<component>
for Mimir, lgtm/loki-*, lgtm/tempo-*, lgtm/pyroscope) and kube-state-metrics /
cAdvisor, all in the spechtlabs tenant.
"""
import sys
import textwrap

RUNBOOK = "https://backstage.k8s.specht-labs.de/docs/default/system/observability/how-to/respond-to-an-lgtm-alert/#"
DS = "mimir-spechtlabs"
C = 'cluster="specht-labs", namespace="lgtm"'
# The stack plus Redpanda, Tempo's Kafka (own namespace), for the rules on
# workloads and memory.
CW = 'cluster="specht-labs", namespace=~"lgtm|redpanda"'
RP = 'cluster="specht-labs", namespace="redpanda", job="redpanda"'
OUT = sys.argv[1] if len(sys.argv) > 1 else "apps/grafana-operator/cluster/specht-labs/grafanaalertrules-lgtm.yaml"
DOC = "docs/observability/docs/reference/alerts-and-slos.md"
TABLE = []  # (uid, title, severity, for, condition)
OPS = {"gt": ">", "lt": "<"}


def q(s):
    """Single-quoted YAML scalar."""
    return "'" + s.replace("'", "''") + "'"


def rule(uid, title, sev, service, for_, expr, op, thr, summary, desc, rng=900,
         nodata="OK", execerr="KeepLast", category="health"):
    assert len(uid) <= 40, uid
    TABLE.append((uid, title, sev, for_, f"{OPS[op]} {thr}"))
    out = [
        f"  - uid: {uid}",
        f"    title: {title}",
        "    condition: B",
        f"    for: {for_}",
        f"    noDataState: {nodata}",
        f"    execErrState: {execerr}",
        "    labels:",
        f"      severity: {sev}",
        f"      service: {service}",
        f"      category: {category}",
        "      cluster: specht-labs",
        "    annotations:",
        f"      runbook_url: {RUNBOOK}{uid}",
        f"      summary: {q(summary)}",
        f"      description: {q(' '.join(desc.split()))}",
        "    data:",
        "    - refId: A",
        "      relativeTimeRange:",
        f"        from: {rng}",
        "        to: 0",
        f"      datasourceUid: {DS}",
        "      model:",
        "        datasource:",
        "          type: prometheus",
        f"          uid: {DS}",
        "        editorMode: code",
        "        expr: |-",
    ]
    for line in textwrap.dedent(expr).strip("\n").splitlines():
        out.append(("          " + line).rstrip())
    out += [
        "        instant: true",
        "        intervalMs: 1000",
        "        maxDataPoints: 43200",
        "        range: false",
        "        refId: A",
        "    - refId: B",
        "      relativeTimeRange:",
        f"        from: {rng}",
        "        to: 0",
        "      datasourceUid: __expr__",
        "      model:",
        "        type: threshold",
        "        datasource:",
        "          type: __expr__",
        "          uid: __expr__",
        "        expression: A",
        "        conditions:",
        "        - type: query",
        "          evaluator:",
        f"            type: {op}",
        "            params:",
        f"            - {thr}",
        "          operator:",
        "            type: and",
        "          query:",
        "            params:",
        "            - A",
        "          reducer:",
        "            type: last",
        "            params: []",
        "        refId: B",
    ]
    return "\n".join(out)


RULES = []


def add(*a, **k):
    RULES.append(rule(*a, **k))


# --- the whole stack -----------------------------------------------------------

add("lgtm-workload-degraded", "LGTM — workload missing replicas", "warning", "lgtm", "15m",
    f"""
    # Desired minus available (Deployments) or ready (StatefulSets), per workload.
    (max by (namespace, deployment) (kube_deployment_spec_replicas{{{CW}}})
      - max by (namespace, deployment) (kube_deployment_status_replicas_available{{{CW}}}))
    or
    (max by (namespace, statefulset) (kube_statefulset_replicas{{{CW}}})
      - max by (namespace, statefulset) (kube_statefulset_status_replicas_ready{{{CW}}}))
    """, "gt", 0,
    "{{ or $labels.deployment $labels.statefulset }} has {{ $values.A }} replica(s) fewer than it wants",
    """A Mimir, Loki, Tempo, Pyroscope (lgtm) or Redpanda workload has had fewer
    ready replicas than desired for 15m: a pod that won't schedule, crash-loops or
    fails readiness. Mimir's and Loki's ingesters are zone-aware RF3 and Redpanda keeps
    every partition on all three brokers, so one down still writes; two don't. Caches
    (*-cache) degrade queries only.""")

add("lgtm-memory-near-limit", "LGTM — pod near its memory limit", "warning", "lgtm", "15m",
    f"""
    max by (pod, container) (container_memory_working_set_bytes{{{CW}, container!=""}})
      / max by (pod, container) (kube_pod_container_resource_limits{{{CW}, resource="memory"}})
    """, "gt", 0.9,
    "{{ $labels.pod }} ({{ $labels.container }}) uses {{ humanizePercentage $values.A }} of its memory limit",
    """Working set above 90% of the limit for 15m. Every lgtm and Redpanda pod has a
    hard memory limit so a burst OOM-kills that pod and not the node; this is the
    warning before that kill. Ingesters grow with series (Mimir) or streams (Loki),
    Tempo's live-stores with live traces, block-builders with the block they build.""")

add("lgtm-object-storage-errors", "LGTM — object storage errors", "warning", "lgtm", "15m",
    f"""
    # Failed / all object storage operations per component, over the four clients.
    (sum by (job, operation) (rate(thanos_objstore_bucket_operation_failures_total{{{C}, job=~"lgtm/[a-z-]+", job!~"lgtm/(loki|tempo|pyroscope).*"}}[10m]))
      / sum by (job, operation) (rate(thanos_objstore_bucket_operations_total{{{C}, job=~"lgtm/[a-z-]+", job!~"lgtm/(loki|tempo|pyroscope).*"}}[10m])))
    or
    (sum by (job, operation) (rate(objstore_bucket_operation_failures_total{{{C}, job="lgtm/pyroscope"}}[10m]))
      / sum by (job, operation) (rate(objstore_bucket_operations_total{{{C}, job="lgtm/pyroscope"}}[10m])))
    or
    (sum by (job, operation) (rate(loki_s3_request_duration_seconds_count{{{C}, status_code=~"5..|0"}}[10m]))
      / sum by (job, operation) (rate(loki_s3_request_duration_seconds_count{{{C}}}[10m])))
    or
    (sum by (job, operation) (rate(tempodb_backend_request_duration_seconds_count{{{C}, status_code=~"5.."}}[10m]))
      / sum by (job, operation) (rate(tempodb_backend_request_duration_seconds_count{{{C}}}[10m])))
    """, "gt", 0.05,
    "{{ $labels.job }}: {{ humanizePercentage $values.A }} of {{ $labels.operation }} calls to object storage fail",
    """More than 5% of one component's calls of one kind to Hetzner Object Storage
    (hel1.your-objectstorage.com) failed over 10m, for 15m. Blocks, chunks and profiles
    live there; ingesters keep data on their WAL and retry uploads, queries over older
    data fail.""")

# --- Mimir ---------------------------------------------------------------------------

SERIES = f'cortex_ingester_memory_series_created_total{{{C}, job="lgtm/ingester"}} - cortex_ingester_memory_series_removed_total{{{C}, job="lgtm/ingester"}}'
OVR = f'cortex_limits_overrides{{{C}, limit_name="max_global_series_per_user"}}'
add("lgtm-mimir-tenant-series-limit", "Mimir — tenant near its series limit", "warning", "mimir", "15m",
    f"""
    # In-memory series per tenant (any ingester; RF3 on three ingesters, so each
    # holds all of them) over the tenant's override, or the default without one.
    (max by (user) ({SERIES}) / on (user) max by (user) ({OVR}))
    or
    ((max by (user) ({SERIES}) unless on (user) max by (user) ({OVR}))
      / scalar(max(cortex_limits_defaults{{{C}, limit_name="max_global_series_per_user"}})))
    """, "gt", 0.8,
    "Mimir tenant {{ $labels.user }} holds {{ humanizePercentage $values.A }} of its series limit",
    """At the limit (max_global_series_per_user, runtimeConfig in apps/mimir/base/
    helm-values.yaml) Mimir rejects every new series for the tenant, SLO recordings
    included. Stale series stay in memory until the next head compaction (every 2h),
    so a day of rollouts or relabeling raises this without more active series.""")

add("lgtm-mimir-rejecting-samples", "Mimir — rejecting samples", "warning", "mimir", "15m",
    f"""
    # Limits and invalid data; leaves out the duplicates Alloy's retries cause.
    sum by (user, reason) (rate(cortex_discarded_samples_total{{{C}, reason!~"new-value-for-timestamp|sample-out-of-order|sample-too-old|sample-timestamp-too-old|duplicate.*"}}[5m]))
    """, "gt", 0,
    "Mimir rejects samples from {{ $labels.user }}: {{ $labels.reason }}",
    """Mimir has discarded samples for 15m for a reason that loses data: a tenant
    limit (per_user_series_limit, rate_limited, ...) or invalid series (label too
    long, too many labels). Out-of-order and duplicate samples from retries are
    left out.""")

add("lgtm-mimir-ring-unhealthy", "Mimir — unhealthy ring member", "warning", "mimir", "15m",
    f"""
    max by (name) (cortex_ring_members{{{C}, state="Unhealthy", job=~"lgtm/(distributor|ingester|store-gateway|compactor)"}})
    """, "gt", 0,
    "Mimir's {{ $labels.name }} ring has {{ $values.A }} unhealthy member(s)",
    """A member stopped heartbeating but is still in the ring, usually a pod that went
    away without leaving (a node lost, a forced delete). A stale ingester still
    counts toward the ring: writes need a quorum without it, and it shrinks each
    ingester's share of the series limit.""")

add("lgtm-mimir-query-queueing", "Mimir — queries waiting in the queue", "warning", "mimir", "5m",
    f"""
    histogram_quantile(0.99, sum by (le) (rate(cortex_query_scheduler_queue_duration_seconds_bucket{{{C}, job="lgtm/query-scheduler"}}[15m])))
    """, "gt", 5,
    "Mimir queries wait {{ humanizeDuration $values.A }} in the queue (p99)",
    """Every querier worker is busy and queries wait. At 30s the query-frontend
    gives up (499) and Grafana's rules and SLO recordings fail (2026-11-29, 03:00).
    The SLO plugin's 28d queries arrive in a burst at the top of each hour.""")

add("lgtm-mimir-compactor-stalled", "Mimir — compactor not completing", "warning", "mimir", "15m",
    f"""
    time() - max(cortex_compactor_last_successful_run_timestamp_seconds{{{C}}} > 0)
    """, "gt", 21600,
    "Mimir's compactor last finished a run {{ humanizeDuration $values.A }} ago",
    """The compactor runs every hour. Without it blocks pile up in object storage: queries
    over older data read more blocks and get slower, and retention isn't applied.""")

add("lgtm-mimir-blocks-not-shipped", "Mimir — ingester not shipping blocks", "critical", "mimir", "15m",
    f"""
    (time() - max by (pod) (cortex_ingester_shipper_last_successful_upload_timestamp_seconds{{{C}}}) > 14400)
    and on (pod)
    max by (pod) (cortex_ingester_shipper_last_successful_upload_timestamp_seconds{{{C}}}) > 0
    """, "gt", 0,
    "{{ $labels.pod }} hasn't uploaded a block to object storage for 4h",
    """Ingesters cut a block every 2h and upload it. Until it's uploaded the data
    exists only on the ingesters' volumes (all three zones), and the WAL grows.""")

add("lgtm-mimir-store-gateway-stale", "Mimir — store-gateway not syncing", "warning", "mimir", "15m",
    f"""
    (time() - min by (pod) (cortex_bucket_stores_blocks_last_successful_sync_timestamp_seconds{{{C}}}) > 3600)
    and on (pod)
    min by (pod) (cortex_bucket_stores_blocks_last_successful_sync_timestamp_seconds{{{C}}}) > 0
    """, "gt", 0,
    "{{ $labels.pod }} last synced the bucket {{ humanizeDuration $values.A }} ago",
    """Store-gateways list the bucket every 15m to learn about new and compacted
    blocks. A stale one answers queries over older data from an old block list:
    recent blocks are missing or deleted ones fail.""")

# --- Loki ----------------------------------------------------------------------------

add("lgtm-loki-discarding-logs", "Loki — discarding logs", "warning", "loki", "15m",
    f"""
    sum by (tenant, reason) (rate(loki_discarded_samples_total{{{C}}}[5m]))
    """, "gt", 0,
    "Loki discards logs from {{ $labels.tenant }}: {{ $labels.reason }}",
    """Loki has refused lines for 15m: rate or stream limits (rate_limited,
    stream_limit, per_stream_rate_limit), lines too old (greater_than_max_sample_age)
    or too far behind their stream. These lines are lost.""")

add("lgtm-loki-flush-failing", "Loki — ingesters failing to flush", "warning", "loki", "15m",
    f"""
    sum by (pod) (rate(loki_ingester_chunks_flush_failures_total{{{C}}}[5m]))
    """, "gt", 0,
    "{{ $labels.pod }} fails to flush chunks to object storage",
    """Chunks stay in the ingester (and its WAL) until a flush succeeds; memory grows
    and queries past the ingesters' window miss the unflushed data.""")

add("lgtm-loki-query-errors", "Loki — queries failing", "warning", "loki", "15m",
    f"""
    sum(rate(loki_request_duration_seconds_count{{{C}, job="lgtm/loki-query-frontend", route=~"loki_api_v1_(query|query_range|labels|label_name_values|series)", status_code=~"5.."}}[30m]))
      / sum(rate(loki_request_duration_seconds_count{{{C}, job="lgtm/loki-query-frontend", route=~"loki_api_v1_(query|query_range|labels|label_name_values|series)"}}[30m]))
    """, "gt", 0.1,
    "{{ humanizePercentage $values.A }} of Loki queries fail",
    """More than 10% of queries through the query-frontend answered 5xx over 30m.
    Grafana's log alert rules (bs-policy-publish-failing, ...) and Explore run
    these.""")

add("lgtm-loki-compactor-stalled", "Loki — compactor not completing", "warning", "loki", "15m",
    f"""
    time() - max(loki_boltdb_shipper_compact_tables_operation_last_successful_run_timestamp_seconds{{{C}}} > 0)
    """, "gt", 10800,
    "Loki's compactor last finished a run {{ humanizeDuration $values.A }} ago",
    """The compactor merges each day's index files (every 10m). Without it queries read
    many small index files and slow down.""")

# --- Tempo ---------------------------------------------------------------------------

add("lgtm-tempo-discarding-spans", "Tempo — discarding spans", "warning", "tempo", "15m",
    f"""
    sum by (tenant, reason) (rate(tempo_discarded_spans_total{{{C}}}[5m]))
    """, "gt", 0,
    "Tempo discards spans from {{ $labels.tenant }}: {{ $labels.reason }}",
    """Tempo has refused spans for 15m: trace_too_large (a trace past 5MB, often one
    that never ends), live_traces_exceeded (max_traces_per_user), rate limits. These
    spans are lost.""")

add("lgtm-tempo-kafka-produce-failing", "Tempo — spans not written to Kafka", "critical", "tempo", "5m",
    f"""
    sum(rate(tempo_distributor_produce_failures_total{{{C}, reason!="cancelled-before-producing"}}[5m]))
      / sum(rate(tempo_distributor_produce_records_total{{{C}}}[5m]))
    """, "gt", 0.05,
    "{{ humanizePercentage $values.A }} of Tempo's writes to Kafka fail",
    """Distributors write every push to the tempo-traces topic on Redpanda. A failed
    write is a failed push: the sender retries, then drops the spans. Redpanda down
    or without a leader for a partition, or the topic missing.""")

add("lgtm-tempo-block-builder-lag", "Tempo — block-builders falling behind", "warning", "tempo", "5m",
    f"""
    max by (partition) (avg_over_time(tempo_ingest_group_partition_lag_seconds{{{C}, container="block-builder"}}[6m]))
    """, "gt", 300,
    "Tempo's block-builder is {{ humanizeDuration $values.A }} behind on partition {{ $labels.partition }}",
    """Block-builders turn the topic into blocks in the bucket. Behind, new traces
    reach long-term storage late, and past Redpanda's retention (4h) they're lost.""")

add("lgtm-tempo-live-store-lag", "Tempo — live-stores falling behind", "warning", "tempo", "5m",
    f"""
    max by (partition) (avg_over_time(tempo_ingest_group_partition_lag_seconds{{{C}, container="live-store"}}[6m]))
    """, "gt", 300,
    "Tempo's live-store is {{ humanizeDuration $values.A }} behind on partition {{ $labels.partition }}",
    """Live-stores serve the traces of the last minutes. Behind, recent traces don't
    show up in searches yet; nothing is lost.""")

add("lgtm-tempo-generator-lag", "Tempo — metrics-generator falling behind", "warning", "tempo", "5m",
    f"""
    max by (partition) (tempo_ingest_group_partition_lag_seconds{{{C}, container="metrics-generator"}})
    """, "gt", 900,
    "Tempo's metrics-generator is {{ humanizeDuration $values.A }} behind on partition {{ $labels.partition }}",
    """The metrics-generator reads the topic to compute span metrics and service
    graphs. Behind, those metrics arrive late and Mimir may reject them as too old.""")

add("lgtm-tempo-partitions-unowned", "Tempo — Kafka partitions without a consumer", "critical", "tempo", "10m",
    f"""
    # Active partitions in the live-store partition ring, minus those a live-store
    # (or a block-builder) owns.
    max(tempo_partition_ring_partitions{{{C}, name="livestore-partitions", state=~"Active|Inactive"}})
    - min(
        count(count by (partition) (tempo_live_store_partition_owned{{{C}}}))
        or vector(0)
      )
    or
    max(tempo_partition_ring_partitions{{{C}, name="livestore-partitions", state=~"Active|Inactive"}})
    - (sum(tempo_block_builder_owned_partitions{{{C}}}) or vector(0))
    """, "gt", 0,
    "{{ $values.A }} tempo-traces partition(s) have no live-store or block-builder",
    """One block-builder and one live-store per partition (3). A partition without
    its block-builder never reaches the bucket; without its live-store its recent
    traces can't be queried. Usually a pod that's down.""")

add("lgtm-tempo-backend-jobs-failing", "Tempo — compaction jobs failing", "warning", "tempo", "30m",
    f"""
    sum(increase(tempo_backend_scheduler_jobs_failed_total{{{C}}}[2h]))
      / sum(increase(tempo_backend_scheduler_jobs_created_total{{{C}}}[2h]))
    """, "gt", 0.2,
    "{{ humanizePercentage $values.A }} of Tempo's backend jobs fail",
    """The backend-scheduler hands compaction and retention jobs to the
    backend-worker (Tempo 2's compactor). Over 20% failed across 2h, for 30m: the
    blocklist grows, searches read more blocks, and retention isn't applied. A few
    failures on object storage timeouts are normal at night and are retried.""")

add("lgtm-tempo-polls-failing", "Tempo — blocklist polls failing", "warning", "tempo", "5m",
    f"""
    sum(increase(tempodb_blocklist_poll_errors_total{{{C}}}[1h]))
    """, "gt", 2,
    "Tempo failed to poll the blocklist {{ $values.A }} times in the last hour",
    """Queriers and the backend-scheduler list the bucket to know which blocks
    exist. A failing poll leaves them on a stale list: new traces aren't found,
    compaction stalls.""")

add("lgtm-tempo-generator-write-failing", "Tempo — span metrics not written", "warning", "tempo", "15m",
    f"""
    sum(rate(prometheus_remote_storage_samples_failed_total{{{C}, job="lgtm/tempo-metrics-generator"}}[5m]))
    + sum(rate(prometheus_remote_storage_samples_dropped_total{{{C}, job="lgtm/tempo-metrics-generator"}}[5m]) or vector(0))
    """, "gt", 0,
    "Tempo's metrics-generator fails to write span metrics to Mimir",
    """The metrics-generator remote-writes service graphs and span RED metrics to
    Mimir (spechtlabs). Failing samples are lost: service graphs and the knowledge
    graph go stale.""")

# --- Redpanda (Tempo's Kafka) -----------------------------------------------------------

add("lgtm-redpanda-unavailable-partitions", "Redpanda — partitions without a leader", "critical", "redpanda", "5m",
    f"""
    max(redpanda_cluster_unavailable_partitions{{{RP}}})
    """, "gt", 0,
    "{{ $values.A }} Redpanda partition(s) have no leader",
    """A partition without a leader takes no writes: Tempo's distributors fail their
    pushes for it. Needs two of the three brokers up.""")

add("lgtm-redpanda-under-replicated", "Redpanda — partitions under-replicated", "warning", "redpanda", "15m",
    f"""
    max(redpanda_kafka_under_replicated_replicas{{{RP}}})
    """, "gt", 0,
    "Redpanda has {{ $values.A }} under-replicated replica(s)",
    """Some partition has fewer than its three replicas in sync, usually a broker that
    is down or catching up. One more broker lost and that partition stops taking
    writes.""")

add("lgtm-redpanda-disk-low", "Redpanda — disk space low", "warning", "redpanda", "15m",
    f"""
    max(redpanda_storage_disk_free_space_alert{{{RP}}})
    """, "gt", 0,
    "A Redpanda broker is low on disk",
    """Redpanda's own disk alert (1 low, 2 degraded: it stops taking writes). The
    20Gi volumes hold 4h of tempo-traces; a consumer stuck long enough fills them
    only if retention is raised.""")

# --- Pyroscope -----------------------------------------------------------------------

add("lgtm-pyroscope-no-leader", "Pyroscope — metastore without a leader", "warning", "pyroscope", "10m",
    f"""
    max(pyroscope_metastore_raft_state{{{C}, job="lgtm/pyroscope", state="Leader"}})
    """, "lt", 1,
    "Pyroscope's metastore has no raft leader",
    """The single Pyroscope pod's metastore must lead its one-node raft group, or no
    block metadata is written: profiles aren't stored and queries find nothing new.""")


def main():
    head = """# Generated by hack/gen-lgtm-alert-rules.py: edit that, not this.
#
# Mimir, Loki, Tempo and Pyroscope on specht-labs (namespace lgtm), in
# Infrastructure › Observability. Runbook: system:observability's TechDocs,
# how-to/respond-to-an-lgtm-alert (one section per uid).
apiVersion: grafana.integreatly.org/v1beta1
kind: GrafanaAlertRuleGroup
metadata:
  name: specht-labs-lgtm
spec:
  instanceSelector:
    matchLabels:
      dashboards: grafana-cloud
  folderRef: observability
  # 2m like the other groups since 2026-11-29: evaluations land on Mimir's
  # query path.
  interval: 2m
  rules:
"""
    with open(OUT, "w") as fh:
        fh.write(head + "\n".join(RULES) + "\n")
    print(f"wrote {len(RULES)} rules to {OUT}")
    rows = "\n".join(
        f"| [{t}](../how-to/respond-to-an-lgtm-alert.md#{u}) | `{u}` | {s} | {c} | {f} |"
        for u, t, s, f, c in TABLE)
    with open(DOC, "w") as fh:
        fh.write(f"""# Alerts and SLOs

<!-- Generated by hack/gen-lgtm-alert-rules.py: edit that, not this. -->

Rule group `specht-labs-lgtm` in *Infrastructure › Observability*, evaluated every 2m against *Mimir (spechtlabs)*. Each rule carries `service` (`lgtm`, `mimir`, `loki`, `tempo`, `pyroscope`), `severity`, `category: health` and `cluster: specht-labs`, and links its section of [Respond to an LGTM alert](../how-to/respond-to-an-lgtm-alert.md). The query and its comments are in `apps/grafana-operator/cluster/specht-labs/grafanaalertrules-lgtm.yaml`. *Fires when* is the threshold on the query's value; *for* is how long it has to hold.

| Rule | uid | Severity | Fires when | For |
|---|---|---|---|---|
{rows}

No data counts as OK for all of them: a component that's gone entirely shows up in [lgtm-workload-degraded](../how-to/respond-to-an-lgtm-alert.md#lgtm-workload-degraded) instead.

## Elsewhere

| What | Where | Runbook |
|---|---|---|
| Loki — no logs accepted (`pf-loki-ingest-stalled`) | `grafanaalertrules-platform.yaml` | [section](../how-to/respond-to-an-lgtm-alert.md#pf-loki-ingest-stalled) |
| Tempo — no traces accepted (`pf-tempo-ingest-stalled`) | `grafanaalertrules-platform.yaml` | [section](../how-to/respond-to-an-lgtm-alert.md#pf-tempo-ingest-stalled) |
| Restarts, volumes filling, nodes | `pf-pod-restarting`, `pf-pvc-filling`, `pf-node-not-ready` in `grafanaalertrules-platform.yaml` | |

## SLOs

Five SLOs in `apps/grafana-operator/cluster/specht-labs/slos/`, synced to Grafana SLO by the slo-sync Job. Their fast- and slow-burn alerts link `#slo-<name>`:

| SLO | Name | Runbook |
|---|---|---|
| Mimir — Ingestion availability | `mimiringestavail` | [section](../how-to/respond-to-an-lgtm-alert.md#slo-mimiringestavail) |
| Mimir — Query availability | `mimirqueryavail` | [section](../how-to/respond-to-an-lgtm-alert.md#slo-mimirqueryavail) |
| Mimir — Query latency | `mimirquerylatency` | [section](../how-to/respond-to-an-lgtm-alert.md#slo-mimirquerylatency) |
| Loki — Ingestion availability | `lokiingestavail` | [section](../how-to/respond-to-an-lgtm-alert.md#slo-lokiingestavail) |
| Tempo — Ingestion availability | `tempoingestavail` | [section](../how-to/respond-to-an-lgtm-alert.md#slo-tempoingestavail) |
""")
    print(f"wrote {DOC}")


if __name__ == "__main__":
    main()
