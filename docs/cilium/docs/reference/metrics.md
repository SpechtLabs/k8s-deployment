# Metrics and labels

Cilium's metrics reach the spechtlabs Mimir tenant (datasource `mimir-spechtlabs`) through grafana-k8s-monitoring's Alloy, which scrapes the chart's ServiceMonitors. Every series carries `cluster="specht-labs"`; the ServiceMonitors' relabeling adds `node`. The metrics were turned on on 2026-11-29 (`prometheus`, `operator.prometheus`, `envoy.prometheus`, `hubble.metrics`, `hubble.relay.prometheus` in [`helm-values.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/base/helm-values.yaml)).

| Source | Port | Prefix | ServiceMonitor |
|---|---|---|---|
| agent | 9962 (host network) | `cilium_` | `cilium-agent` |
| Hubble, in the agent | 9965 (host network) | `hubble_` | `hubble` |
| operator | 9963 (host network) | `cilium_operator_` | from `operator.prometheus.serviceMonitor` |
| cilium-envoy | 9964 (host network) | `envoy_` | from `envoy.prometheus.serviceMonitor` |
| hubble-relay | 9966 (pod) | `hubble_relay_`, `grpc_` | from `hubble.relay.prometheus.serviceMonitor` |

`kubectl -n kube-system get servicemonitor` lists them once they're synced. Inside an agent, `cilium-dbg metrics list` prints the agent's own metrics with their current values.

## Agent metrics the alerts, SLOs and dashboards use

| Metric | Labels used | Used by |
|---|---|---|
| `cilium_version` | `node` | *metrics stopped*, the dashboards' `cluster` variable |
| `cilium_unreachable_nodes`, `cilium_unreachable_health_endpoints` | `node` | *peers unreachable*, *agents can't reach their peers* |
| `cilium_controllers_failing` | `node` | *controllers failing* |
| `cilium_endpoint_regenerations_total` | `outcome` (`success`, `fail`) | *endpoint regeneration failing*, SLO `ciliumepregen` |
| `cilium_endpoint_state` | `endpoint_state` | *endpoints stuck not ready* |
| `cilium_policy_change_total` | `source`, `operation`, `outcome` | *policy change rejected* |
| `cilium_bpf_map_pressure` | `map_name` (reported above 10 % full) | *BPF policy map almost full*, *BPF map almost full* |
| `cilium_drop_count_total` | `reason`, `direction` | *packets dropped (not policy)*, SLO `ciliumdatapath` |
| `cilium_forward_count_total` | `direction` | SLO `ciliumdatapath` |
| `cilium_proxy_upstream_reply_seconds_count` | `protocol_l7="dns"`, `scope="totalTime"`, `error` | *DNS proxy failing* |
| `cilium_policy_endpoint_enforcement_status` | `enforcement` (`audit-*` in audit mode) | *Endpoints in audit mode*, *Endpoints enforcing* |
| `cilium_policy`, `cilium_policy_implementation_delay`, `cilium_fqdn_selectors`, `cilium_endpoint_regeneration_time_stats_seconds` | | the *Policy health* row |

kube-state-metrics provides the rest: `kube_daemonset_status_*`, `kube_deployment_status_replicas_available`, `kube_pod_container_status_restarts_total` and `..._last_terminated_reason`, `kube_node_info`, `kube_node_status_condition`.

## Hubble metrics

Each entry in `hubble.metrics.enabled` is one metric family with its options. Contexts decide what the `source` and `destination` labels hold; `labelsContext` adds labels. [Why these contexts](../explanation/hubble-metric-contexts.md) explains the choices. The entries, as in the values:

```yaml
- dns:query;ignoreAAAA;sourceContext=namespace;destinationContext=namespace
- drop:sourceContext=namespace;destinationContext=namespace;labelsContext=source_namespace,destination_namespace
- tcp:labelsContext=source_namespace,destination_namespace
- flow:labelsContext=source_namespace,destination_namespace
- icmp:labelsContext=source_namespace,destination_namespace
- port-distribution
- http
- policy:sourceContext=workload-name|reserved-identity;destinationContext=workload-name|reserved-identity;labelsContext=source_namespace,destination_namespace
- flows-to-world:any-drop;port;destinationContext=dns|ip;labelsContext=source_namespace,source_workload
```

| Entry | Metrics | Labels |
|---|---|---|
| `dns` | `hubble_dns_queries_total`, `hubble_dns_responses_total`, `hubble_dns_response_types_total` | `rcode`, `qtypes`, `ips_returned`, `query` (the name), `source`, `destination` (namespaces). AAAA queries left out |
| `drop` | `hubble_drop_total` | `reason`, `protocol`, `source`, `destination` (namespaces), `source_namespace`, `destination_namespace` |
| `tcp` | `hubble_tcp_flags_total` | `flag`, `family`, namespaces |
| `flow` | `hubble_flows_processed_total` | `type`, `subtype`, `verdict`, namespaces |
| `icmp` | `hubble_icmp_total` | `family`, `type`, namespaces |
| `port-distribution` | `hubble_port_distribution_total` | `protocol`, `port` |
| `http` | `hubble_http_requests_total`, `..._responses_total`, `..._request_duration_seconds` | empty: no L7 visibility on this cluster |
| `policy` | `hubble_policy_verdicts_total` | `action` (`forwarded`, `dropped`, `audit`, ...), `direction`, `match`, `source`, `destination` (a workload name, or a reserved identity such as `reserved:world`), namespaces |
| `flows-to-world` | `hubble_flows_to_world_total` | `verdict`, `protocol`, `port`, `destination` (the DNS name, else the IP), `source_namespace`, `source_workload`. `any-drop` counts drops for any reason, not only policy |

Two things to keep in mind when you query them:

- On a DNS **response** the source is CoreDNS and the destination the pod that asked, so `hubble_dns_responses_total{source}` is `kube-system`. Group responses by `destination` for the client namespace; queries by `source`.
- `hubble_dns_*`, `hubble_policy_verdicts_total` and the names in `hubble_flows_to_world_total` exist only once the default deny is applied. Hubble sees DNS only at the DNS proxy, and a policy verdict only where a policy selects the pod. Before that, flows to the world carry IPs.

## Series budget

The spechtlabs tenant's limit is `max_global_series_per_user: 450000` ([`apps/mimir/base/helm-values.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/mimir/base/helm-values.yaml)), raised from 300k on 2026-11-29 for these metrics, with the ingesters at 4Gi. On that day each ingester held the tenant's ~171k series. When Mimir hits the limit it rejects all new series, SLO recordings included, so a new Hubble context or label is a budget question first.
