# Cilium on specht-labs

Chart `cilium` 1.20.5 from <https://helm.cilium.io/>, release `cilium` in `kube-system`, inflated by Kustomize ([`apps/cilium/base/kustomization.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/base/kustomization.yaml), values in [`helm-values.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/base/helm-values.yaml)). The overlay `apps/cilium/cluster/specht-labs/` adds nothing but the catalog entry. Argo CD Application `cilium`, from the `network` ApplicationSet in [`argo-apps/specht-labs/network.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/argo-apps/specht-labs/network.yaml), sync wave -1, automated with prune and self-heal, server-side apply.

## Workloads

| Workload | Kind | Network | Replicas | Requests / memory limit | Metrics |
|---|---|---|---|---|---|
| `cilium` (agent) | DaemonSet | host | 9 (one per node) | 150m, 256Mi / 512Mi | `:9962` agent, `:9965` Hubble |
| `cilium-envoy` | DaemonSet | host | 9 | 100m, 128Mi / 256Mi | `:9964` |
| `cilium-operator` | Deployment | host | 2 | 50m, 64Mi / 256Mi | `:9963` |
| `hubble-relay` | Deployment | pod | 1 | 50m, 64Mi / 128Mi | `:9966` |
| `hubble-ui` | Deployment | pod | 1 | backend 50m, 64Mi / 128Mi; frontend 25m, 32Mi / 64Mi | none |

No container has a CPU limit, on purpose: a throttled agent starves the datapath. The memory limits keep a runaway agent from taking the kubelet down with it (the values' comment dates from the 3.9 GiB `cx23` nodes; all nine are `cx33` now). The agent and operator run at `system-node-critical`. `rollOutCiliumPods`, `operator.rollOutPods` and the Hubble `rollOutPods` restart the pods whenever their config changes; the agent DaemonSet rolls two pods at a time (`maxUnavailable: 2`, the chart default).

## Settings

| Setting | Value | Says |
|---|---|---|
| `kubeProxyReplacement` | `"true"` | Services are handled in eBPF by the agent |
| `ipam.mode` | `kubernetes` | pods get addresses from the node's `spec.podCIDR`, `10.244.<n>.0/24` |
| routing | tunnel, VXLAN (chart default) | pod traffic between nodes is encapsulated (UDP 8472) between the nodes' private addresses `10.0.0.0/24` |
| masquerading | iptables (chart default) | pod traffic leaving the cluster gets the node's address |
| `envoy` | own DaemonSet | the L7 and DNS proxy run outside the agent |
| `hubble.relay`, `hubble.ui` | enabled | cluster-wide flow queries, the UI |
| `prometheus`, `operator.prometheus`, `envoy.prometheus`, `hubble.relay.prometheus` | enabled, with ServiceMonitors | scraped by grafana-k8s-monitoring's Alloy |
| `hubble.metrics.enabled` | see [Metrics and labels](metrics.md) | the Hubble metrics and their label contexts |
| `policyAuditMode` | not set (false) | see [Roll out the default deny](../how-to/roll-out-the-default-deny.md) |

As seen on 2026-11-29 (`cilium-dbg status`): `KubeProxyReplacement: True` on `eth0` (public) and `enp7s0` (private, direct routing), `Routing: Network: Tunnel [vxlan]`, `Masquerading: IPTables`, `Proxy Status: ... Envoy: external`, Hubble with a ring buffer of 4095 flows, `Cluster health: 9/9 reachable`. The kubeadm `kube-proxy` DaemonSet still runs next to it.

## Nodes

Nine `cx33` nodes in three Hetzner locations, one control-plane node and two workers each:

| Location | Nodes |
|---|---|
| fsn1 | `specht-labs-control-plane-flq5p`, `worker-x86-fsn-5jwgc-*` (2) |
| hel1 | `specht-labs-control-plane-rl6qn`, `worker-x86-hel-mjxdl-*` (2) |
| nbg1 | `specht-labs-control-plane-t59t6`, `worker-x86-nbg-d2wgf-*` (2) |

Node names change when Cluster API replaces a node; `kubectl get nodes -L topology.kubernetes.io/region` is the current list. The API server's address for in-cluster clients (the `kubernetes` Service's endpoints) is the control-plane nodes' public addresses; Cluster API reaches the API through the control-plane load balancer, `91.98.221.216`.

## Services in kube-system

| Service | Port | For |
|---|---|---|
| `hubble-peer` | 443 → 4244 on each node | relay to the agents (TLS) |
| `hubble-relay` | 80 | Hubble UI and the hubble CLI |
| `hubble-ui` | 80 | the UI ([port-forward](../how-to/watch-flows-with-hubble.md#over-all-nodes-hubble-ui)) |
| `hubble-metrics`, `cilium-envoy` | 9965, 9964 | metrics scraping (headless) |

## The catalog entry

`component:cilium` in [`apps/cilium/cluster/specht-labs/catalog-info.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/cluster/specht-labs/catalog-info.yaml): namespace `kube-system`, selector `app.kubernetes.io/part-of=cilium`, `consumesApis: api:specht-labs-kubernetes-api`, `cilium-metrics-ports: tcp:9966`. It's an endpoint of the policy but in `kube-system`, so outside the default deny. The metrics port is hubble-relay's, the only Cilium pod not on the host network; the agent, Envoy and operator metrics are reached as nodes (rule `cilium:scrape-nodes`).

## labk3s

labk3s runs the same chart version with its own values (`apps/cilium/cluster/labk3s/`): CNI only, no kube-proxy replacement, no Envoy (the Pi kernels' 39-bit address space), VXLAN over `tailscale0` with MTU 1280, Hubble in the agent only. Its network policy is `cilium:labk3s`, rendered to `apps/cilium-network-policies/cluster/labk3s/policies.yaml` and not applied yet ([Roll out the default deny](../how-to/roll-out-the-default-deny.md#labk3s)).
