# Cilium identities you meet here

Cilium doesn't filter on IP addresses. Every endpoint (pod) gets a numeric security identity derived from its labels, and the agent keeps a map from every IP it knows to an identity, the ipcache. A policy rule like `fromEndpoints: [{matchLabels: {io.kubernetes.pod.namespace: backstage, app.kubernetes.io/name: backstage}}]` matches the identities whose labels fit, wherever those pods run. Pods with the same security-relevant labels share an identity: in the tutorial, `ID:4419` is every Backstage replica, and `ID:36853` every `backstage-db` instance.

Anything that isn't a pod gets a *reserved* identity, and those are where most surprises on this cluster come from. You'll see them in Hubble output, in `cilium-dbg ip list`, and as `reserved:<name>` in the `source` and `destination` labels of `hubble_policy_verdicts_total`. In policy they're `entity:<name>`.

| Identity | Id | On specht-labs |
|---|---|---|
| `host` | 1 | the node the agent runs on: its addresses, and every host-network pod on it |
| `world` | 2 | everything outside the cluster, including the control-plane load balancer `91.98.221.216` |
| `health` | 4 | each node's cilium-health endpoint, used by the reachability probes |
| `remote-node` | 6 | every other node: its private (`10.0.0.x`) and public addresses and its `cilium_host` address (`10.244.<n>.x`) |
| `kube-apiserver` | 7 | the API server's addresses, which here are the three control-plane nodes' **public** IPs (the `kubernetes` Service's endpoints). Identity 7 carries both `kube-apiserver` and `remote-node` |

Checked on 2026-11-29 with `cilium-dbg ip list` in a worker's agent. labk3s differs: its `kube-apiserver` is the `svc:labk3s` VIP, and its nodes are tailnet addresses ([labk3s: a policy without an L7 proxy](labk3s-without-an-l7-proxy.md#where-the-other-differences-come-from)). Three consequences follow.

## Webhooks are called from remote-node

When the API server calls an admission webhook, it opens a connection from the control-plane node to the webhook pod's IP. With VXLAN routing, a connection from a node's own network stack to a pod on another node leaves through `cilium_host`, so its source address is the control-plane node's `cilium_host` address, `10.244.<n>.x`. The receiving agent finds that address in its ipcache as `remote-node`, not as `kube-apiserver`, which only covers the public IPs. A webhook that allows only `entity:kube-apiserver` times out.

That's why every webhook in the catalog says `specht-labs.de/cilium-allow: entity:kube-apiserver, entity:remote-node` (cert-manager, cloudnative-pg, Cluster API, Envoy Gateway). `kube-apiserver` stays in the list for the case the API server's address does end up as the source. The cost is that any process on any other node can reach those webhook ports. There's no narrower identity for "the API server's node" short of a CIDR per node, which Cluster API's node replacements would keep breaking.

If the webhook pod runs on the same control-plane node as the API server instance that calls it, the source is `host`, and that's always allowed (below).

## Host-network pods are nodes

Pods with `hostNetwork: true` share the node's network namespace. Cilium doesn't create an endpoint for them: their traffic comes from the node's address and is `host` on their own node and `remote-node` everywhere else. On specht-labs that's node-exporter and Beyla (grafana-k8s-monitoring), the cilium agent, cilium-envoy and cilium-operator, and hcloud-ccm, among others.

So a rule can't name them by their catalog entity. The scrape of node-exporter, the kubelets and Cilium's own metrics is the rule `cilium:scrape-nodes`, Alloy to `entity:host, entity:remote-node`; Beyla's traffic to Alloy is `cilium:beyla-nodes`, from the same two entities. Policies that select host-network pods by label (`allow-component-hcloud-ccm`, `allow-component-cilium`) have no effect on them; they're in kube-system and open anyway.

## The local host is always allowed

Cilium lets traffic from the endpoint's own node in regardless of policy (the agent's default for `allow-localhost`). That covers the kubelet's liveness and readiness probes, which is why no flow in the catalog mentions them and why a default deny doesn't break probes. It also means a host-network pod reaches every pod on its own node, while needing `entity:remote-node` for pods on other nodes: a flow that "works on some nodes" is often this.

## world, and the API server's two addresses

Pods reach the API server at `kubernetes.default.svc`. Kube-proxy replacement rewrites that Service address to a control-plane node's public IP and port 6443 before policy sees it, so the destination identity is `kube-apiserver` and the port 6443: hence `entity:kube-apiserver` and `tcp:6443` in `api:specht-labs-kubernetes-api`.

Cluster API is different. CAPI and CAPH manage the cluster they run in the way they'd manage a remote one, through the Cluster's `spec.controlPlaneEndpoint`, the Hetzner load balancer at `91.98.221.216`. That address isn't a node, so it's `world`, and the API entity lists it as `cidr:91.98.221.216/32` next to the entity. If CAPH ever recreates the load balancer, the address changes and the CIDR has to follow.

Finally, a destination outside the cluster is `world` with an IP until the DNS proxy has seen a pod resolve it; then `toFQDNs` matches it, and Hubble shows its name. Before the default deny is applied, the DNS proxy isn't in the path and Hubble shows bare IPs like `140.82.121.6:443 (world)`.
