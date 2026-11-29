# Add an app to the policy

Use this when a new app gets deployed to specht-labs, or when an existing one isn't listed under **Endpoints** on Backstage's Network policy page. Under the default deny, an app the policy doesn't know gets nothing in and nothing out but DNS.

**Before you start:** the app's `catalog-info.yaml` in `apps/<app>/cluster/specht-labs/` (see any neighbour for the layout), and the app deployed or at least its manifests rendered, so you know its namespace, pod labels and ports.

## 1. Make it an endpoint

Two things make a Component or Resource an endpoint of `cilium:specht-labs`: it `dependsOn` the cluster, and it says where its pods are.

```yaml
apiVersion: backstage.io/v1alpha1
kind: Component
metadata:
  name: bogen-web
  annotations:
    backstage.io/kubernetes-namespace: bogen-web
    backstage.io/kubernetes-label-selector: app.kubernetes.io/name=bogen-web
    specht-labs.de/cilium-ports: tcp:8080
spec:
  dependsOn:
    - resource:specht-labs
    - resource:shared-gateway
```

That's `apps/bogen-web/cluster/specht-labs/catalog-info.yaml`, trimmed. The two `backstage.io/kubernetes-*` annotations are the ones the Kubernetes tab already uses; the policy reuses them.

## 2. Check the selector covers every pod {#selectors}

The selector has to match every pod of the app and nothing else in the namespace:

```sh
kubectl -n <namespace> get pods --show-labels
kubectl -n <namespace> get pods -l '<the label selector>'
```

The two lists should name the same pods. When they don't:

- An operator and the pods it runs carry different labels: set `specht-labs.de/cilium-selector` to one that covers both (`app.kubernetes.io/name in (cloudnative-pg,plugin-barman-cloud)`), or to `'*'` for every pod in the namespace, as `tailscale` and `grafana-operator` do. It replaces the label selector for the policy only.
- The pods sit in several namespaces: list them in `specht-labs.de/cilium-namespaces` (comma-separated). It replaces `backstage.io/kubernetes-namespace`. Cluster API's operator and providers do this across five namespaces.
- Another app shares the namespace: exclude it, as `grafana-k8s-monitoring` does with `app.kubernetes.io/instance!=hcloud-exporter`, and give the other app its own entity.

The selector syntax is Kubernetes' own: `k=v`, `k!=v`, `k in (a,b)`, `k notin (a,b)`, `k`, `!k`, comma-separated.

## 3. Describe its traffic

Go through what the app does and write each flow down the way [Allow a new flow](allow-a-new-flow.md) says. The usual ones:

- **Ports it's reached on:** `specht-labs.de/cilium-ports` on the entity (or on each API it provides, if they differ).
- **Exposed through a Gateway:** `dependsOn: [resource:shared-gateway]` (public) or `resource:tailnet-gateway`.
- **Talks to the API server** (operators, controllers): `consumesApis: [api:specht-labs-kubernetes-api]`.
- **Its own API consumed by others:** `providesApis` here, `consumesApis` there.
- **Outside the cluster:** an API or Component with `specht-labs.de/cilium-dst`, consumed or depended on.
- **Metrics:** `specht-labs.de/cilium-metrics-ports` with the port its ServiceMonitor or scrape annotation names. Alloy reaches exactly those.
- **An admission webhook:** `cilium-allow: entity:kube-apiserver, entity:remote-node` and the webhook port in `cilium-ports`.

DNS needs nothing: the default deny allows every pod to query CoreDNS. Traffic between the app's own pods is allowed too (`allowWithin`).

## 4. Check it locally

[Render the policy](check-a-policy-change-locally.md) and look for the new endpoint in the first block of output:

```text
  component:default/bogen-web  bogen-web/app.kubernetes.io/name=bogen-web  in 2 / out 1
```

`in` and `out` count its flows, its own pods included. Then `--flows | grep <app>` should list every flow from step 3. Watch the `problems:` block for:

- `no backstage.io/kubernetes-namespace or specht-labs.de/cilium-namespaces: its policy selects ... in every namespace`: add the namespace.
- `reached on every port`: add `cilium-ports`.
- `consumes api:X, which doesn't run on resource:specht-labs and has no specht-labs.de/cilium-dst: not allowed`: the API needs a destination.

## 5. Ship it

Push the catalog change with the app (Argo CD and Backstage read the same `main`), then [review and merge](review-and-merge-the-policy-pull-request.md) Backstage's policy pull request. Until it's merged, the app has no allow policy: in audit mode that shows as `AUDIT` verdicts, under enforcement as drops.

## Check it worked

The app is on Backstage's Network policy page under **Endpoints**, its page shows a Network policy card, and once the policy syncs, `kubectl get ccnp allow-component-<name>` exists.
