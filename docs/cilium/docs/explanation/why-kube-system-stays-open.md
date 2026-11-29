# Why kube-system stays open

`cilium:specht-labs` has `defaultDeny.exclude: [kube-system]`. The `default-deny` policy selects every pod whose namespace isn't kube-system, so pods there keep Cilium's default: everything allowed, in and out.

What runs in kube-system is what the rest of the cluster needs to be a cluster: the Cilium agent, Envoy and operator, CoreDNS, kube-proxy, metrics-server, and Hetzner's cloud controller manager and CSI driver. A missing flow in an app's namespace breaks that app. A missing flow for CoreDNS breaks name resolution for every pod; one for hcloud-ccm stops load balancers and node addresses; one for the CSI controller stops volumes attaching. Some of these failures don't even show until something changes (a node joins, a volume moves), which is exactly the moment you need them. The policy is new and generated, and its blast radius in kube-system would be the whole cluster, so the trade made in `policy.yaml` is to keep those pods out and accept that they're unconfined.

Several of them couldn't be confined by an endpoint policy anyway. The agent, Envoy, the operator and hcloud-ccm run on the host network; Cilium doesn't treat them as endpoints, and only host policies (the host firewall, off here) could filter them.

## What still happens for kube-system

kube-system's Components are still endpoints, marked *(open)* in the render: `component:cilium`, `hcloud-ccm`, `hcloud-csi`, `metrics-server`. They get `allow-*` policies like everyone else, and those matter in two ways:

- **On the other end.** A pod under the default deny that talks to a kube-system pod needs an egress allow, and a kube-system pod reaching a pod under the default deny needs that pod's ingress allow. The flows from kube-system endpoints are what produce them: Alloy scraping metrics-server on 10250 is allowed in the scraper's egress.
- **DNS for FQDN rules.** An open endpoint with `fqdn:` destinations (hcloud-csi to `api.hetzner.cloud`) gets the DNS rule added to its policy, so its lookups go through the DNS proxy and the policy has its addresses. Its own egress isn't restricted by that, but the flow is documented and ready for the day the namespace comes under the deny.

CoreDNS isn't an endpoint in the catalog; the default deny names it directly in its DNS rule (`k8s-app=kube-dns` in kube-system).

## Bringing it under the deny later

Taking kube-system out of `exclude` would put every pod there under the default deny at once. If that ever happens, do it in audit mode first, like the [main rollout](../how-to/roll-out-the-default-deny.md), and expect to add flows for CoreDNS (to its upstream resolvers), the Hetzner controllers beyond what the catalog has today, and whatever the audit turns up. The plugin warns when an endpoint is only partly in excluded namespaces, so a component split across kube-system and another namespace shows up before it becomes a puzzle.
