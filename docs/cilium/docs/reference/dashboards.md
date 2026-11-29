# Dashboards

Five dashboards in Grafana Cloud (<https://spechtlabs.grafana.net>), folder *Infrastructure > Kubernetes Platform*. The JSON lives once in [`components/grafana-dashboards/cilium/`](https://github.com/SpechtLabs/k8s-deployment/tree/main/components/grafana-dashboards/cilium); the grafana-operator delivers it through [`grafanadashboards-cilium.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/grafana-operator/cluster/specht-labs/grafanadashboards-cilium.yaml). Edits in the UI get overwritten. Each has a `datasource` variable (default `mimir-spechtlabs`) and a `cluster` variable, and every query is scoped with `cluster="$cluster"`.

| Dashboard | UID | Source | Shows |
|---|---|---|---|
| [Cilium / Network policy](https://spechtlabs.grafana.net/d/cilium-network-policy) | `cilium-network-policy` | written for this repo | the default-deny rollout: AUDIT and dropped verdicts by workload pair, endpoints in audit or enforcing, policy change failures, drops by reason, flows to the world, DNS, policy and endpoint health |
| [Cilium / Agent & operator](https://spechtlabs.grafana.net/d/cilium-agent-operator) | `cilium-agent-operator` | the chart's agent and operator dashboards, with a health row on top and operator and Envoy panels added | agents up per node, unreachable nodes and health endpoints, endpoints not ready, BPF map pressure, failing controllers, operator up; then the chart's API, BPF, conntrack, drops, policy and endpoint panels |
| [Cilium / Hubble](https://spechtlabs.grafana.net/d/cilium-hubble) | `cilium-hubble` | the chart's `hubble-dashboard.json` | flows per node, types, verdicts, drop reasons, TCP, ICMP, DNS, lost events. The HTTP panels stay empty: no L7 visibility |
| [Cilium / Hubble / Network overview (namespace)](https://spechtlabs.grafana.net/d/cilium-hubble-network-ns) | `cilium-hubble-network-ns` | the chart's | flows by type and verdict, top sources and destinations, missing SYN-ACKs, policy drops, per namespace pair |
| [Cilium / Hubble / DNS (namespace)](https://spechtlabs.grafana.net/d/cilium-hubble-dns-ns) | `cilium-hubble-dns-ns` | the chart's | DNS queries, top names, missing responses, errors, per namespace |

The chart's L7 HTTP dashboard is left out. The vendored ones come from `apps/cilium/base/charts/cilium-1.20.5/cilium/files/`; [Upgrade Cilium](../how-to/upgrade-cilium.md) says when to compare them again.

## Cilium / Network policy, row by row

The top panel, *Rolling out the default deny*, explains how to read the dashboard and links to `docs/network-policies.md` (which points here) and Backstage's `/cilium` page.

| Row | Panels |
|---|---|
| Rollout status (dashboard time range) | *AUDIT verdicts*, *Dropped verdicts*, *Policy-denied packets (agent)*, *Endpoints in audit mode*, *Endpoints enforcing*, *Policy change failures* |
| Policy verdicts (Hubble) | *Policy verdicts by action*, *Dropped and AUDIT verdicts by direction and match*, *AUDIT verdicts over time, top 10 workload pairs* |
| Top workload pairs (dashboard time range) | *Top pairs by AUDIT verdicts (would be dropped)*, *Top pairs by dropped verdicts*: the rollout's to-do list |
| Drops | *Hubble drops by reason*, *Hubble drops by namespace pair, top 15*, *Agent drops by reason and direction*, *Agent policy-denied drops by node* |
| Traffic to the world (toFQDNs) | *Flows to the world by source workload and destination*, *Flows to the world by verdict*, *Dropped or AUDIT flows to the world by workload* |
| DNS | *DNS queries by client namespace*, *DNS responses by rcode*, *DNS errors by rcode and namespace*, *Top queried names by namespace* |
| Policy health (agents) | *Policies loaded per agent*, *Policy changes by outcome*, *Policy implementation delay*, *Endpoint regenerations by outcome*, *Endpoint regeneration time*, *Endpoints by state*, *Endpoints by policy enforcement*, *L7 and DNS proxy verdicts*, *ToFQDN selectors* |

The verdict, world and DNS rows stay empty until the default deny is applied: policy verdicts need a policy that selects pods, and DNS names need the DNS proxy. Set the time range to several days during the rollout; CronJobs and backups run rarely.
