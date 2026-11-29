# Allow a new flow

Use this when a pod on specht-labs needs to reach something the policy doesn't allow yet: an `AUDIT` verdict during the rollout, a `Policy denied` drop, or a new dependency you're about to ship.

**Before you start:** know the flow: source, destination and port (from Hubble, see [Watch flows with Hubble](watch-flows-with-hubble.md), or from the app's config). Both ends that run on the cluster must already be [in the policy](add-an-app-to-the-policy.md).

## 1. Pick how to say it

Say it the way the catalog already would. A rule entity is the last resort.

| The flow is... | Write | Where |
|---|---|---|
| a Component calling an API that runs on the cluster | `consumesApis: [api:<name>]` on the consumer | the consumer's `catalog-info.yaml` |
| a Component calling an API outside the cluster | `consumesApis` as above, and on the API `specht-labs.de/cilium-dst` and `-ports` | the API's entity (third-party ones in [`catalog/external.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/catalog/external.yaml)) |
| a Component or Resource using a Resource: a database, a bucket | `dependsOn: [resource:<name>]`; on the Resource its pods (namespace, selector) and `cilium-ports`, or `cilium-dst` if it's outside the cluster | both entities |
| using an external service that has no API entity (GitHub, Grafana Cloud) | `dependsOn: [component:<name>]`; the Component has `cilium-dst` and `cilium-ports` | `catalog/external.yaml` |
| an app exposed through a Gateway | `dependsOn: [resource:shared-gateway]` or `resource:tailnet-gateway`, and the app's `cilium-ports` (the port the Gateway's backend uses) | the app's entity |
| an API on the tailnet (`specht-labs.de/tailnet-dst`) | `consumesApis` on the consumer; the flow goes to the Tailscale egress proxies of Services in the consumer's namespace | the consumer, plus an egress Service with `tailscale.com/tailnet-fqdn` in its namespace |
| something without a catalog entity reaching an endpoint: the internet, the API server calling a webhook, another node | `specht-labs.de/cilium-allow: entity:world` (or `entity:kube-apiserver, entity:remote-node` for a webhook) and the port in `cilium-ports` | the receiving endpoint, or the API it provides |
| Alloy scraping the app's metrics | `specht-labs.de/cilium-metrics-ports: tcp:<port>` | the app's entity |
| anything else: a scraper, a prober, an operator managing its instances, a host-network source | a rule entity (`kind: Cilium`, `type: rule`) | [`policy/rules.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/policy/rules.yaml) |

Things that don't give a flow: `dependsOn` from one Component to another Component on the cluster (it says nothing about traffic; use `consumesApis`), and a Gateway's own `dependsOn` (what it's made of).

The annotation syntax is in [Catalog annotations](../reference/annotations.md), the rule fields in [Rule entities](../reference/rules.md).

## 2. Give it ports

Every destination on the cluster should have `specht-labs.de/cilium-ports`. Without them the flow is allowed on every port, and Backstage lists the destination under **Problems** ("reached on every port"). Write the port the pod listens on, after Service translation: for a Service on 80 that targets 8080, write `tcp:8080`. An API's ports win over its provider's, so an app with two APIs on different ports puts the ports on each API.

## 3. Examples from this repo

A Component consuming an external API, cert-manager using Cloudflare (`apps/cert-manager/cluster/specht-labs/catalog-info.yaml` and `catalog/external.yaml`):

```yaml
# on component:cert-manager
spec:
  consumesApis:
    - api:cloudflare-api
---
# on api:cloudflare-api
metadata:
  annotations:
    specht-labs.de/cilium-dst: fqdn:api.cloudflare.com
    specht-labs.de/cilium-ports: tcp:443
```

A webhook (`apps/envoy-gateway/cluster/specht-labs/catalog-info.yaml`):

```yaml
specht-labs.de/cilium-ports: tcp:9443
specht-labs.de/cilium-allow: entity:kube-apiserver, entity:remote-node
```

A rule, because "cert-manager asks Cloudflare's nameservers" isn't one entity using another's API:

```yaml
apiVersion: specht-labs.de/v1alpha1
kind: Cilium
metadata:
  name: cert-manager-propagation-check
  title: cert-manager checks DNS-01 propagation
spec:
  type: rule
  target: cilium:specht-labs
  owner: group:spechtlabs
  from: [component:cert-manager]
  to: [fqdn:*.ns.cloudflare.com]
  ports: [udp:53, tcp:53]
```

Write a `title` and a `description` on every rule: Backstage shows them, and they're the only record of why the rule exists.

## 4. Check, push, merge

1. [Check the change locally](check-a-policy-change-locally.md): the new flow shows in `--flows` with your reason, and no new `error:` lines.
2. Commit and push to `main` (or open a pull request for it as usual).
3. Backstage's GitHub discovery reads the catalog every 30 minutes and the cilium plugin publishes every hour, so its policy pull request updates within about 90 minutes. [Review and merge it](review-and-merge-the-policy-pull-request.md).

## Check it worked

After Argo CD syncs the merged policy, `hubble observe` on the source's node shows the flow `FORWARDED` (and `ALLOWED` with `--type policy-verdict`), and the *Network policy — default deny would drop traffic* alert for that pair resolves within the hour.

## If it didn't

- The flow isn't in `--flows`: look at the render's `problems:` lines. "consumes api:X, which doesn't run on resource:specht-labs and has no specht-labs.de/cilium-dst" means the API needs a destination. "depends on X, which has pods ... but doesn't depend on resource:specht-labs" means X is missing `dependsOn: [resource:specht-labs]`.
- The flow is there but goes to the wrong pods: the destination's selector. See [Add an app to the policy](add-an-app-to-the-policy.md#selectors).
- It's rendered and applied but still dropped: [Debug "a pod can't reach X"](debug-a-pod-cant-reach-x.md), steps 4 and 7 (identities, FQDN cache).
