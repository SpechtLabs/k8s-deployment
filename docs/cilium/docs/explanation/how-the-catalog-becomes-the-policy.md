# How the catalog becomes the policy

The specht-labs network policy was never written by hand. When it was designed in November 2026, the catalog already knew most of it: which Component consumes which API, which Resources an app depends on, which namespace and labels its pods have (for the Kubernetes tab). Writing those facts again as CiliumNetworkPolicies would have meant two places to keep in step, and the policy file would rot the first time someone added a dependency and forgot the other half. So the policy became output, the way the tailnet's `policy.hujson` did a few days earlier: Backstage's cilium plugin is that plugin's model, for traffic inside a cluster.

What follows is what the plugin ([`graph.ts`](https://github.com/SpechtLabs/backstage/blob/main/plugins/cilium-backend/src/graph.ts), [`compile.ts`](https://github.com/SpechtLabs/backstage/blob/main/plugins/cilium-backend/src/compile.ts)) does with the catalog.

## Endpoints

The policy entity names its cluster, `resource:specht-labs`. Every Component or Resource that `dependsOn` that Resource and says where its pods are (a namespace, a label selector, or the `cilium-*` overrides) becomes an endpoint: a set of pods the policy can select. Everything else in the catalog (APIs, third-party Components, buckets, the DNS zone) is a potential peer, never an endpoint. An entity with a namespace but no `dependsOn: resource:specht-labs` gets a warning when something depends on it, because its pods exist but the policy can't see them.

## Flows

Then the plugin walks the relations of each endpoint and writes down flows: from, to, ports, and the reason.

`consumesApis` is the main one. The consumer reaches the API's providers' pods if they're endpoints. If the providers aren't on the cluster, it reaches the API's `cilium-dst`, or its provider's; that's how `api:cloudflare-api` turns into `fqdn:api.cloudflare.com` and `api:specht-labs-kubernetes-api` into `entity:kube-apiserver` plus the load balancer's CIDR. If neither has a destination but the API is on the tailnet (`specht-labs.de/tailnet-dst`), the consumer reaches the Tailscale operator's egress proxies for Services in its own namespace. An API with nowhere to go gets a warning and no flow.

`dependsOn` covers the rest of "uses". An endpoint that depends on a Resource with pods reaches those pods (Backstage to `backstage-db`); one that depends on something outside the cluster reaches its `cilium-dst` (Loki to its bucket, Argo CD to GitHub). `dependsOn` between two Components on the cluster gives nothing: in this catalog it usually means "needs it installed", like a CRD, not "talks to it". Gateways turn the direction around; [that page](why-gateways-run-the-other-way.md) explains why.

The annotations fill in what relations can't say. `cilium-allow` names sources that have no relation to point from: the internet, the API server calling a webhook, the Tailscale proxies feeding the tailnet Gateway. `cilium-metrics-ports` lets the policy's metrics scraper (Alloy) in on exactly the ports its ServiceMonitors name. An endpoint's own pods always reach each other.

What's left (a scraper of host-network targets, a prober of public certificates, an operator talking to its instances) goes in a rule entity. There are eight; the [list](../reference/rules.md) says why each one couldn't be a relation.

## Ports

A flow's ports are the destination's `cilium-ports`, with an API's taking precedence over its provider's, so Loki's push API and its query API can differ. A flow with no ports is allowed on every port, and the destination shows up under **Problems** ("reached on every port"). The ports are what the pod listens on after Service translation, since Cilium checks egress after kube-proxy replacement has rewritten the Service address: for the API server that's 6443, not the Service's 443. The catalog lists both on `api:specht-labs-kubernetes-api`.

## Manifests

Rendering groups the flows per endpoint. Each endpoint with flows gets one `allow-<kind>-<name>` CiliumClusterwideNetworkPolicy, with one ingress rule per peer that reaches it and one egress rule per peer it reaches; flows to the same peer merge, ports and all. Above every rule sits a comment with the peer and each reason, which is how you get from a line in `policies.yaml` back to the catalog. These policies set `enableDefaultDeny: false` both ways: they only allow. Cilium puts an endpoint into default deny only if a policy selecting it asks for that, and only `default-deny` does.

So `default-deny` is the switch. It selects every pod outside `defaultDeny.exclude`, denies both ways, and allows one thing: DNS to CoreDNS, with a DNS rule that sends the queries through the agent's DNS proxy. That DNS rule is load-bearing. `toFQDNs` only matches addresses the proxy saw a pod resolve, so without it every `fqdn:` destination would be dropped. An endpoint in an excluded namespace that has `fqdn:` destinations gets the same DNS rule in its own policy.

The Tailscale egress proxies are pods under the default deny too, but not catalog entities, so they get their own `allow-tailnet-egress-<namespace>` policies: one per consumer namespace, letting that namespace's consumers in.

Since both ends of a flow between two endpoints are under the default deny, every such flow appears twice: as egress in the source's policy and ingress in the destination's. In the `backstage-db` tutorial that's `allow-component-backstage` and `allow-resource-backstage-db`.

## Checks

The renderer reports problems at three levels. Errors: an annotation it can't parse, a rule naming an entity that doesn't exist, a metrics scraper without pods. Warnings: a consumed API with no destination, a destination reached on every port, an endpoint without a namespace. Info: a `dependsOn` outside the cluster with no `cilium-dst`, in case it's reached over the network.

Unlike the tailnet plugin, which publishes regardless and leaves the safeguard to the reviewer, the cilium plugin doesn't publish a policy with errors at all. A broken annotation holds back everyone's changes until it's fixed, which is the better failure for a policy that can drop the cluster's traffic.

## Publishing

Once an hour (task `cilium-publish`), the plugin renders and compares the result with `policies.yaml` on `main`. When they differ, it builds one commit on top of `main` with the new file and points `backstage/cilium-network-policies` at it in a single ref update, then opens or updates the pull request. When `main` has the rendered file, it closes the pull request. `flow: push` would commit straight to `main`; specht-labs uses `pullRequest` so a person reads every change before Argo CD applies it.
