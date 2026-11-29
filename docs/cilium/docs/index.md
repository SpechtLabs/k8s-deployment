# Cilium

Cilium is the specht-labs cluster's CNI. It gives every pod its address (from the node's `10.244.x.0/24`), carries pod traffic between the nine nodes over VXLAN, replaces kube-proxy for Services, and enforces network policy. Hubble, built into every agent, records the flows and turns them into metrics. Argo CD deploys it from [`apps/cilium/`](https://github.com/SpechtLabs/k8s-deployment/tree/main/apps/cilium) (chart 1.20.5) into `kube-system`, in sync wave -1 of the `network` ApplicationSet.

The network policy is not written by hand. Backstage renders it from the catalog: who consumes which API, what depends on what, a few `specht-labs.de/cilium-*` annotations and some rule entities. It keeps a pull request open with the result, [`policies.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/policies.yaml), and Argo CD applies what is merged.

```mermaid
flowchart LR
  cat["Catalog: consumesApis, dependsOn,<br/>specht-labs.de/cilium-* annotations,<br/>kind: Cilium policy and rules"]
  bs["Backstage cilium plugin<br/>renders the policy (hourly)"]
  pr["PR from backstage/cilium-network-policies<br/>(policies.yaml)"]
  argo["Argo CD"]
  subgraph cluster["specht-labs"]
    deny["default-deny<br/>every pod outside kube-system:<br/>nothing in, nothing out but DNS"]
    allow["allow-* policies<br/>one per Component or Resource:<br/>only allows"]
  end
  cat --> bs --> pr -- "merge" --> argo --> deny & allow
```

What the rendered policy does:

- `default-deny` selects every pod outside `kube-system` and turns on default deny in both directions. The only thing it allows is DNS to CoreDNS, through Cilium's DNS proxy.
- For each Component or Resource with pods on the cluster, an `allow-<kind>-<name>` policy allows the flows the catalog says it has, and nothing else. Each rule in it carries a comment naming the catalog fact behind it.
- Pods in `kube-system` stay open ([why](explanation/why-kube-system-stays-open.md)).

!!! warning "Not enforced yet"
    No Argo CD Application syncs `apps/cilium-network-policies` yet, and audit mode is off. Until [Roll out the default deny](how-to/roll-out-the-default-deny.md) is done, the policy exists only in git and in Backstage, and every pod reaches everything.

## The parts

| Part | What it is | Where it lives |
|---|---|---|
| cilium agent | DaemonSet `cilium`, one per node, host network. Datapath, policy, DNS proxy, Hubble | `apps/cilium/base/helm-values.yaml` |
| cilium-envoy | DaemonSet, the L7 proxy, host network | same |
| cilium-operator | Deployment, 2 replicas: identity and endpoint garbage collection, node bookkeeping | same |
| hubble-relay, hubble-ui | Deployments: cluster-wide flow queries and the UI | same |
| The policy entity | `cilium:specht-labs`, `kind: Cilium`, `type: policy` | [`policy/policy.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/policy/policy.yaml) |
| Rule entities | flows the relations can't express | [`policy/rules.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/policy/rules.yaml) |
| The renderer | Backstage's cilium plugins | SpechtLabs/backstage [`plugins/cilium-backend`](https://github.com/SpechtLabs/backstage/tree/main/plugins/cilium-backend) |
| Monitoring | 5 dashboards (either cluster), 19 + 16 alert rules, 3 + 2 SLOs (specht-labs + labk3s) | `apps/grafana-operator/cluster/specht-labs/` |

In Backstage: the **Network policy** page in the sidebar ([`/cilium`](https://backstage.k8s.specht-labs.de/cilium)) shows the policy's endpoints, flows, rules, problems and the rendered file. The Network policy tab of [`cilium:specht-labs`](https://backstage.k8s.specht-labs.de/catalog/default/cilium/specht-labs) shows the same. Component, Resource and API pages carry a Network policy card: what reaches the entity, and what it reaches.

## Where to start

- An alert fired: [Respond to a Cilium alert](how-to/respond-to-a-cilium-alert.md).
- A pod can't reach something: [Debug "a pod can't reach X"](how-to/debug-a-pod-cant-reach-x.md).
- An app needs a new connection: [Allow a new flow](how-to/allow-a-new-flow.md). A new app: [Add an app to the policy](how-to/add-an-app-to-the-policy.md).
- Backstage opened a policy pull request: [Review and merge it](how-to/review-and-merge-the-policy-pull-request.md).
- New here: the [tutorial](tutorials/trace-a-flow-from-the-catalog-to-a-hubble-verdict.md) follows one flow from the catalog to the packet, changing nothing.

The four sections:

- [Tutorials](tutorials/index.md): one read-only walk through the pipeline.
- [How-to guides](how-to/index.md): runbooks and recipes.
- [Reference](reference/index.md): the deployment, annotations, entities, flows, dashboards, alerts, metrics.
- [Explanation](explanation/index.md): why the policy and the monitoring look the way they do.

Related: [Backstage](https://backstage.k8s.specht-labs.de/catalog/default/component/backstage) (which renders the policy) and the [tailnet](https://backstage.k8s.specht-labs.de/docs/default/system/tailnet/), whose policy Backstage renders the same way. labk3s runs Cilium too, as the CNI only (values in `apps/cilium/cluster/labk3s/`), and has its own rendered policy, `cilium:labk3s` ([`policy/`](https://github.com/SpechtLabs/k8s-deployment/tree/main/apps/cilium-network-policies/cluster/labk3s/policy)), not applied yet. The same dashboards, alert rules and SLOs cover it (homelab tenant); what differs in its policy is in [labk3s: a policy without an L7 proxy](explanation/labk3s-without-an-l7-proxy.md).
