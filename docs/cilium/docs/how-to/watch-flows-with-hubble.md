# Watch flows with Hubble

Use this when you need to see actual connections: what a pod sends, what gets dropped, which verdict the policy gave. Hubble records every flow the agent's datapath sees.

**Before you start:** kubectl access to specht-labs. All of this is read-only.

## In one agent

Each agent's Hubble sees only its own node. Find the node of the pod you care about, then the agent there:

```sh
kubectl -n <namespace> get pod <pod> -o wide
agent=$(kubectl -n kube-system get pod -l k8s-app=cilium --field-selector spec.nodeName=<node> -o name)
```

Then watch, with filters:

```sh
kubectl -n kube-system exec $agent -c cilium-agent -- hubble observe --follow --pod <namespace>/<pod>
```

Always use `--follow` while you reproduce the problem. The agent keeps the last 4095 flows only, and a worker handles around 300 flows per second (2026-11-29), so the buffer covers ten or twenty seconds and `--last 1000` covers a few. Stop with Ctrl-C, or prefix the command with `timeout 60` inside the container.

Filters that come up here:

| Filter | Shows |
|---|---|
| `--pod backstage/` | everything from or to pods in a namespace (prefix match) |
| `--from-namespace X --to-namespace Y` | one direction between namespaces |
| `--to-port 5432` | one destination port |
| `--verdict DROPPED` | dropped flows, for any reason |
| `--verdict AUDIT` | flows audit mode let through that the policy doesn't allow |
| `--type policy-verdict` | only the policy's decision events, one per new connection |
| `--protocol dns` | DNS queries and answers seen by the DNS proxy |
| `--to-fqdn api.github.com` | flows to a name; needs the DNS proxy (the default deny) to know names |
| `-o json` | the full flow, with identities, labels and the drop reason |

A line reads: time, source with identity, direction (`->` or `<-`), destination with identity, observation point (`to-endpoint`, `to-overlay`, `to-stack`), verdict, TCP flags. Destinations outside the cluster show as an IP with `(world)`; with the DNS proxy in the path, Hubble names them.

## Over all nodes: Hubble UI

Hubble UI asks hubble-relay, which asks every agent.

```sh
kubectl -n kube-system port-forward svc/hubble-ui 12000:80
```

Open <http://localhost:12000>, pick a namespace, and filter by verdict or label. This is the way to find a rare flow (a CronJob, a renewal) when you don't know which node it runs on.

## Over all nodes: the hubble CLI through the relay

The hubble CLI isn't in the repo's `mise.toml`; run it ad hoc through mise, at the agent's version or close:

```sh
kubectl -n kube-system port-forward svc/hubble-relay 4245:80 &
mise exec aqua:cilium/hubble@1.20.4 -- hubble observe --server localhost:4245 --verdict AUDIT --follow
```

Same filters as above, for every node at once.

## When the flows are gone

For anything older than the buffer, use the metrics: the Hubble metrics count flows per namespace pair, per workload pair (policy verdicts) and per destination name (flows to the world). [Metrics and labels](../reference/metrics.md) lists them, and the [Cilium / Network policy](https://spechtlabs.grafana.net/d/cilium-network-policy) dashboard has the panels.

## Check it worked

You see the flow you were looking for, with its verdict. Nothing to see while you reproduce the problem usually means you picked the wrong node's agent.
