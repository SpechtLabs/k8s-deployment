# Alerts and SLOs

All of it is code in SpechtLabs/k8s-deployment under [`apps/grafana-operator/cluster/specht-labs/`](https://github.com/SpechtLabs/k8s-deployment/tree/main/apps/grafana-operator/cluster/specht-labs), applied to Grafana Cloud by the grafana-operator; edits in the UI get overwritten. What to do for each: [Respond to a Cilium alert](../how-to/respond-to-a-cilium-alert.md).

## Alert rules

[`grafanaalertrules-cilium.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/grafana-operator/cluster/specht-labs/grafanaalertrules-cilium.yaml): two Grafana-managed rule groups in folder *Infrastructure > Kubernetes Platform*, evaluated every minute against `mimir-spechtlabs` (the spechtlabs Mimir tenant, queried over PDC). Every rule has label `service: cilium` and `category: health` or `network-policy`; `noDataState: OK`, so a rule on metrics that don't exist yet stays quiet; `execErrState: Error`. All rules select `cluster="specht-labs"`.

Group `specht-labs-cilium`, the health of agents, operator, relay, BPF maps, drops and the DNS proxy:

| Rule (uid) | Fires when | For | Severity |
|---|---|---|---|
| Cilium — metrics stopped (`cil-metrics-stopped`) | a node's `cilium_version` or `hubble_flows_processed_total` series existed in the last day but not now, and the node exists | 15m | warning |
| Cilium — agent not ready on every node (`cil-agents-not-ready`) | `cilium` or `cilium-envoy` DaemonSet: desired minus ready > 0 | 10m | warning |
| Cilium — many agents down (`cil-agents-down`) | `cilium` DaemonSet: desired minus ready > 2 | 5m | **critical** |
| Cilium — agent restarted (`cil-agent-restarted`) | a `cilium-agent` or `cilium-envoy` container restarted in the last hour | 0s | warning |
| Cilium — operator down (`cil-operator-down`) | `cilium-operator` available replicas < 1 | 5m | warning |
| Cilium — hubble-relay down (`cil-relay-down`) | `hubble-relay` available replicas < 1 | 15m | warning |
| Cilium — peers unreachable (`cil-nodes-unreachable`) | per node, `cilium_unreachable_nodes` or `cilium_unreachable_health_endpoints` > the number of NotReady nodes | 10m | warning |
| Cilium — agents can't reach their peers (`cil-network-partition`) | more than 2 nodes match the rule above | 5m | **critical** |
| Cilium — controllers failing (`cil-controllers-failing`) | `cilium_controllers_failing` > 0 | 15m | warning |
| Cilium — endpoint regeneration failing (`cil-endpoint-regen-failing`) | `cilium_endpoint_regenerations_total{outcome="fail"}` increased in 15m | 15m | warning |
| Cilium — endpoints stuck not ready (`cil-endpoints-not-ready`) | `cilium_endpoint_state` other than ready, disconnecting, disconnected > 0 | 15m | warning |
| Cilium — policy change rejected (`cil-policy-import-failed`) | `cilium_policy_change_total{outcome="fail"}` increased in 30m | 0s | warning |
| Cilium — BPF policy map almost full (`cil-policy-map-pressure`) | `cilium_bpf_map_pressure` of a policy map > 0.8 | 15m | warning |
| Cilium — BPF map almost full (`cil-bpf-map-pressure`) | `cilium_bpf_map_pressure` of any other map > 0.9 | 15m | warning |
| Cilium — packets dropped (not policy) (`cil-drops-non-policy`) | `rate(cilium_drop_count_total[10m])` per node and reason > 0.5/s, background reasons excluded | 15m | warning |
| Cilium — DNS proxy failing (`cil-dns-proxy-errors`) | DNS proxy replies with error `timeout` or `proxyErr` > 5 % of a node's queries, at > 0.05 queries/s | 10m | warning |
| Cilium — DNS answers failing (`cil-dns-servfail`) | `hubble_dns_responses_total{rcode="Server Failure"}` > 5 % of all, cluster-wide, at > 0.05/s | 15m | warning |

Excluded from *packets dropped*: Policy denied, Policy denied by denylist, Authentication required, Stale or unroutable IP, Unsupported L3 protocol, IGMP handled, IGMP subscribed, Multicast handled, Punt to proxy.

Group `specht-labs-cilium-policy`, the default-deny rollout:

| Rule (uid) | Fires when | For | Severity |
|---|---|---|---|
| Network policy — default deny would drop traffic (`cil-policy-audit`) | `hubble_policy_verdicts_total{action="audit"}` grew in the last hour for a workload pair and direction (new series count whole) | 0s | warning |
| Network policy — denied traffic rising (`cil-policy-denied-rise`) | `hubble_policy_verdicts_total{action="dropped"}` > 0.05/s for a pair, and new (none the day before) or 5x its daily rate | 10m | warning |

Not covered here on purpose: crash-looping pods and NotReady nodes in general (`grafanaalertrules-platform.yaml`), and the identity count (no baseline; what it breaks is the policy map, which has its rule).

!!! note "runbook_url"
    Every rule's `runbook_url` is `https://backstage.k8s.specht-labs.de/docs/default/component/cilium/how-to/respond-to-a-cilium-alert/#<uid>`. The ids are fixed in the headings (`{#cil-agents-down}`), so renaming a heading doesn't break the links; a new rule needs a new section with its uid.

## SLOs

Grafana SLO definitions in [`slos/`](https://github.com/SpechtLabs/k8s-deployment/tree/main/apps/grafana-operator/cluster/specht-labs/slos), applied by `slo-sync`. Labels `service_name: cilium`, `team_name: specht-labs`, `tier: platform`; the generated burn-rate alerts carry `service: cilium` and land in folder *Grafana SLO*: *Error Budget Burn Rate is Very High* (fast burn, critical) and *Error Budget Burn Rate is High* (slow burn, warning). Their `runbook_url` is `#slo-<name>`.

| SLO (name) | Objective | SLI | Data from | File |
|---|---|---|---|---|
| Cilium — Datapath delivery (`ciliumdatapath`) | 99.9 % / 28d | forwarded packets over forwarded plus dropped, drops that are intended or not delivery failures left out | `cilium_forward_count_total`, `cilium_drop_count_total` | `cilium-datapath-delivery.yaml` |
| Cilium — DNS resolution (`ciliumdnsavail`) | 99.5 % / 28d | responses with No Error or Non-Existent Domain over queries through the DNS proxy, policy-denied queries left out | `hubble_dns_responses_total`, `hubble_dns_queries_total` | `cilium-dns-availability.yaml` |
| Cilium — Endpoint regeneration (`ciliumepregen`) | 99 % / 28d | successful regenerations over all | `cilium_endpoint_regenerations_total` | `cilium-endpoint-regeneration.yaml` |

`ciliumdatapath` leaves out: Policy denied, Policy denied by denylist, Unsupported L3 protocol, Unsupported L2 protocol, Stale or unroutable IP, Is a ClusterIP, Service backend not found. A packet can count as forwarded twice (leaving one pod, arriving at the other) but as dropped once, so the SLI understates the drop share by up to about 2x. `ciliumdnsavail` has no data until the default deny is applied. None of the three had a measured baseline when written (metrics enabled 2026-11-29); each file says to revisit the objective after 28 days.

## Routing

[`grafananotificationpolicy.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/grafana-operator/cluster/specht-labs/grafananotificationpolicy.yaml) sends everything to Grafana IRM. Critical alerts go out after 30 seconds and repeat every 4 hours while firing; warnings are batched and repeat daily. Only *Cilium — many agents down*, *Cilium — agents can't reach their peers* and the SLOs' fast burns are critical.
