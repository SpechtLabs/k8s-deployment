# Catalog annotations

The annotations Backstage's cilium plugin reads ([`annotations.ts`](https://github.com/SpechtLabs/backstage/blob/main/plugins/cilium-common/src/annotations.ts), [`graph.ts`](https://github.com/SpechtLabs/backstage/blob/main/plugins/cilium-backend/src/graph.ts)). All values are comma-separated lists; spaces around the commas don't matter.

## Where the pods are

On a Component or Resource that `dependsOn` `resource:specht-labs`. Without any of these it has no pods as far as the policy is concerned, and isn't an endpoint.

| Annotation | Value | Says |
|---|---|---|
| `backstage.io/kubernetes-namespace` | one namespace | its pods' namespace (the Kubernetes tab's annotation) |
| `backstage.io/kubernetes-label-selector` | a label selector | which pods in it are its own (the Kubernetes tab's annotation) |
| `specht-labs.de/cilium-namespaces` | namespaces | its pods' namespaces when there are several; replaces `kubernetes-namespace` |
| `specht-labs.de/cilium-selector` | a label selector, or `*` | its pods, when the label selector above doesn't cover them all; `*` is every pod in the namespace. Replaces `kubernetes-label-selector` for the policy only |

## Ports

| Annotation | On | Value | Says |
|---|---|---|---|
| `specht-labs.de/cilium-ports` | Component, Resource, API | ports | where it's reached, in the pod after Service translation. An API's ports win over its provider's. Without them, flows to it are allowed on every port (and the policy warns) |
| `specht-labs.de/cilium-metrics-ports` | Component, Resource | ports | where the policy's metrics scraper (`component:grafana-k8s-monitoring`) reaches its pods |

Port syntax: `tcp:443`, `udp:53`, `sctp:...`, a range `tcp:6800-7479`, a bare `443` for any protocol, `udp:*` for every port of one protocol (rendered as Cilium's `port: "0"`), `*` for every port.

## Peers

| Annotation | On | Value | Says |
|---|---|---|---|
| `specht-labs.de/cilium-allow` | Component, Resource, or an API its providers run | `entity:...`, `cidr:...`, catalog refs | who else reaches it, on its `cilium-ports` |
| `specht-labs.de/cilium-dst` | an API, or a Component or Resource outside the cluster | `fqdn:...`, `cidr:...`, `entity:...`, or `none` | where it's reached outside the cluster. `none`: not over the network at all (a DNS zone, managed through its provider's API) |

Peer syntax:

| Peer | Means |
|---|---|
| `entity:<name>` | a Cilium entity: `world`, `cluster`, `host`, `remote-node`, `kube-apiserver`, `ingress`, `health`, `init`, `unmanaged`, `all`, `world-ipv4`, `world-ipv6` ([which ones matter here](../explanation/cilium-identities.md)) |
| `cidr:<cidr>` | addresses, IPv4 or IPv6 |
| `fqdn:<name>` | a DNS name, or `*.` plus a name. Destinations only |
| `<kind>:<name>` | a catalog entity: a Component's or Resource's pods, an API's providers' pods |
| `*` | every endpoint of the policy (rule entities only) |

### FQDN patterns {#fqdn-patterns}

`fqdn:api.github.com` renders as `toFQDNs: matchName`; anything with `*` as `matchPattern`. In a pattern, `*` matches one DNS label: `fqdn:*.c.lencr.org` matches `yr2.c.lencr.org` but neither `c.lencr.org` nor `a.yr2.c.lencr.org`. That's why the object storage buckets list both the endpoint and its subdomains (`fqdn:hel1.your-objectstorage.com, fqdn:*.hel1.your-objectstorage.com`).

`toFQDNs` only works for names the pod resolved through Cilium's DNS proxy, which the default deny's DNS rule puts in the path. Pods in `kube-system` aren't under the default deny; a kube-system endpoint with an `fqdn:` destination gets the DNS rule added to its own policy.

## Where they're set today

Endpoints that need more than namespace and label selector:

| Entity | Annotation | Value | File |
|---|---|---|---|
| `component:cluster-api-operator` | `cilium-namespaces` | `capi-operator-system, capi-system, capi-kubeadm-bootstrap-system, capi-kubeadm-control-plane-system, caph-system` | `apps/cluster-api-operator/...` |
| `component:grafana-operator` | `cilium-selector` | `*` | `apps/grafana-operator/...` |
| `component:tailscale` | `cilium-selector` | `*` | `apps/tailscale/...` |

Ports and peers on endpoints (all in `apps/<app>/cluster/specht-labs/catalog-info.yaml`):

| Entity | `cilium-ports` | `cilium-allow` | `cilium-metrics-ports` |
|---|---|---|---|
| `component:argocd` | tcp:8080 | | tcp:5558, 8080, 8082, 8083, 8084 |
| `component:backstage` | tcp:7007 | | tcp:9464 |
| `resource:backstage-db` | tcp:5432 | | tcp:9187 |
| `component:bogen-web` | tcp:8080 | | |
| `component:cert-checker` | | | tcp:8080 |
| `component:cert-manager` | tcp:10250 (webhook) | entity:kube-apiserver, entity:remote-node | tcp:9402 |
| `component:cilium` | | | tcp:9966 |
| `component:cloudnative-pg` | tcp:9443 (webhook) | entity:kube-apiserver, entity:remote-node | |
| `component:cluster-api-operator` | tcp:9443 (webhooks) | entity:kube-apiserver, entity:remote-node | |
| `component:envoy-gateway` | tcp:9443 (webhook) | entity:kube-apiserver, entity:remote-node | tcp:19001 |
| `resource:shared-gateway` | tcp:10080, 10443, 10022 | entity:world, entity:remote-node | |
| `resource:tailnet-gateway` | tcp:10080, 10443 | component:tailscale | |
| `component:external-dns` | | | tcp:7979 |
| `component:gibson` | tcp:2222 | | |
| `component:hcloud-exporter` | | | tcp:9501 |
| `component:loki` | tcp:8080 | | tcp:3100, 8080 |
| `component:metrics-server` | | | tcp:10250 |
| `component:mimir` | tcp:8080 | | |
| `component:pyroscope` | tcp:4040 | | tcp:4040 |
| `component:static-pages` | tcp:8080, 8081 | | tcp:8081 |
| `component:tailscale` | udp:* (any UDP port) | entity:world (peers' direct WireGuard connections) | |
| `component:tempo` | tcp:8080, 4317, 4318 | | tcp:3200 |
| `component:tka` | | | tcp:8080 |
| `component:tunnel-hornberg` | tcp:8080 | | |

APIs provided on the cluster set their own `cilium-ports` where they differ from the provider's: `api:alloy-otlp` (tcp:4317, 4318) and `api:opencost-api` (tcp:9003) on grafana-k8s-monitoring, the Loki, Mimir, Tempo and Pyroscope push and query APIs, and Argo CD's.

Destinations outside the cluster (`cilium-dst`):

| Entity | `cilium-dst` | Ports | File |
|---|---|---|---|
| `api:specht-labs-kubernetes-api` | entity:kube-apiserver, cidr:91.98.221.216/32 | tcp:6443, 443 | `apps/cluster-api/cluster/specht-labs/catalog-info.yaml` |
| `api:hetzner-cloud-api` | fqdn:api.hetzner.cloud | tcp:443 | `catalog/external.yaml` |
| `api:cloudflare-api` | fqdn:api.cloudflare.com | tcp:443 | same |
| `api:tailscale-api` | fqdn:api.tailscale.com | tcp:443 | same |
| `component:grafana-cloud` | fqdn:*.grafana.net | tcp:443, 22 (PDC's SSH tunnel) | same |
| `api:grafana-http-api` | fqdn:spechtlabs.grafana.net | tcp:443 | same |
| `api:letsencrypt-acme` | fqdn:acme-v02.api.letsencrypt.org | tcp:443 | same |
| `component:github` | fqdn:github.com, api.github.com, *.githubusercontent.com | tcp:443 | same |
| `api:helm-chart-repositories` | the hosts of every `helmCharts` repo (ten names) | tcp:443 | same |
| `resource:specht-labs.de` | none | | `apps/external-dns/...` |
| `resource:specht-labs-backstage-db` (bucket) | fqdn:fsn1.your-objectstorage.com, *.fsn1... | tcp:443 | `apps/backstage/...` |
| the Loki, Mimir, Tempo, Pyroscope buckets | fqdn:hel1.your-objectstorage.com, *.hel1... | tcp:443 | `apps/<app>/...` |
| `resource:cedi-testing` (static pages' B2 bucket) | four B2 and CDN names | tcp:443 | `apps/static-pages/...` |
| `api:tsidp-oidc` | fqdn:idp.sphinx-map.ts.net (through Funnel) | tcp:443 | homelab `modules/tsidp/catalog-info.yaml` |
| `resource:tailnet` | entity:world (every port: WireGuard, DERP) | | homelab `tailscale/catalog-info.yaml` |

Find them all with `git grep -n 'specht-labs.de/cilium'` in k8s-deployment and homelab.
