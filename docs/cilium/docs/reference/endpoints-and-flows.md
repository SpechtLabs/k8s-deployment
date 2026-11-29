# Endpoints and their flows

Every endpoint of each cluster's network policy, with what reaches it and what it reaches. Generated with `yarn cilium:render --json` from the catalog on 2026-11-29:

- [`cilium:specht-labs`](#specht-labs): 28 endpoints (24 under the default deny), 188 flows, 30 rendered policies, no problems.
- [`cilium:labk3s`](#labk3s): 7 endpoints (6 under the default deny), 48 flows, 9 rendered policies, no problems.

The live view is the **Endpoints** and **Flows** tabs of the Backstage [Network policy page](https://backstage.k8s.specht-labs.de/cilium); regenerate this page with [Check a policy change locally](../how-to/check-a-policy-change-locally.md).

Every endpoint's own pods also reach each other (`within`, on every port); the tables leave that out. `*` in Ports means every port. Endpoints marked *open* are in `kube-system`, outside the default deny: their policy only adds allows, and their flows matter on the other end.

## specht-labs {#specht-labs}

`cilium:specht-labs`, for `resource:specht-labs`: 28 endpoints (24 under the default deny), 188 flows, 30 rendered policies, no problems.

| Endpoint | Pods (namespace/selector) | Policy | In | Out | Metrics ports |
|---|---|---|---:|---:|---|
| [`component:argocd`](#componentargocd) | `argocd/app.kubernetes.io/part-of=argocd` | `allow-component-argocd` | 3 | 17 | tcp:5558, tcp:8080, tcp:8082, tcp:8083, tcp:8084 |
| [`component:backstage`](#componentbackstage) | `backstage/app.kubernetes.io/name=backstage` | `allow-component-backstage` | 2 | 13 | tcp:9464 |
| [`component:bogen-web`](#componentbogen-web) | `bogen-web/app.kubernetes.io/name=bogen-web` | `allow-component-bogen-web` | 1 | 0 | - |
| [`component:cert-checker`](#componentcert-checker) | `cert-checker/app.kubernetes.io/instance=cert-checker` | `allow-component-cert-checker` | 1 | 18 | tcp:8080 |
| [`component:cert-manager`](#componentcert-manager) | `cert-manager/app.kubernetes.io/instance=cert-manager` | `allow-component-cert-manager` | 3 | 5 | tcp:9402 |
| [`component:cilium`](#componentcilium) (open) | `kube-system/app.kubernetes.io/part-of=cilium` | `allow-component-cilium` | 1 | 2 | tcp:9966 |
| [`component:cloudnative-pg`](#componentcloudnative-pg) | `cnpg-system/app.kubernetes.io/name in (cloudnative-pg,plugin-barman-cloud)` | `allow-component-cloudnative-pg` | 2 | 3 | - |
| [`component:cluster-api-operator`](#componentcluster-api-operator) | `{capi-operator-system,capi-system,capi-kubeadm-bootstrap-system,capi-kubeadm-control-plane-system,caph-system}/control-plane in (controller-manager,caph-controller-manager)` | `allow-component-cluster-api-operator` | 2 | 6 | - |
| [`component:envoy-gateway`](#componentenvoy-gateway) | `envoy-gateway-system/app.kubernetes.io/name in (gateway-helm,envoy)` | `allow-component-envoy-gateway` | 3 | 2 | tcp:19001 |
| [`component:external-dns`](#componentexternal-dns) | `external-dns/app.kubernetes.io/instance=external-dns` | `allow-component-external-dns` | 1 | 3 | tcp:7979 |
| [`component:gibson`](#componentgibson) | `gibson/app.kubernetes.io/name=gibson` | `allow-component-gibson` | 1 | 0 | - |
| [`component:grafana-k8s-monitoring`](#componentgrafana-k8s-monitoring) | `monitoring/app.kubernetes.io/instance!=hcloud-exporter` | `allow-component-grafana-k8s-monitoring` | 5 | 28 | - |
| [`component:grafana-operator`](#componentgrafana-operator) | `grafana-operator/*` | `allow-component-grafana-operator` | 0 | 3 | - |
| [`component:hcloud-ccm`](#componenthcloud-ccm) (open) | `kube-system/app.kubernetes.io/instance=hcloud-ccm` | `allow-component-hcloud-ccm` | 0 | 3 | - |
| [`component:hcloud-csi`](#componenthcloud-csi) (open) | `kube-system/app in (hcloud-csi,hcloud-csi-controller)` | `allow-component-hcloud-csi` | 0 | 3 | - |
| [`component:hcloud-exporter`](#componenthcloud-exporter) | `monitoring/app.kubernetes.io/instance=hcloud-exporter` | `allow-component-hcloud-exporter` | 1 | 1 | tcp:9501 |
| [`component:loki`](#componentloki) | `lgtm/app.kubernetes.io/instance=loki` | `allow-component-loki` | 4 | 2 | tcp:3100, tcp:8080 |
| [`component:metrics-server`](#componentmetrics-server) (open) | `kube-system/app.kubernetes.io/instance=metrics-server` | `allow-component-metrics-server` | 1 | 2 | tcp:10250 |
| [`component:mimir`](#componentmimir) | `lgtm/app.kubernetes.io/instance=mimir` | `allow-component-mimir` | 4 | 2 | - |
| [`component:pyroscope`](#componentpyroscope) | `lgtm/app.kubernetes.io/instance=pyroscope` | `allow-component-pyroscope` | 4 | 4 | tcp:4040 |
| [`component:static-pages`](#componentstatic-pages) | `static-pages/app.kubernetes.io/instance=static-pages` | `allow-component-static-pages` | 2 | 5 | tcp:8081 |
| [`component:tailscale`](#componenttailscale) | `tailscale/*` | `allow-component-tailscale` | 1 | 5 | - |
| [`component:tempo`](#componenttempo) | `lgtm/app.kubernetes.io/instance=tempo` | `allow-component-tempo` | 4 | 3 | tcp:3200 |
| [`component:tka`](#componenttka) | `tka-system/app.kubernetes.io/instance=tka` | `allow-component-tka` | 1 | 3 | tcp:8080 |
| [`component:tunnel-hornberg`](#componenttunnel-hornberg) | `tunnel-hornberg/app.kubernetes.io/name=tunnel-hornberg` | `allow-component-tunnel-hornberg` | 1 | 0 | - |
| [`resource:backstage-db`](#resourcebackstage-db) | `backstage/cnpg.io/cluster=backstage-db` | `allow-resource-backstage-db` | 3 | 4 | tcp:9187 |
| [`resource:shared-gateway`](#resourceshared-gateway) | `envoy-gateway-system/gateway.networking.k8s.io/gateway-name=shared` | `allow-resource-shared-gateway` | 2 | 4 | - |
| [`resource:tailnet-gateway`](#resourcetailnet-gateway) | `envoy-gateway-system/gateway.networking.k8s.io/gateway-name=tailnet` | `allow-resource-tailnet-gateway` | 1 | 6 | - |

### component:argocd {#componentargocd}

Argo CD. Pods: `argocd/app.kubernetes.io/part-of=argocd`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `resource:tailnet-gateway` | tcp:8080 | `component:argocd` is exposed through `resource:tailnet-gateway` |
| in, from | `component:backstage` | tcp:8080 | `component:backstage` consumes `api:argocd-api` |
| in, from | `component:grafana-k8s-monitoring` | tcp:5558, tcp:8080, tcp:8082, tcp:8083, tcp:8084 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `fqdn:idp.sphinx-map.ts.net` | tcp:443 | `component:argocd` consumes `api:tsidp-oidc` |
| out, to | `component:grafana-k8s-monitoring` | tcp:4317, tcp:4318 | `component:argocd` consumes `api:alloy-otlp` |
| out, to | `fqdn:*.github.io` | tcp:443 | `component:argocd` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:charts.jetstack.io` | tcp:443 | `component:argocd` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:charts.hetzner.cloud` | tcp:443 | `component:argocd` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:charts.specht-labs.de` | tcp:443 | `component:argocd` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:helm.cilium.io` | tcp:443 | `component:argocd` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:pkgs.tailscale.com` | tcp:443 | `component:argocd` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:registry-1.docker.io` | tcp:443 | `component:argocd` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:auth.docker.io` | tcp:443 | `component:argocd` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:production.cloudflare.docker.com` | tcp:443 | `component:argocd` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:*.githubusercontent.com` | tcp:443 | `component:argocd` consumes `api:helm-chart-repositories` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:argocd` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:argocd` consumes `api:specht-labs-kubernetes-api` |
| out, to | `fqdn:github.com` | tcp:443 | `component:argocd` depends on `component:github` |
| out, to | `fqdn:api.github.com` | tcp:443 | `component:argocd` depends on `component:github` |
| out, to | `fqdn:*.githubusercontent.com` | tcp:443 | `component:argocd` depends on `component:github` |

### component:backstage {#componentbackstage}

Backstage. Pods: `backstage/app.kubernetes.io/name=backstage`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `resource:tailnet-gateway` | tcp:7007 | `component:backstage` is exposed through `resource:tailnet-gateway` |
| in, from | `component:grafana-k8s-monitoring` | tcp:9464 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:argocd` | tcp:8080 | `component:backstage` consumes `api:argocd-api` |
| out, to | `fqdn:idp.sphinx-map.ts.net` | tcp:443 | `component:backstage` consumes `api:tsidp-oidc` |
| out, to | tailnet `svc:labk3s-argocd-api` (egress proxy) | tcp:443 | `component:backstage` consumes `api:argocd-labk3s-api` |
| out, to | `component:grafana-k8s-monitoring` | tcp:9003 | `component:backstage` consumes `api:opencost-api` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:backstage` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:backstage` consumes `api:specht-labs-kubernetes-api` |
| out, to | `resource:backstage-db` | tcp:5432 | `component:backstage` depends on `resource:backstage-db` |
| out, to | `fqdn:github.com` | tcp:443 | `component:backstage` depends on `component:github` |
| out, to | `fqdn:api.github.com` | tcp:443 | `component:backstage` depends on `component:github` |
| out, to | `fqdn:*.githubusercontent.com` | tcp:443 | `component:backstage` depends on `component:github` |
| out, to | `fqdn:*.grafana.net` | tcp:443, tcp:22 | `component:backstage` depends on `component:grafana-cloud` |
| out, to | `fqdn:docs.hetzner.cloud` | tcp:443 | rule `cilium:backstage-api-definitions` |
| out, to | `fqdn:api.tailscale.com` | tcp:443 | rule `cilium:backstage-api-definitions` |

### component:bogen-web {#componentbogen-web}

bogen-web. Pods: `bogen-web/app.kubernetes.io/name=bogen-web`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `resource:shared-gateway` | tcp:8080 | `component:bogen-web` is exposed through `resource:shared-gateway` |

### component:cert-checker {#componentcert-checker}

cert-checker. Pods: `cert-checker/app.kubernetes.io/instance=cert-checker`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring` | tcp:8080 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `fqdn:cedi.dev` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:metallglanz.com` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:argocd.specht-labs.de` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:cert-checker.cedi.dev` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:grafana.specht-labs.de` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:cedric-kienzler.de` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:goldschmiede-metallglanz.de` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:short.cedi.dev` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:ccl.pw` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:dash.ccl.pw` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:kienzler.io` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:hass.elbschloss.xyz` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:nas.elbschloss.xyz` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:stream.elbschloss.xyz` | tcp:443 | rule `cilium:cert-checker-probes` |
| out, to | `fqdn:*.c.lencr.org` | tcp:80 | rule `cilium:cert-checker-revocation` |
| out, to | `fqdn:*.i.lencr.org` | tcp:80 | rule `cilium:cert-checker-revocation` |
| out, to | `fqdn:c.pki.goog` | tcp:80 | rule `cilium:cert-checker-revocation` |
| out, to | `fqdn:i.pki.goog` | tcp:80 | rule `cilium:cert-checker-revocation` |

### component:cert-manager {#componentcert-manager}

cert-manager (specht-labs). Pods: `cert-manager/app.kubernetes.io/instance=cert-manager`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `entity:kube-apiserver` | tcp:10250 | `cilium-allow` on `component:cert-manager` |
| in, from | `entity:remote-node` | tcp:10250 | `cilium-allow` on `component:cert-manager` |
| in, from | `component:grafana-k8s-monitoring` | tcp:9402 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `fqdn:acme-v02.api.letsencrypt.org` | tcp:443 | `component:cert-manager` consumes `api:letsencrypt-acme` |
| out, to | `fqdn:api.cloudflare.com` | tcp:443 | `component:cert-manager` consumes `api:cloudflare-api` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:cert-manager` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:cert-manager` consumes `api:specht-labs-kubernetes-api` |
| out, to | `fqdn:*.ns.cloudflare.com` | udp:53, tcp:53 | rule `cilium:cert-manager-propagation-check` |

### component:cilium {#componentcilium}

Cilium. Pods: `kube-system/app.kubernetes.io/part-of=cilium`. In kube-system: left out of the default deny.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring` | tcp:9966 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:cilium` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:cilium` consumes `api:specht-labs-kubernetes-api` |

### component:cloudnative-pg {#componentcloudnative-pg}

CloudNativePG. Pods: `cnpg-system/app.kubernetes.io/name in (cloudnative-pg,plugin-barman-cloud)`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `entity:kube-apiserver` | tcp:9443 | `cilium-allow` on `component:cloudnative-pg` |
| in, from | `entity:remote-node` | tcp:9443 | `cilium-allow` on `component:cloudnative-pg` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:cloudnative-pg` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:cloudnative-pg` consumes `api:specht-labs-kubernetes-api` |
| out, to | `resource:backstage-db` | tcp:8000 | rule `cilium:cnpg-instances` |

### component:cluster-api-operator {#componentcluster-api-operator}

Cluster API Operator. Pods: `{capi-operator-system,capi-system,capi-kubeadm-bootstrap-system,capi-kubeadm-control-plane-system,caph-system}/control-plane in (controller-manager,caph-controller-manager)`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `entity:kube-apiserver` | tcp:9443 | `cilium-allow` on `component:cluster-api-operator` |
| in, from | `entity:remote-node` | tcp:9443 | `cilium-allow` on `component:cluster-api-operator` |
| out, to | `fqdn:api.hetzner.cloud` | tcp:443 | `component:cluster-api-operator` consumes `api:hetzner-cloud-api` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:cluster-api-operator` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:cluster-api-operator` consumes `api:specht-labs-kubernetes-api` |
| out, to | `fqdn:github.com` | tcp:443 | `component:cluster-api-operator` depends on `component:github` |
| out, to | `fqdn:api.github.com` | tcp:443 | `component:cluster-api-operator` depends on `component:github` |
| out, to | `fqdn:*.githubusercontent.com` | tcp:443 | `component:cluster-api-operator` depends on `component:github` |

### component:envoy-gateway {#componentenvoy-gateway}

Envoy Gateway. Pods: `envoy-gateway-system/app.kubernetes.io/name in (gateway-helm,envoy)`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `entity:kube-apiserver` | tcp:9443 | `cilium-allow` on `component:envoy-gateway` |
| in, from | `entity:remote-node` | tcp:9443 | `cilium-allow` on `component:envoy-gateway` |
| in, from | `component:grafana-k8s-monitoring` | tcp:19001 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:envoy-gateway` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:envoy-gateway` consumes `api:specht-labs-kubernetes-api` |

### component:external-dns {#componentexternal-dns}

external-dns. Pods: `external-dns/app.kubernetes.io/instance=external-dns`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring` | tcp:7979 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `fqdn:api.cloudflare.com` | tcp:443 | `component:external-dns` consumes `api:cloudflare-api` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:external-dns` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:external-dns` consumes `api:specht-labs-kubernetes-api` |

### component:gibson {#componentgibson}

gibson. Pods: `gibson/app.kubernetes.io/name=gibson`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `resource:shared-gateway` | tcp:2222 | `component:gibson` is exposed through `resource:shared-gateway` |

### component:grafana-k8s-monitoring {#componentgrafana-k8s-monitoring}

Grafana k8s-monitoring (specht-labs). Pods: `monitoring/app.kubernetes.io/instance!=hcloud-exporter`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:argocd` | tcp:4317, tcp:4318 | `component:argocd` consumes `api:alloy-otlp` |
| in, from | `component:backstage` | tcp:9003 | `component:backstage` consumes `api:opencost-api` |
| in, from | `component:static-pages` | tcp:4317, tcp:4318 | `component:static-pages` consumes `api:alloy-otlp` |
| in, from | `entity:host` | tcp:50055, tcp:4317, tcp:4318 | rule `cilium:beyla-nodes` |
| in, from | `entity:remote-node` | tcp:50055, tcp:4317, tcp:4318 | rule `cilium:beyla-nodes` |
| out, to | `component:mimir` | tcp:8080 | `component:grafana-k8s-monitoring` consumes `api:mimir-remote-write` |
| out, to | `component:loki` | tcp:8080 | `component:grafana-k8s-monitoring` consumes `api:loki-push` |
| out, to | `component:tempo` | tcp:4317, tcp:4318 | `component:grafana-k8s-monitoring` consumes `api:tempo-otlp` |
| out, to | `component:pyroscope` | tcp:4040 | `component:grafana-k8s-monitoring` consumes `api:pyroscope-push` |
| out, to | `component:mimir` | tcp:8080 | `component:grafana-k8s-monitoring` consumes `api:mimir-query` |
| out, to | `component:loki` | tcp:8080 | `component:grafana-k8s-monitoring` consumes `api:loki-query` |
| out, to | `component:tempo` | tcp:3200 | `component:grafana-k8s-monitoring` consumes `api:tempo-query` |
| out, to | `component:pyroscope` | tcp:4040 | `component:grafana-k8s-monitoring` consumes `api:pyroscope-query` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:grafana-k8s-monitoring` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:grafana-k8s-monitoring` consumes `api:specht-labs-kubernetes-api` |
| out, to | `fqdn:*.grafana.net` | tcp:443, tcp:22 | `component:grafana-k8s-monitoring` depends on `component:grafana-cloud` |
| out, to | `component:argocd` | tcp:5558, tcp:8080, tcp:8082, tcp:8083, tcp:8084 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:backstage` | tcp:9464 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `resource:backstage-db` | tcp:9187 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:cert-checker` | tcp:8080 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:cert-manager` | tcp:9402 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:cilium` | tcp:9966 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:envoy-gateway` | tcp:19001 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:external-dns` | tcp:7979 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:hcloud-exporter` | tcp:9501 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:loki` | tcp:3100, tcp:8080 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:metrics-server` | tcp:10250 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:pyroscope` | tcp:4040 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:static-pages` | tcp:8081 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:tempo` | tcp:3200 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:tka` | tcp:8080 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `entity:host` | * | rule `cilium:scrape-nodes` |
| out, to | `entity:remote-node` | * | rule `cilium:scrape-nodes` |

### component:grafana-operator {#componentgrafana-operator}

grafana-operator. Pods: `grafana-operator/*`.

| | Peer | Ports | Because |
|---|---|---|---|
| out, to | `fqdn:spechtlabs.grafana.net` | tcp:443 | `component:grafana-operator` consumes `api:grafana-http-api` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:grafana-operator` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:grafana-operator` consumes `api:specht-labs-kubernetes-api` |

### component:hcloud-ccm {#componenthcloud-ccm}

Hetzner Cloud controller manager. Pods: `kube-system/app.kubernetes.io/instance=hcloud-ccm`. In kube-system: left out of the default deny.

| | Peer | Ports | Because |
|---|---|---|---|
| out, to | `fqdn:api.hetzner.cloud` | tcp:443 | `component:hcloud-ccm` consumes `api:hetzner-cloud-api` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:hcloud-ccm` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:hcloud-ccm` consumes `api:specht-labs-kubernetes-api` |

### component:hcloud-csi {#componenthcloud-csi}

Hetzner Cloud CSI driver. Pods: `kube-system/app in (hcloud-csi,hcloud-csi-controller)`. In kube-system: left out of the default deny.

| | Peer | Ports | Because |
|---|---|---|---|
| out, to | `fqdn:api.hetzner.cloud` | tcp:443 | `component:hcloud-csi` consumes `api:hetzner-cloud-api` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:hcloud-csi` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:hcloud-csi` consumes `api:specht-labs-kubernetes-api` |

### component:hcloud-exporter {#componenthcloud-exporter}

hcloud-exporter. Pods: `monitoring/app.kubernetes.io/instance=hcloud-exporter`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring` | tcp:9501 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `fqdn:api.hetzner.cloud` | tcp:443 | `component:hcloud-exporter` consumes `api:hetzner-cloud-api` |

### component:loki {#componentloki}

Grafana Loki. Pods: `lgtm/app.kubernetes.io/instance=loki`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring` | tcp:8080 | `component:grafana-k8s-monitoring` consumes `api:loki-push` |
| in, from | `component:grafana-k8s-monitoring` | tcp:8080 | `component:grafana-k8s-monitoring` consumes `api:loki-query` |
| in, from | `resource:tailnet-gateway` | tcp:8080 | `component:loki` is exposed through `resource:tailnet-gateway` |
| in, from | `component:grafana-k8s-monitoring` | tcp:3100, tcp:8080 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `fqdn:hel1.your-objectstorage.com` | tcp:443 | `component:loki` depends on `resource:specht-labs-loki-chunks` |
| out, to | `fqdn:*.hel1.your-objectstorage.com` | tcp:443 | `component:loki` depends on `resource:specht-labs-loki-chunks` |

### component:metrics-server {#componentmetrics-server}

metrics-server. Pods: `kube-system/app.kubernetes.io/instance=metrics-server`. In kube-system: left out of the default deny.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring` | tcp:10250 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:metrics-server` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:metrics-server` consumes `api:specht-labs-kubernetes-api` |

### component:mimir {#componentmimir}

Grafana Mimir. Pods: `lgtm/app.kubernetes.io/instance=mimir`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring` | tcp:8080 | `component:grafana-k8s-monitoring` consumes `api:mimir-remote-write` |
| in, from | `component:grafana-k8s-monitoring` | tcp:8080 | `component:grafana-k8s-monitoring` consumes `api:mimir-query` |
| in, from | `resource:tailnet-gateway` | tcp:8080 | `component:mimir` is exposed through `resource:tailnet-gateway` |
| in, from | `component:tempo` | tcp:8080 | `component:tempo` consumes `api:mimir-remote-write` |
| out, to | `fqdn:hel1.your-objectstorage.com` | tcp:443 | `component:mimir` depends on `resource:specht-labs-mimir-blocks` |
| out, to | `fqdn:*.hel1.your-objectstorage.com` | tcp:443 | `component:mimir` depends on `resource:specht-labs-mimir-blocks` |

### component:pyroscope {#componentpyroscope}

Grafana Pyroscope. Pods: `lgtm/app.kubernetes.io/instance=pyroscope`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring` | tcp:4040 | `component:grafana-k8s-monitoring` consumes `api:pyroscope-push` |
| in, from | `component:grafana-k8s-monitoring` | tcp:4040 | `component:grafana-k8s-monitoring` consumes `api:pyroscope-query` |
| in, from | `resource:tailnet-gateway` | tcp:4040 | `component:pyroscope` is exposed through `resource:tailnet-gateway` |
| in, from | `component:grafana-k8s-monitoring` | tcp:4040 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:pyroscope` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:pyroscope` consumes `api:specht-labs-kubernetes-api` |
| out, to | `fqdn:hel1.your-objectstorage.com` | tcp:443 | `component:pyroscope` depends on `resource:specht-labs-pyroscope` |
| out, to | `fqdn:*.hel1.your-objectstorage.com` | tcp:443 | `component:pyroscope` depends on `resource:specht-labs-pyroscope` |

### component:static-pages {#componentstatic-pages}

StaticPages. Pods: `static-pages/app.kubernetes.io/instance=static-pages`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `resource:shared-gateway` | tcp:8080, tcp:8081 | `component:static-pages` is exposed through `resource:shared-gateway` |
| in, from | `component:grafana-k8s-monitoring` | tcp:8081 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:grafana-k8s-monitoring` | tcp:4317, tcp:4318 | `component:static-pages` consumes `api:alloy-otlp` |
| out, to | `fqdn:s3.eu-central-003.backblazeb2.com` | tcp:443 | `component:static-pages` depends on `resource:cedi-testing` |
| out, to | `fqdn:*.s3.eu-central-003.backblazeb2.com` | tcp:443 | `component:static-pages` depends on `resource:cedi-testing` |
| out, to | `fqdn:cdn.specht-labs.de` | tcp:443 | `component:static-pages` depends on `resource:cedi-testing` |
| out, to | `fqdn:f003.backblazeb2.com` | tcp:443 | `component:static-pages` depends on `resource:cedi-testing` |

### component:tailscale {#componenttailscale}

Tailscale operator (specht-labs). Pods: `tailscale/*`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `entity:world` | udp:* | `cilium-allow` on `component:tailscale` |
| out, to | `resource:tailnet-gateway` | tcp:10080, tcp:10443 | `cilium-allow` on `resource:tailnet-gateway` |
| out, to | `fqdn:api.tailscale.com` | tcp:443 | `component:tailscale` consumes `api:tailscale-api` |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:tailscale` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:tailscale` consumes `api:specht-labs-kubernetes-api` |
| out, to | `entity:world` | * | `component:tailscale` depends on `resource:tailnet` |

### component:tempo {#componenttempo}

Grafana Tempo. Pods: `lgtm/app.kubernetes.io/instance=tempo`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring` | tcp:4317, tcp:4318 | `component:grafana-k8s-monitoring` consumes `api:tempo-otlp` |
| in, from | `component:grafana-k8s-monitoring` | tcp:3200 | `component:grafana-k8s-monitoring` consumes `api:tempo-query` |
| in, from | `resource:tailnet-gateway` | tcp:8080, tcp:4317, tcp:4318 | `component:tempo` is exposed through `resource:tailnet-gateway` |
| in, from | `component:grafana-k8s-monitoring` | tcp:3200 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:mimir` | tcp:8080 | `component:tempo` consumes `api:mimir-remote-write` |
| out, to | `fqdn:hel1.your-objectstorage.com` | tcp:443 | `component:tempo` depends on `resource:specht-labs-tempo-traces` |
| out, to | `fqdn:*.hel1.your-objectstorage.com` | tcp:443 | `component:tempo` depends on `resource:specht-labs-tempo-traces` |

### component:tka {#componenttka}

TKA (specht-labs). Pods: `tka-system/app.kubernetes.io/instance=tka`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring` | tcp:8080 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `entity:kube-apiserver` | tcp:6443, tcp:443 | `component:tka` consumes `api:specht-labs-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443, tcp:443 | `component:tka` consumes `api:specht-labs-kubernetes-api` |
| out, to | `entity:world` | * | `component:tka` depends on `resource:tailnet` |

### component:tunnel-hornberg {#componenttunnel-hornberg}

tunnel-hornberg. Pods: `tunnel-hornberg/app.kubernetes.io/name=tunnel-hornberg`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `resource:shared-gateway` | tcp:8080 | `component:tunnel-hornberg` is exposed through `resource:shared-gateway` |

### resource:backstage-db {#resourcebackstage-db}

Backstage database. Pods: `backstage/cnpg.io/cluster=backstage-db`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:backstage` | tcp:5432 | `component:backstage` depends on `resource:backstage-db` |
| in, from | `component:grafana-k8s-monitoring` | tcp:9187 | metrics scrape (`cilium-metrics-ports`) |
| in, from | `component:cloudnative-pg` | tcp:8000 | rule `cilium:cnpg-instances` |
| out, to | `fqdn:fsn1.your-objectstorage.com` | tcp:443 | `resource:backstage-db` depends on `resource:specht-labs-backstage-db` |
| out, to | `fqdn:*.fsn1.your-objectstorage.com` | tcp:443 | `resource:backstage-db` depends on `resource:specht-labs-backstage-db` |
| out, to | `entity:kube-apiserver` | tcp:6443 | rule `cilium:cnpg-instances-kubernetes-api` |
| out, to | `cidr:91.98.221.216/32` | tcp:6443 | rule `cilium:cnpg-instances-kubernetes-api` |

### resource:shared-gateway {#resourceshared-gateway}

shared Gateway (public). Pods: `envoy-gateway-system/gateway.networking.k8s.io/gateway-name=shared`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `entity:world` | tcp:10080, tcp:10443, tcp:10022 | `cilium-allow` on `resource:shared-gateway` |
| in, from | `entity:remote-node` | tcp:10080, tcp:10443, tcp:10022 | `cilium-allow` on `resource:shared-gateway` |
| out, to | `component:bogen-web` | tcp:8080 | `component:bogen-web` is exposed through `resource:shared-gateway` |
| out, to | `component:gibson` | tcp:2222 | `component:gibson` is exposed through `resource:shared-gateway` |
| out, to | `component:static-pages` | tcp:8080, tcp:8081 | `component:static-pages` is exposed through `resource:shared-gateway` |
| out, to | `component:tunnel-hornberg` | tcp:8080 | `component:tunnel-hornberg` is exposed through `resource:shared-gateway` |

### resource:tailnet-gateway {#resourcetailnet-gateway}

tailnet Gateway. Pods: `envoy-gateway-system/gateway.networking.k8s.io/gateway-name=tailnet`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:tailscale` | tcp:10080, tcp:10443 | `cilium-allow` on `resource:tailnet-gateway` |
| out, to | `component:argocd` | tcp:8080 | `component:argocd` is exposed through `resource:tailnet-gateway` |
| out, to | `component:backstage` | tcp:7007 | `component:backstage` is exposed through `resource:tailnet-gateway` |
| out, to | `component:loki` | tcp:8080 | `component:loki` is exposed through `resource:tailnet-gateway` |
| out, to | `component:mimir` | tcp:8080 | `component:mimir` is exposed through `resource:tailnet-gateway` |
| out, to | `component:pyroscope` | tcp:4040 | `component:pyroscope` is exposed through `resource:tailnet-gateway` |
| out, to | `component:tempo` | tcp:8080, tcp:4317, tcp:4318 | `component:tempo` is exposed through `resource:tailnet-gateway` |

### Tailscale egress proxies {#tailnet-egress}

Not an endpoint: the Tailscale operator's egress proxies in `tailscale`, one policy per consumer namespace (`allow-tailnet-egress-<namespace>`), selected by `tailscale.com/parent-resource-type=svc` and `tailscale.com/parent-resource-ns=<consumer namespace>`.

| From | Tailnet destination | Ports | Because |
|---|---|---|---|
| `component:backstage` | `svc:labk3s-argocd-api` | tcp:443 | `component:backstage` consumes `api:argocd-labk3s-api` |

## labk3s {#labk3s}

`cilium:labk3s`, for `resource:labk3s`: 7 endpoints (6 under the default deny), 48 flows, 9 rendered policies, no problems. Its cluster has no L7 proxy (`spec.l7Proxy: false`): every `fqdn:` destination is rendered as `entity:world` on the same ports, and DNS isn't proxied ([why](../explanation/labk3s-without-an-l7-proxy.md)).

| Endpoint | Pods (namespace/selector) | Policy | In | Out | Metrics ports |
|---|---|---|---:|---:|---|
| [`component:argocd-labk3s`](#labk3s-componentargocd-labk3s) | `argocd/app.kubernetes.io/part-of=argocd` | `allow-component-argocd-labk3s` | 2 | 16 | tcp:8082 |
| [`component:ceph-csi-rbd`](#labk3s-componentceph-csi-rbd) | `ceph-csi-rbd/app=ceph-csi-rbd` | `allow-component-ceph-csi-rbd` | 1 | 4 | tcp:8080, tcp:8090, tcp:8091, tcp:8093 |
| [`component:cert-manager-labk3s`](#labk3s-componentcert-manager-labk3s) | `cert-manager/app.kubernetes.io/instance=cert-manager` | `allow-component-cert-manager-labk3s` | 2 | 1 | - |
| [`component:coredns-labk3s`](#labk3s-componentcoredns-labk3s) (open) | `kube-system/k8s-app=kube-dns` | `allow-component-coredns-labk3s` | 0 | 2 | - |
| [`component:grafana-k8s-monitoring-labk3s`](#labk3s-componentgrafana-k8s-monitoring-labk3s) | `monitoring/*` | `allow-component-grafana-k8s-monitoring-labk3s` | 0 | 8 | - |
| [`component:tailscale-labk3s`](#labk3s-componenttailscale-labk3s) | `tailscale/*` | `allow-component-tailscale-labk3s` | 3 | 5 | - |
| [`component:tka-labk3s`](#labk3s-componenttka-labk3s) | `tka-system/app.kubernetes.io/instance=tka` | `allow-component-tka-labk3s` | 0 | 2 | - |

### component:argocd-labk3s {#labk3s-componentargocd-labk3s}

Argo CD (labk3s). Pods: `argocd/app.kubernetes.io/part-of=argocd`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:tailscale-labk3s` | tcp:8080 | `cilium-allow` on `component:argocd-labk3s` |
| in, from | `component:grafana-k8s-monitoring-labk3s` | tcp:8082 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `fqdn:idp.sphinx-map.ts.net`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:tsidp-oidc` |
| out, to | `fqdn:*.github.io`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:charts.jetstack.io`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:charts.hetzner.cloud`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:charts.specht-labs.de`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:helm.cilium.io`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:pkgs.tailscale.com`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:registry-1.docker.io`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:auth.docker.io`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:production.cloudflare.docker.com`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:helm-chart-repositories` |
| out, to | `fqdn:*.githubusercontent.com`, as `entity:world` | tcp:443 | `component:argocd-labk3s` consumes `api:helm-chart-repositories` |
| out, to | `entity:kube-apiserver` | tcp:6443 | `component:argocd-labk3s` consumes `api:labk3s-kubernetes-api-in-cluster` |
| out, to | `fqdn:github.com`, as `entity:world` | tcp:443 | `component:argocd-labk3s` depends on `component:github` |
| out, to | `fqdn:api.github.com`, as `entity:world` | tcp:443 | `component:argocd-labk3s` depends on `component:github` |
| out, to | `fqdn:*.githubusercontent.com`, as `entity:world` | tcp:443 | `component:argocd-labk3s` depends on `component:github` |
| out, to | `component:tailscale-labk3s` | tcp:443 | rule `cilium:labk3s-argocd-tsidp-egress` |

### component:ceph-csi-rbd {#labk3s-componentceph-csi-rbd}

Ceph CSI (RBD). Pods: `ceph-csi-rbd/app=ceph-csi-rbd`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:grafana-k8s-monitoring-labk3s` | tcp:8080, tcp:8090, tcp:8091, tcp:8093 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `cidr:100.105.212.35/32` | tcp:3300, tcp:6789, tcp:6800-7479, tcp:7481-7568 | `component:ceph-csi-rbd` consumes `api:ceph-rbd` |
| out, to | `cidr:100.107.71.68/32` | tcp:3300, tcp:6789, tcp:6800-7479, tcp:7481-7568 | `component:ceph-csi-rbd` consumes `api:ceph-rbd` |
| out, to | `cidr:100.118.224.54/32` | tcp:3300, tcp:6789, tcp:6800-7479, tcp:7481-7568 | `component:ceph-csi-rbd` consumes `api:ceph-rbd` |
| out, to | `entity:kube-apiserver` | tcp:6443 | `component:ceph-csi-rbd` consumes `api:labk3s-kubernetes-api-in-cluster` |

### component:cert-manager-labk3s {#labk3s-componentcert-manager-labk3s}

cert-manager (labk3s). Pods: `cert-manager/app.kubernetes.io/instance=cert-manager`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `entity:kube-apiserver` | tcp:10250 | `cilium-allow` on `component:cert-manager-labk3s` |
| in, from | `entity:remote-node` | tcp:10250 | `cilium-allow` on `component:cert-manager-labk3s` |
| out, to | `entity:kube-apiserver` | tcp:6443 | `component:cert-manager-labk3s` consumes `api:labk3s-kubernetes-api-in-cluster` |

### component:coredns-labk3s {#labk3s-componentcoredns-labk3s}

CoreDNS (labk3s). Pods: `kube-system/k8s-app=kube-dns`. In kube-system: left out of the default deny.

| | Peer | Ports | Because |
|---|---|---|---|
| out, to | `component:tailscale-labk3s` | udp:1053, tcp:1053 | `component:coredns-labk3s` consumes `api:tailscale-labk3s-nameserver` |
| out, to | `entity:kube-apiserver` | tcp:6443 | `component:coredns-labk3s` consumes `api:labk3s-kubernetes-api-in-cluster` |

### component:grafana-k8s-monitoring-labk3s {#labk3s-componentgrafana-k8s-monitoring-labk3s}

Grafana k8s-monitoring (labk3s). Pods: `monitoring/*`.

| | Peer | Ports | Because |
|---|---|---|---|
| out, to | tailnet `svc:lgtm` (egress proxy) | tcp:80 | `component:grafana-k8s-monitoring-labk3s` consumes `api:mimir-remote-write` |
| out, to | tailnet `svc:lgtm` (egress proxy) | tcp:80 | `component:grafana-k8s-monitoring-labk3s` consumes `api:loki-push` |
| out, to | tailnet `svc:lgtm` (egress proxy) | tcp:80 | `component:grafana-k8s-monitoring-labk3s` consumes `api:tempo-otlp` |
| out, to | `entity:kube-apiserver` | tcp:6443 | `component:grafana-k8s-monitoring-labk3s` consumes `api:labk3s-kubernetes-api-in-cluster` |
| out, to | `component:argocd-labk3s` | tcp:8082 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `component:ceph-csi-rbd` | tcp:8080, tcp:8090, tcp:8091, tcp:8093 | metrics scrape (`cilium-metrics-ports`) |
| out, to | `entity:host` | tcp:10250, tcp:8681, tcp:9962, tcp:9963, tcp:9965 | rule `cilium:labk3s-scrape-nodes` |
| out, to | `entity:remote-node` | tcp:10250, tcp:8681, tcp:9962, tcp:9963, tcp:9965 | rule `cilium:labk3s-scrape-nodes` |

### component:tailscale-labk3s {#labk3s-componenttailscale-labk3s}

Tailscale operator (labk3s). Pods: `tailscale/*`.

| | Peer | Ports | Because |
|---|---|---|---|
| in, from | `component:coredns-labk3s` | udp:1053, tcp:1053 | `component:coredns-labk3s` consumes `api:tailscale-labk3s-nameserver` |
| in, from | `entity:world` | udp:* | `cilium-allow` on `component:tailscale-labk3s` |
| in, from | `component:argocd-labk3s` | tcp:443 | rule `cilium:labk3s-argocd-tsidp-egress` |
| out, to | `component:argocd-labk3s` | tcp:8080 | `cilium-allow` on `component:argocd-labk3s` |
| out, to | `fqdn:api.tailscale.com`, as `entity:world` | tcp:443 | `component:tailscale-labk3s` consumes `api:tailscale-api` |
| out, to | `entity:kube-apiserver` | tcp:6443 | `component:tailscale-labk3s` consumes `api:labk3s-kubernetes-api-in-cluster` |
| out, to | `entity:world` | * | `component:tailscale-labk3s` depends on `resource:tailnet` |
| out, to | `entity:host` | udp:5351, udp:1900 | rule `cilium:labk3s-tailscale-portmapper` |

### component:tka-labk3s {#labk3s-componenttka-labk3s}

TKA (labk3s). Pods: `tka-system/app.kubernetes.io/instance=tka`.

| | Peer | Ports | Because |
|---|---|---|---|
| out, to | `entity:kube-apiserver` | tcp:6443 | `component:tka-labk3s` consumes `api:labk3s-kubernetes-api-in-cluster` |
| out, to | `entity:world` | * | `component:tka-labk3s` depends on `resource:tailnet` |

### Tailscale egress proxies {#labk3s-tailnet-egress}

Not an endpoint: the Tailscale operator's egress proxies in `tailscale`, one policy per consumer namespace (`allow-tailnet-egress-<namespace>`), selected by `tailscale.com/parent-resource-type=svc` and `tailscale.com/parent-resource-ns=<consumer namespace>`.

| From | Tailnet destination | Ports | Because |
|---|---|---|---|
| `component:grafana-k8s-monitoring-labk3s` | `svc:lgtm` | tcp:80 | `component:grafana-k8s-monitoring-labk3s` consumes `api:mimir-remote-write` |
| `component:grafana-k8s-monitoring-labk3s` | `svc:lgtm` | tcp:80 | `component:grafana-k8s-monitoring-labk3s` consumes `api:loki-push` |
| `component:grafana-k8s-monitoring-labk3s` | `svc:lgtm` | tcp:80 | `component:grafana-k8s-monitoring-labk3s` consumes `api:tempo-otlp` |
