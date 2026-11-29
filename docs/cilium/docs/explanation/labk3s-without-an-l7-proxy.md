# labk3s: a policy without an L7 proxy

`cilium:labk3s` is the same kind of policy as `cilium:specht-labs`, rendered by the same plugin from the same kind of catalog facts. What differs comes from the cluster underneath: Cilium on labk3s has no L7 proxy, its nodes and everything they reach live on the tailnet, and its API server is a tailnet address. This page is about what that does to the policy. Cilium's own setup there is in homelab's [labk3s docs](https://backstage.k8s.specht-labs.de/docs/default/system/labk3s/) (*Cilium as the CNI*).

## Why there is no L7 proxy

Cilium's L7 proxy is Envoy. Envoy's allocator needs a 48-bit virtual address space, and the Pi 4 kernel is built with 39 bits, so Envoy dies at start ([cilium/cilium#23640](https://github.com/cilium/cilium/issues/23640)). labk3s runs with `l7Proxy: false` and `envoy.enabled: false` in [`apps/cilium/cluster/labk3s/helm-values.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/cluster/labk3s/helm-values.yaml), and the agents report `enable-l7-proxy: false`. Without Envoy there is no DNS proxy either: the DNS proxy is part of the same L7 machinery.

The policy entity says so with `spec.l7Proxy: false`. Without it, the renderer would write `toFQDNs` rules and a DNS rule that this cluster can't enforce.

## What `l7Proxy: false` changes in the render

**`fqdn:` destinations become the world, on the same ports.** `toFQDNs` only matches addresses the DNS proxy saw a pod resolve. With no proxy, a name can't be matched at all, so the renderer writes `toEntities: [world]` with the flow's ports instead. Argo CD's flows to `api:helm-chart-repositories`, `component:github` and `api:tsidp-oidc` all become one rule, `world` on tcp:443, and the comment above it still lists each name:

```yaml
    # to entity:world
    #   component:argocd-labk3s consumes api:tsidp-oidc (idp.sphinx-map.ts.net: no L7 proxy on this cluster, so the world)
    #   component:argocd-labk3s consumes api:helm-chart-repositories (*.github.io: no L7 proxy on this cluster, so the world)
```

The catalog stays as it is on specht-labs: the same `cilium-dst: fqdn:...` annotations, read by both policies. Only the rendering differs. The cost is breadth: a pod that may reach one name on 443 may reach every address outside the cluster on 443. Where an address is stable, `cidr:` is the narrower answer, and that's what the Ceph hosts use (`api:ceph-rbd`).

**The default deny's DNS rule isn't proxied.** On specht-labs the one allow in `default-deny` is DNS to CoreDNS with `rules.dns: [{matchPattern: "*"}]`, which sends every query through the DNS proxy. On labk3s it's the same port rule without `rules`: plain UDP and TCP 53 to `k8s-app=kube-dns`. For the same reason an open endpoint (in kube-system) with `fqdn:` destinations doesn't get the extra DNS rule it would get on specht-labs.

**Hubble shows addresses, not names.** No proxy means no DNS events and no `destination_names` on flows: a GitHub fetch is `world 185.199.108.133:443`. The Hubble DNS metrics stay empty here, even with Hubble's metrics on, and a check of whether the `toFQDNs` rules cover what pods reach has nothing to check. When you read labk3s flows, a `world` destination on 443 is allowed if the source has any `fqdn:` destination on 443.

Nothing else changes. Pod selectors, entities, `cidr:`, ports, the tailnet egress policies and `enableDefaultDeny` work as on specht-labs, because they're L3/L4.

## Where the other differences come from

**The API server is a tailnet VIP.** k3s advertises `svc:labk3s` (`labk3s.sphinx-map.ts.net`), so the `kubernetes` endpoint is `100.67.145.122:6443`, a Tailscale Service address. Cilium gives the endpoints of `default/kubernetes` the `kube-apiserver` label wherever they are, so every agent has `100.67.145.122/32  reserved:kube-apiserver, reserved:world` in its ipcache (checked with `cilium-dbg ip get 100.67.145.122/32` on 2026-11-29). `entity:kube-apiserver` matches it, and `api:labk3s-kubernetes-api-in-cluster` (homelab `modules/k3s-server/catalog-info.yaml`) says `cilium-dst: entity:kube-apiserver` with no CIDR. It's a separate API from `api:labk3s-kubernetes-api`, the tailnet interface: the packets cross the tailnet from the node as `tag:k3s-node`, so the tailnet policy has nothing to grant per pod, and consuming the tailnet API would make the Tailscale plugin grant the consumer's own tag. If the VIP changes, the identity follows the endpoint; nothing in the catalog has to.

**Pods' Services are translated before policy, without kube-proxy replacement.** k3s's kube-proxy still runs, but it only handles host-network processes. Cilium translates ClusterIPs for pod traffic itself (`cilium-dbg status --verbose`: `ClusterIP: Enabled` under KubeProxyReplacement `False`), so policy sees the backend: `10.43.0.1:443` arrives as `100.67.145.122:6443`, and `nameserver.tailscale:53` as the nameserver pod's 1053. Ports in the catalog are the pods' ports, as on specht-labs.

**The nodes, Ceph and the internet are all 100.x or world.** The nodes' InternalIPs are their tailnet addresses; Cilium knows them as `host` and `remote-node`. Everything else on the tailnet is `world` to Cilium: the Ceph monitors and OSDs (hence `cidr:` per host on `api:ceph-rbd`), and a node whose agent isn't running. While clusterpi-worker3 was out of service (a dead PoE HAT, 2026-11-29) with no CiliumNode, Alloy's kubelet scrape of `100.126.248.78:10250` showed as `world`. Under enforcement that scrape would be dropped until the agent is back, and it would have failed anyway.

**Webhooks are called from the leader.** The API server is a process on clusterpi-leader, not a pod. It calls cert-manager's webhook from the leader's address, which is `remote-node` on the other nodes and `host` on the leader itself. The `kube-apiserver` identity is only the VIP. So the webhook needs `entity:kube-apiserver, entity:remote-node`, as on specht-labs, and for a different reason.

**Only tailnet nodes depend on `resource:tailnet`.** `resource:tailnet` has `cilium-dst: entity:world`: whoever depends on it reaches every address on every port, which is what a WireGuard node needs (peers, DERP and the control plane anywhere). On labk3s only the Tailscale operator's proxies (`component:tailscale-labk3s`) and TKA (`tsnet`) are such nodes. Argo CD, Alloy, php-web-hoster and the Ceph CSI driver reach the tailnet through the proxies or their node's routes, so they don't depend on `resource:tailnet`; their tailnet traffic is in `consumesApis` (`tailnet-dst`, `cilium-dst`) and in the proxies' allows.

**One egress proxy isn't in its consumer's namespace.** `tailnetEgress` lets a consumer reach the egress proxies of Services in its own namespace, which covers Alloy (`lab-lgtm-egress` in `monitoring`). Argo CD's tsidp proxy, `k3s-idp-egress`, is a Service in `tailscale`, and CoreDNS's `ts.net` forward resolves `idp.sphinx-map.ts.net` to its pod. That's the rule `cilium:labk3s-argocd-tsidp-egress`; moving the Service into `argocd` would make it a relation.

**Argo CD's own NetworkPolicies still apply.** Cilium enforces Kubernetes NetworkPolicies too, and the Argo CD chart ships ingress policies in `argocd`. Allows add up across policies, so they and `allow-component-argocd-labk3s` together decide what reaches Argo CD; neither can take away what the other allows.
