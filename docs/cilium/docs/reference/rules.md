# Rule entities

A rule is a `kind: Cilium` entity with `spec.type: rule`: one allow that the relations and annotations can't express. All of specht-labs' are in [`policy/rules.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/policy/rules.yaml).

## Fields

| Field | Required | Takes |
|---|---|---|
| `type` | yes | `rule` |
| `target` | yes | the policy: `cilium:specht-labs` |
| `owner` | yes | a Group |
| `from` | yes, at least one | catalog refs, `entity:`, `cidr:`, `*` |
| `to` | yes, at least one | catalog refs, `entity:`, `cidr:`, `fqdn:`, `*` |
| `ports` | no | ports; without them, every port |

`metadata.title` and `description` are what Backstage shows on the rule's page and on the Network policy page's **Rules** tab; write both. A catalog ref is a Component's or Resource's pods, or an API's providers' pods. One end of every pair has to be pods on the cluster: a rule from `entity:world` to `fqdn:...` is an error.

## The rules in use

As of 2026-11-29:

| Rule | From | To | Ports | Why it's a rule |
|---|---|---|---|---|
| `scrape-nodes` | `component:grafana-k8s-monitoring` | `entity:host`, `entity:remote-node` | every port | the kubelets (cAdvisor), node-exporter, Beyla and Cilium's own metrics run on the host network; there are no pods to name |
| `beyla-nodes` | `entity:host`, `entity:remote-node` | `component:grafana-k8s-monitoring` | tcp:50055, 4317, 4318 | Beyla runs on the host network, reads pod metadata from `beyla-k8s-cache` and sends to Alloy's OTLP receiver |
| `cert-checker-probes` | `component:cert-checker` | 14 public names (`fqdn:cedi.dev`, `fqdn:argocd.specht-labs.de`, ...) | tcp:443 | cert-checker opens TLS to every name in its values to read the certificate; probing isn't using an API |
| `cert-checker-revocation` | `component:cert-checker` | `fqdn:*.c.lencr.org`, `*.i.lencr.org`, `c.pki.goog`, `i.pki.goog` | tcp:80 | the CRL and issuer URLs inside the certificates it checks |
| `cert-manager-propagation-check` | `component:cert-manager` | `fqdn:*.ns.cloudflare.com` | udp:53, tcp:53 | DNS-01: cert-manager asks the zone's authoritative nameservers before it asks Let's Encrypt to validate |
| `cnpg-instances` | `component:cloudnative-pg` | `resource:backstage-db` | tcp:8000 | the operator talks to each instance manager |
| `cnpg-instances-kubernetes-api` | `resource:backstage-db` | `api:specht-labs-kubernetes-api` | tcp:6443 | the instance manager watches its Cluster object |
| `backstage-api-definitions` | `component:backstage` | `fqdn:docs.hetzner.cloud`, `fqdn:api.tailscale.com` | tcp:443 | the catalog fetches APIs' `$text` definitions from the hosts in `backend.reading.allow` |

`cnpg-instances-kubernetes-api` names an API as a destination: the renderer resolves it to the API's `cilium-dst`, so it gives two flows, to `entity:kube-apiserver` and to `cidr:91.98.221.216/32`.

The old `scrape-pods` rule (Alloy to every endpoint on every port) is gone; `specht-labs.de/cilium-metrics-ports` replaced it. A `policies.yaml` that still says `rule cilium:scrape-pods` predates that change.

### labk3s

In [`cluster/labk3s/policy/rules.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/labk3s/policy/rules.yaml), `target: cilium:labk3s`. Rule names are catalog-wide, so these start with `labk3s-`.

| Rule | From | To | Ports | Why it's a rule |
|---|---|---|---|---|
| `labk3s-scrape-nodes` | `component:grafana-k8s-monitoring-labk3s` | `entity:host`, `entity:remote-node` | tcp:10250, 8681, 9962, 9963, 9965 | the kubelets, the ceph-csi-rbd nodeplugin and Cilium's agent, operator and Hubble metrics run on the host network |
| `labk3s-tailscale-portmapper` | `component:tailscale-labk3s` | `entity:host` | udp:5351, 1900 | tailscaled in each proxy asks its default gateway, the node's `cilium_host`, for a port mapping (NAT-PMP/PCP, UPnP) |
| `labk3s-argocd-tsidp-egress` | `component:argocd-labk3s` | `component:tailscale-labk3s` | tcp:443 | Dex reaches tsidp through the `k3s-idp-egress` proxy, whose Service is in `tailscale`, not in `argocd`, so `tailnetEgress` doesn't find it |
