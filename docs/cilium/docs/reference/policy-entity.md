# The policy entity (kind Cilium)

`kind: Cilium` is a catalog kind of SpechtLabs' Backstage ([`model.ts`](https://github.com/SpechtLabs/backstage/blob/main/plugins/cilium-common/src/model.ts)), `apiVersion: specht-labs.de/v1alpha1`. There are two types: one `policy` per cluster, and any number of `rule`s that name it in `spec.target` ([Rule entities](rules.md)). Backstage accepts the kind from one location only, `apps/cilium-network-policies/cluster/*/policy/*.yaml` in this repo (`catalog.locations` in `apps/backstage/cluster/specht-labs/app-config.cluster.yaml`). Keep that directory out of the repo-root `catalog-info.yaml` Location.

The specht-labs policy is [`policy/policy.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/policy/policy.yaml), `cilium:specht-labs`:

```yaml
spec:
  type: policy
  owner: group:spechtlabs
  system: specht-labs
  cluster: resource:specht-labs
  defaultDeny:
    exclude: [kube-system]
  metrics:
    scraper: component:grafana-k8s-monitoring
  tailnetEgress:
    namespace: tailscale
    selector: tailscale.com/parent-resource-type=svc
    consumerNamespaceLabel: tailscale.com/parent-resource-ns
  publish:
    repo: SpechtLabs/k8s-deployment
    path: apps/cilium-network-policies/cluster/specht-labs/policies.yaml
    flow: pullRequest
    pullRequestBranch: backstage/cilium-network-policies
```

## Fields of a policy

| Field | Required | Default | Says | specht-labs |
|---|---|---|---|---|
| `type` | yes | | `policy` | |
| `owner` | yes | | the owning Group | `group:spechtlabs` |
| `system` | no | | the System | `specht-labs` |
| `cluster` | yes | | the cluster's Resource (`spec.type: kubernetes-cluster`); endpoints are what `dependsOn` it | `resource:specht-labs` |
| `catalogRules` | no | `true` | allow the flows the relations and annotations give. `false` leaves only rule entities, metrics and within | default |
| `allowWithin` | no | `true` | an endpoint's own pods reach each other on every port | default |
| `l7Proxy` | no | `true` | whether the cluster's Cilium has its L7 (and DNS) proxy. `false` renders `fqdn:` destinations as `entity:world` on the same ports and drops the DNS proxy rule | default (labk3s: `false`) |
| `defaultDeny.exclude` | no | none | namespaces left out of the default deny. Their pods stay open; the policies that select them only allow | `[kube-system]` |
| `dns.namespace`, `dns.selector` | no | `kube-system`, `k8s-app=kube-dns` | the cluster DNS every pod may query, through the DNS proxy | default |
| `metrics.scraper` | no | | an entity with pods on the cluster that reaches every endpoint's `cilium-metrics-ports` | `component:grafana-k8s-monitoring` |
| `tailnetEgress.namespace`, `.selector` | no | | where the Tailscale operator's egress proxies run, for APIs with `specht-labs.de/tailnet-dst` | `tailscale`, `tailscale.com/parent-resource-type=svc` |
| `tailnetEgress.consumerNamespaceLabel` | no | | the proxies' label that holds the namespace of the Service they belong to; narrows a consumer's flow to its own namespace's proxies | `tailscale.com/parent-resource-ns` |
| `publish.repo` | with `publish` | | `owner/name`; must be in Backstage's `cilium.allowedRepos` | `SpechtLabs/k8s-deployment` |
| `publish.path` | with `publish` | | the file in it | `.../policies.yaml` |
| `publish.flow` | no | `pullRequest` | `pullRequest` keeps one pull request open; `push` commits to the branch | `pullRequest` |
| `publish.branch` | no | the repo's default | the branch the file lands on | default (`main`) |
| `publish.pullRequestBranch` | no | `backstage/cilium-<name>` | the branch Backstage owns and force-pushes | `backstage/cilium-network-policies` |

The labk3s policy, `cilium:labk3s`, is [`cluster/labk3s/policy/policy.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/labk3s/policy/policy.yaml): `cluster: resource:labk3s`, the same `defaultDeny`, `tailnetEgress` and `publish.flow`, `l7Proxy: false`, `metrics.scraper: component:grafana-k8s-monitoring-labk3s`, and its own file and branch (`.../cluster/labk3s/policies.yaml`, `backstage/cilium-network-policies-labk3s`).

The catalog validates the shapes when it reads the entity (a bad one doesn't load); whether the entities it names exist is checked when the policy is rendered, and shows under **Problems**.

## What it renders

| Policy | Selects | Does |
|---|---|---|
| `default-deny` | every pod outside `defaultDeny.exclude` | `enableDefaultDeny` both ways; ingress `[{}]` (no source added); egress only to the DNS pods on 53/UDP and 53/TCP, with `rules.dns: [{matchPattern: "*"}]` (through the DNS proxy) |
| `allow-<kind>-<name>` | one endpoint's pods | an ingress rule per peer that reaches it, an egress rule per peer it reaches; `enableDefaultDeny: false` both ways, so it only allows |
| `allow-tailnet-egress-<namespace>` | the egress proxies of Services in one namespace | ingress from that namespace's consumers on the API's tailnet ports |

All are `CiliumClusterwideNetworkPolicy`, label `app.kubernetes.io/managed-by: backstage`, annotation `specht-labs.de/cilium-policy: cilium:default/specht-labs`; the `allow-*` ones also `specht-labs.de/cilium-source: <entity ref>`. Rules for the same peer merge into one, with the ports of all its flows. An endpoint with no flows gets no policy.

## Relations

The catalog adds to each Cilium entity: `ownedBy` its owner, `partOf` its system, `appliesTo` its cluster (policy) or the entities it names (rule), and `partOfPolicy` its policy (rule). That's how the rule pages show up on the entities they name.
