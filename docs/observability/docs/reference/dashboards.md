# Dashboards

36 dashboards in Grafana, *Infrastructure › Observability*, one folder per system and one for Redpanda. They read *Mimir (spechtlabs)* (and *Loki (spechtlabs)* for log panels) and open on cluster `specht-labs`, namespace `lgtm`; nothing needs picking.

| Folder | Dashboards | Start at |
|---|---|---|
| Mimir | 19 from the Mimir mixin: Overview (+ resources, networking), Writes, Reads (each + resources, networking), Queries, Slow queries, Object store, Compactor (+ resources), Tenants, Top tenants, Rollout progress, Config, Overrides | [Mimir / Overview](https://spechtlabs.grafana.net/d/ffcd83628d7d4b5a03d1cafd159e6c9c) |
| Loki | 7 from the Loki mixin: Operational, Reads, Writes (each + resources), Chunks, Logs | [Loki / Operational](https://spechtlabs.grafana.net/d/loki-operational) |
| Tempo | 8 from the Tempo 3.1 mixin: Operational, Reads, Writes, Resources, Tenants, Block builder, Live-store, Backend work | [Tempo / Operational](https://spechtlabs.grafana.net/d/a6175b9cc7ec20591890117c39580030) |
| Pyroscope | 1 written for this deployment: requests, ingestion, metastore, object storage, resources | [Pyroscope / Overview](https://spechtlabs.grafana.net/d/pyroscope-overview) |
| Redpanda | 1, Redpanda's self-hosted dashboard (redpanda-data/observability), scoped to `job="redpanda"` | [Redpanda / Overview](https://spechtlabs.grafana.net/d/redpanda-overview) |

The catalog entities link them: `grafana/dashboard-selector: "tags @> '<system>'"` on component:mimir, loki, tempo and pyroscope.

## How they're made

`hack/gen-lgtm-dashboards.py` downloads the mixins from GitHub at the versions that run (`SOURCES` in the script), adapts them, and writes `components/grafana-dashboards/lgtm/<system>/*.json`, the kustomization that turns them into ConfigMaps, and the GrafanaDashboard objects (`grafanadashboards-lgtm.yaml`). The adaptations:

- **Recording rules inlined.** The mixins read series a Mimir or Loki ruler would record (`cluster_job_route:cortex_request_duration_seconds_bucket:sum_rate`, ...). Neither runs a ruler here, so each simple `sum(rate(...))` rule becomes its raw query, with the panel's selector and any `offset` moved inside. Mimir's *Scaling* dashboard needs multi-step rules that can't be inlined and is left out.
- **Job prefixes and pod filters.** Loki's and Tempo's job matchers get `loki-` / `tempo-`, matching [the scrape jobs](jobs-and-labels.md). Selectors on `container` get `pod=~"<system>-.*"`, since all four systems name containers `ingester`, `querier`, `distributor`.
- **What doesn't run here is removed:** the Mimir ruler and Alertmanager, Kafka ingest storage, the HA tracker, autoscaling; Loki's bloom components, retention and deletion (not configured), the cloud index stores; Tempo's memcached, redaction and push-path panels, and its Rollout progress dashboard (all of it on Grafana's internal gateway); Tempo 2's compactor panels now show the backend-worker; Grafana's internal gateway; and two metrics nothing collects here (the kubelet's log filesystem, node disks joined to cAdvisor). Rows left with only their explanatory text go too, and so do links to dashboards that aren't generated.
- **Defaults**: data source, cluster, namespace, and classic histograms (no native histograms are scraped).

On 2026-11-29 every panel query was run against Mimir: 581 panels, no errors. About 50 panels show *No data*; they plot failures, rejections, restarts and features not in use, and fill in when one of those happens.

Grafana's operator re-reads the ConfigMaps every 10 minutes, so after a push it can take that long before Grafana shows a change. To regenerate them: [Update the dashboards or alerts](../how-to/update-the-dashboards-and-alerts.md).
