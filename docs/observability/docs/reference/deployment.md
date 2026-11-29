# The stack on specht-labs

All four run in namespace `lgtm`, Redpanda in `redpanda`, deployed by Argo CD from `apps/<system>/` (a kustomization that inflates the Helm chart with `helm-values.yaml`; the `lgtm` ApplicationSet in `argo-apps/specht-labs/lgtm.yaml`). Read-path and gateway Deployments run two replicas spread across the regions (`topology.kubernetes.io/region`). Mimir's and Loki's ingesters are zone-aware with replication factor 3, one StatefulSet per zone, one zone per region (hel1, nbg1, fsn1). Tempo 3's write path goes through Kafka instead: Redpanda keeps three replicas of each partition, one broker per region, and Tempo runs one block-builder and one live-store per partition, spread the same way.

| System | Chart | Version | Bucket |
|---|---|---|---|
| Mimir | `mimir-distributed` 6.2.2 | 3.2.3 | `specht-labs-mimir-blocks` |
| Loki | `loki` 7.7.0 (Distributed mode) | 3.6.11 | `specht-labs-loki-chunks` |
| Tempo | `tempo-distributed` 3.30.1 from grafana-community/helm-charts (grafana/helm-charts' is deprecated) | 3.1.1 | `specht-labs-tempo-traces` |
| Pyroscope | `pyroscope` 2.4.4 (monolithic, `-target=all`, v2 storage) | 2.4.4 | `specht-labs-pyroscope` |
| Redpanda | `redpanda` 26.3.1 (charts.redpanda.com) | 26.3.1 | none: topic `tempo-traces`, 4h retention, 20Gi volume per broker |

## Workloads

Memory is a hard limit on every pod, CPU only a request. The numbers as deployed on 2026-11-29:

| Workload | Replicas | Memory request / limit | Updates |
|---|---|---|---|
| mimir-distributor | 2 | 128Mi / 384Mi | rolling |
| mimir-ingester-zone-{a,b,c} | 1 each | 1536Mi / 4Gi, PVC 10Gi | **OnDelete** |
| mimir-querier | 3 (48 workers each) | 128Mi / 512Mi | rolling |
| mimir-query-frontend | 2 | 128Mi / 384Mi | rolling |
| mimir-query-scheduler | 1 | 96Mi / 256Mi | rolling |
| mimir-store-gateway-zone-{a,b,c} | 1 each | 256Mi / 640Mi, PVC 5Gi | **OnDelete** |
| mimir-compactor | 1 | 256Mi / 1Gi, PVC 10Gi | rolling |
| mimir-{results,chunks,index,metadata}-cache | 1 each | see [Caches](caches.md) | rolling |
| mimir-gateway, mimir-overrides-exporter | 2, 1 | 64Mi / 192Mi, 64Mi / 128Mi | rolling |
| mimir-rollout-operator | 1 | 64Mi / 200Mi | rolling |
| loki-distributor | 2 | 64Mi / 192Mi | rolling |
| loki-ingester-zone-{a,b,c} | 1 each | 512Mi / 1Gi, PVC 10Gi | **OnDelete** |
| loki-querier | 2 | 128Mi / 512Mi | rolling |
| loki-query-frontend, loki-query-scheduler | 2, 1 | 64Mi / 256Mi, 64Mi / 128Mi | rolling |
| loki-index-gateway, loki-compactor | 1, 1 | 128Mi / 384Mi (emptyDir) | rolling |
| loki-{results,chunks}-cache | 1 each | see [Caches](caches.md) | rolling |
| tempo-distributor | 2 | 192Mi / 1Gi | rolling |
| tempo-block-builder | 3 (one per partition) | 512Mi / 4Gi | rolling |
| tempo-live-store | 3 (one per partition) | 512Mi / 4Gi, PVC 10Gi | rolling |
| tempo-querier, tempo-query-frontend | 2, 2 | 128Mi / 384Mi, 64Mi / 256Mi | rolling |
| tempo-backend-scheduler, tempo-backend-worker | 1, 1 | 64Mi / 256Mi, 256Mi / 3Gi | rolling |
| tempo-metrics-generator | 1 | 128Mi / 512Mi | rolling |
| pyroscope | 1 | 256Mi / 1Gi, PVC 10Gi | rolling |
| redpanda (namespace `redpanda`) | 3 | 2Gi / 2Gi (CPU request 250m), PVC 20Gi | rolling |

**OnDelete** StatefulSets are rolled by the rollout-operator from Mimir's chart, one zone at a time across Mimir and Loki: [Roll out a change to a stateful component](../how-to/roll-out-a-stateful-change.md).

## Limits per tenant

| System | Limit | Where |
|---|---|---|
| Mimir | `max_global_series_per_user`: 600000 for spechtlabs, 150000 (default) for the others | `runtimeConfig.overrides` in `apps/mimir/base/helm-values.yaml`, reloaded live |
| Tempo | `max_traces_per_user`: 50000 live traces per live-store; `max_bytes_per_trace`: 5MB (default) | `overrides.defaults` in `apps/tempo/base/helm-values.yaml` |
| Loki | chart defaults; no retention | `loki.limits_config` in `apps/loki/base/helm-values.yaml` |

Each Helm values file explains, in comments, why a number is what it is and when it last changed. Read those before changing one: [Change a limit](../how-to/change-a-limit.md).

## How data gets in and out

Tenants push through the tailnet gateway, whose per-tenant HTTPRoutes (`apps/<system>/cluster/specht-labs/httproutes.yaml`) set `X-Scope-OrgID`. Grafana Cloud queries the same routes through its private data source connection; the data sources are in `apps/grafana-operator/cluster/specht-labs/grafanadatasources.yaml`. Tempo's metrics-generator writes span metrics straight to `mimir-gateway` inside the cluster, as tenant spechtlabs.
