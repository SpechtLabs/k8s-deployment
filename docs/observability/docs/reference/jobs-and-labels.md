# Scrape jobs and labels

Alloy (`alloy-metrics` in grafana-k8s-monitoring) scrapes the stack's own metrics through ServiceMonitors and writes them to Mimir as tenant **spechtlabs**. Every series carries `cluster="specht-labs"` and `namespace="lgtm"`.

| System | ServiceMonitors | `job` |
|---|---|---|
| Mimir | the chart's (`metaMonitoring.serviceMonitor`), one per component and cache | `lgtm/<component>`: `lgtm/ingester`, `lgtm/querier`, `lgtm/results-cache`, ... |
| Loki | `apps/loki/cluster/specht-labs/servicemonitor.yaml` | `lgtm/loki-<component>`, and `lgtm/loki-<name>` for pods with a `name` label: `lgtm/loki-ingester-zone-a`, `lgtm/loki-memcached-chunks-cache` |
| Tempo | the chart's, plus one relabeling in `apps/tempo/base/helm-values.yaml` | `lgtm/tempo-<component>`: `lgtm/tempo-block-builder`, `lgtm/tempo-live-store`, `lgtm/tempo-metrics-generator` |
| Redpanda | the chart's (`monitoring.enabled`), `/public_metrics` on the admin port | `redpanda`, namespace `redpanda` |
| Pyroscope | `apps/pyroscope/cluster/specht-labs/servicemonitor.yaml` | `lgtm/pyroscope` |

The format, `<namespace>/<component>`, is what Grafana's mixin dashboards match on. The prefixes keep the four systems apart: [Four systems in one namespace](../explanation/one-namespace.md) explains why they're needed.

Two details that bit before:

- **Headless Services.** Loki's and Pyroscope's charts create a headless twin of most Services with the same selector. A ServiceMonitor that selects both scrapes every pod twice; until 2026-11-29 that was about 11,000 duplicate series. Loki's skips Services labelled `prometheus.io/service-monitor=false`, Pyroscope's drops `pyroscope-headless` by name.
- **`cluster` on Mimir's metrics.** The Mimir chart sets `cluster` to its release name (`mimir`) unless `metaMonitoring.serviceMonitor.clusterLabel` is set. It's `specht-labs`, or the resources dashboards can't join with cAdvisor and kube-state-metrics.

Kubernetes metrics about these pods come from the cluster-wide jobs: `integrations/kubernetes/cadvisor`, `integrations/kubernetes/kube-state-metrics` and the kubelet's. Beyla traces and RED metrics cover the stack's pods too, except Pyroscope, which Beyla skips (see [lgtm-tempo-discarding-spans](../how-to/respond-to-an-lgtm-alert.md#lgtm-tempo-discarding-spans)).

The Cilium policy allows Alloy to scrape these ports through `specht-labs.de/cilium-metrics-ports` on the catalog entities: Mimir `tcp:8080, tcp:9150`, Loki `tcp:3100, tcp:8080, tcp:9150`, Tempo `tcp:3200`, Pyroscope `tcp:4040`, Redpanda `tcp:9644`. 9150 is the memcached exporters'.
