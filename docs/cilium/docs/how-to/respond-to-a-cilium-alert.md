# Respond to a Cilium alert

Use this when Grafana notifies or pages about Cilium on specht-labs or labk3s. Every alert rule's `runbook_url` points at its section here: the anchor is the rule's uid (`#cil-agents-down`), and for the SLOs' burn-rate alerts it's `#slo-<SLO name>` (`#slo-ciliumdatapath`). labk3s's rules are the same rules with `-lab` on the uid and *(labk3s)* in the title (*Cilium (labk3s) — many agents down*, `cil-agents-down-lab`), and they link to the same section as their specht-labs twin; so do its SLOs (`ciliumdatapathlab` to `#slo-ciliumdatapath`). Every alert carries a `cluster` label. Where a check differs on labk3s, the section says so under **On labk3s**. The sections are in the order of the rule file. The full list with queries and thresholds is in [Alerts and SLOs](../reference/alerts-and-slos.md).

**Before you start:** kubectl access to the cluster the alert names, and Grafana at <https://spechtlabs.grafana.net>.

- specht-labs: `KUBECONFIG=~/.kube/configs/specht-labs`, which the k8s-deployment `mise.toml` sets. Rule groups `specht-labs-cilium` and `specht-labs-cilium-policy`; data source *Mimir (spechtlabs)*.
- labk3s: `export KUBECONFIG=~/.kube/configs/labk3s` (fish: `set -x KUBECONFIG ~/.kube/configs/labk3s`), since `mise.toml` points at specht-labs. Rule groups `labk3s-cilium` and `labk3s-cilium-policy`; data source *Mimir (homelab)*, where the series carry `cluster="labk3s"`.

The rules live in *Infrastructure > Kubernetes Platform*, the SLO alerts in *Grafana SLO*. Open the dashboard that fits, and pick the data source for the cluster (the cluster variable follows it):

- [Cilium / Agent & operator](https://spechtlabs.grafana.net/d/cilium-agent-operator) for the agent, operator, maps, drops and health;
- [Cilium / Network policy](https://spechtlabs.grafana.net/d/cilium-network-policy) for verdicts, DNS and policy health.

Most rules name a node. Hubble and `cilium-dbg` inside an agent only see that agent's node, so pick the agent on the node the alert names. In bash or zsh:

```sh
node=<node from the alert>
agent=$(kubectl -n kube-system get pod -l k8s-app=cilium --field-selector spec.nodeName=$node -o name)
kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg status
```

(In fish: `set node <node>` and `set agent (kubectl -n kube-system get pod ...)`.) The commands below use `$agent`. `kubectl exec ds/cilium` picks an arbitrary agent, which is fine for cluster-wide questions and wrong for anything per node.

!!! info "What's different on labk3s"
    labk3s runs Cilium as the CNI only ([`apps/cilium/cluster/labk3s/helm-values.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/cluster/labk3s/helm-values.yaml); [labk3s: a policy without an L7 proxy](../explanation/labk3s-without-an-l7-proxy.md) says why):

    - **No hubble-relay and no Hubble UI.** `hubble observe` runs inside one agent and sees only its node, so repeat it in the agent of each node in question. There is no *hubble-relay down* rule for labk3s.
    - **No L7 or DNS proxy** (`l7Proxy: false`; Envoy can't run on the Pi 4 kernel). No DNS rule, no `toFQDNs`, no `hubble_dns_*`: the two DNS alerts and the DNS SLO exist only for specht-labs, and flows to the world carry IPs, never names.
    - **No cilium-envoy** DaemonSet, and k3s's kube-proxy stays (`kubeProxyReplacement: false`); Cilium still translates ClusterIPs for pod traffic.
    - **One operator replica** (two on specht-labs).
    - **VXLAN over the tailnet:** between the nodes' Tailscale addresses on `tailscale0`, UDP 8472, MTU 1280. The agents reach the API server through `svc:labk3s` (`labk3s.sphinx-map.ts.net:6443`). Trouble between the nodes is usually tailscaled or the tailnet policy, not the LAN.
    - **Five Raspberry Pis:** `clusterpi-leader` (Pi 5, 8 GB) and `clusterpi-worker1` to `clusterpi-worker4` (Pi 4; worker3 and worker4 have 2 GB). Agents start slower than on specht-labs, and memory is tight on the 2 GB workers.
    - Node problems in general are the [labk3s runbook](https://backstage.k8s.specht-labs.de/docs/default/system/labk3s/how-to/respond-to-a-labk3s-alert/)'s (*labk3s — node NotReady*, *labk3s — telemetry missing*).

!!! note "Quiet until the metrics and the default deny arrive"
    Every rule here treats no data as OK. The `cilium_*` and `hubble_*` metrics first reach Mimir with the commit that enables the ServiceMonitors (on each cluster), and the DNS and policy-verdict series only once the default deny is applied ([Roll out the default deny](roll-out-the-default-deny.md)). Until then, the rules on those series can't fire; *Cilium — metrics stopped* is the rule that notices when they go missing again. The rules on kube-state-metrics (DaemonSet, Deployment, restarts) work from the start on both clusters.

The [Hubble how-to](watch-flows-with-hubble.md) has the flow-watching commands in more detail, and Hubble UI for the cluster-wide view.

## Cilium — metrics stopped {#cil-metrics-stopped}

**Fires:** a node's agent metrics (`cilium_version`) or Hubble metrics (`hubble_flows_processed_total`) were in Mimir during the last day and have been missing for 15 minutes, while the node still exists. Warning. The `metrics` label says which (`agent` or `hubble`).

**Impact:** nothing on the network. Every other Cilium rule is blind for that node, because they all treat no data as OK.

1. Is the agent running on that node?

   ```sh
   kubectl -n kube-system get pods -l k8s-app=cilium -o wide --field-selector spec.nodeName=$node
   ```

   Not Running: see *Cilium — agent not ready on every node* below.
2. Does the agent export metrics? `cilium-dbg status` ends its Hubble line with `Metrics: Ok`. The agent's own:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg metrics list | head
   ```

3. Are the ServiceMonitors there, and is Alloy scraping?

   ```sh
   kubectl -n kube-system get servicemonitor cilium-agent hubble
   kubectl -n monitoring get pods
   ```

   The agent and Hubble listen on the node's host network (`:9962`, `:9965`). Alloy reaches them as `host` or `remote-node`, which the rule entity `cilium:scrape-nodes` allows once the default deny is on. If someone narrowed that rule, this alert is the first sign.
4. Metrics turned off on purpose (a values change): the rule keeps firing for a day, until the series fall out of its one-day window. Silence it for that day.

**On labk3s:** the same ServiceMonitors, scraped by labk3s's own Alloy (`monitoring` namespace there), which ships to `mimir-homelab`. If every labk3s metric is gone, not only Cilium's, *labk3s — telemetry missing* fires too: start with [that runbook](https://backstage.k8s.specht-labs.de/docs/default/system/labk3s/how-to/respond-to-a-labk3s-alert/#labk3s-telemetry-missing).

**Check:** the *Agents up / nodes* stat on *Cilium / Agent & operator* shows every node again.

## Cilium — agent not ready on every node {#cil-agents-not-ready}

**Fires:** DaemonSet `cilium` or `cilium-envoy` has had fewer ready pods than nodes for 10 minutes, not counting NotReady nodes or nodes tainted `node.kubernetes.io/out-of-service` (kube-state-metrics). Warning. The `daemonset` label says which. A NotReady node's agent is the node alert's business, and an out-of-service node is down on purpose, so neither counts here.

**Impact:** a node without a ready agent starts no new pods (no CNI) and stops getting policy, Service and identity updates. Without `cilium-envoy`, L7 policy and visibility fail on that node. A rollout replaces two pods at a time, each for under a minute, so a rollout alone doesn't last 10 minutes.

1. Find the pod and its node:

   ```sh
   kubectl -n kube-system get pods -l k8s-app=<daemonset> -o wide
   kubectl -n kube-system describe pod <pod>
   kubectl -n kube-system logs <pod> --previous
   ```

2. Act on what you find:
    - **OOMKilled** at the memory limit: raise it in [`apps/cilium/base/helm-values.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/base/helm-values.yaml) (`resources.limits.memory`, 512Mi for the agent; `envoy.resources`, 256Mi). The policy and FQDN state grow with the default deny. Keep the CPU limits off: a throttled agent stalls the datapath.
    - **CrashLoopBackOff** with an error in the log: the log's last lines before the exit usually name it (a BPF map, the API server, a config key a new version removed).
    - **Pending:** `describe` says why the pod can't be scheduled or started (node resources, an image pull).

**On labk3s:** only the `cilium` DaemonSet (no Envoy). The memory limit is 512Mi in [`apps/cilium/cluster/labk3s/helm-values.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/cluster/labk3s/helm-values.yaml); on worker3 and worker4 (2 GB) the node can run out before the limit does, so look at `kubectl describe node <node>` too. Pulling the agent image onto a Pi takes minutes, so a fresh node or a version bump can keep an agent unready for a while.

**Check:** `kubectl -n kube-system get ds cilium cilium-envoy` shows READY equal to DESIRED (9); on labk3s `kubectl -n kube-system get ds cilium`, 5.

## Cilium — many agents down {#cil-agents-down}

**Fires:** more than two of the nine agents have been not ready for 5 minutes. **Critical.** That's more than a rollout takes down at once, so something else is going on.

**Impact:** pods on those nodes can't start, and policy, Service and identity changes don't reach them. The cluster network is breaking.

1. Three nodes is one whole Hetzner location (fsn1, hel1 or nbg1 each hold one control-plane node and two workers). Look at the nodes first:

   ```sh
   kubectl get nodes -o wide
   ```

   A location's nodes all NotReady: it's Hetzner or the network between locations, not Cilium. Check <https://status.hetzner.com>.
2. Nodes fine, agents not: what changed? A recent commit to `apps/cilium/` (an upgrade, a values change) is the usual suspect.

   ```sh
   kubectl -n kube-system get pods -l k8s-app=cilium -o wide
   kubectl -n kube-system logs <a failing agent> -c cilium-agent --previous | tail -50
   git -C ~/src/gh/SpechtLabs/k8s-deployment log --oneline -5 -- apps/cilium
   ```

3. A ready agent shows the cluster as it sees it:

   ```sh
   kubectl -n kube-system exec ds/cilium -c cilium-agent -- cilium-dbg status
   ```

4. If a change caused it, revert the commit and let Argo CD sync the `cilium` Application. Don't edit the DaemonSet by hand: Argo CD's self-heal puts it back.

**On labk3s:** three of the five agents, not counting nodes tainted `node.kubernetes.io/out-of-service` (down on purpose, like clusterpi-worker3 with its dead PoE HAT in November 2026; *Cilium — metrics stopped* and the peer rules skip them too). There is no Hetzner: the Pis sit together at home behind one UPS, so several nodes NotReady at once is power, the LAN or the tailnet (`tailscale status` on a node that answers). A change to `apps/cilium/cluster/labk3s/` is the other suspect; labk3s's own Argo CD syncs it.

**Check:** `kubectl -n kube-system get ds cilium` shows 9 ready (5 on labk3s), and the alert resolves.

## Cilium — agent restarted {#cil-agent-restarted}

**Fires:** a `cilium-agent` or `cilium-envoy` container restarted in the last hour. Fires at once, no `for`. Warning. The summary carries the last termination reason. A rollout replaces pods and doesn't count; in the week before 2026-11-29 there were no restarts at all, so any restart is worth a look. `cilium-operator` is left out on purpose: it exits whenever it loses its leader lease.

**Impact:** while the agent restarts, it restores its node's endpoints and restarts the DNS proxy. Connections to `toFQDNs` destinations can stall for that time.

1. Read the previous container's log (the alert names pod and container):

   ```sh
   kubectl -n kube-system logs <pod> -c <container> --previous | tail -100
   ```

2. **OOMKilled:** raise the memory limit in `apps/cilium/base/helm-values.yaml`. The policy maps and the FQDN cache are what grows.
3. Anything else: the log's last lines say why. One restart that doesn't come back is noise; two in a day isn't.

**On labk3s:** only `cilium-agent` (no Envoy), and there's no DNS proxy, so a restart stalls new pods on that node rather than DNS. There's no restart baseline yet. An OOMKilled agent on worker3 or worker4 (2 GB) can be the node's memory as much as the 512Mi limit.

**Check:** the restart count in `kubectl -n kube-system get pods -l k8s-app=cilium` stays put for an hour, and the alert resolves on its own an hour after the restart.

## Cilium — operator down {#cil-operator-down}

**Fires:** Deployment `cilium-operator` has had no available replica for 5 minutes (two normally). Warning.

**Impact:** traffic keeps flowing. CiliumIdentity and CiliumEndpoint garbage collection, policy status and node bookkeeping stop, and stale identities pile up in the policy maps.

```sh
kubectl -n kube-system get pods -l io.cilium/app=operator -o wide
kubectl -n kube-system describe pod -l io.cilium/app=operator
kubectl -n kube-system logs deploy/cilium-operator --tail=100
```

The operator runs on the host network. A pod stuck Pending can mean no node has its ports free or fits its scheduling rules; the events in `describe` say which. A crash loop shows its reason in the log.

**On labk3s:** one replica (with `ipam: kubernetes` it only garbage-collects), so any restart leaves none for a moment; 5 minutes without one is not a restart.

**Check:** `kubectl -n kube-system get deploy cilium-operator` shows 2/2 (1/1 on labk3s).

## Cilium — hubble-relay down {#cil-relay-down}

**Fires:** Deployment `hubble-relay` has had no available replica for 15 minutes. Warning. specht-labs only: labk3s has no hubble-relay.

**Impact:** Hubble UI and cluster-wide flow queries stop working, and those are what the audit-mode review leans on. The Hubble metrics, and the policy alerts built on them, come from each agent and keep working, as does `hubble observe` inside an agent.

```sh
kubectl -n kube-system get pods -l k8s-app=hubble-relay -o wide
kubectl -n kube-system logs deploy/hubble-relay --tail=100
```

Usually the relay can't reach the agents' Hubble peer service (`hubble-peer`, port 4244 on the nodes, TLS). TLS errors in its log point at the certificates the chart generates.

!!! warning "Unverified"
    The chart creates the Hubble TLS certificates when it renders, and specht-labs renders it on every Argo CD sync. Nobody has seen a certificate mismatch here yet. If the log shows `x509` errors, restarting the relay (`kubectl -n kube-system rollout restart deploy/hubble-relay`) is the first thing to try.

**Check:** `kubectl -n kube-system get deploy hubble-relay` shows 1/1, and Hubble UI lists flows from every node.

## Cilium — peers unreachable {#cil-nodes-unreachable}

**Fires:** the cilium-health probes from one node have failed to more peers than there are NotReady nodes, for 10 minutes. Warning. A node that is simply down is the node alert's job, which is why NotReady nodes are subtracted. The `target` label says what fails:

- `nodes`: the peer's node address, over the host network (the Hetzner private network, `10.0.0.0/24` here);
- `health endpoints`: the peer's health endpoint on the pod network, through the VXLAN tunnel.

**Impact:** pods on that node can't reach some pods on other nodes.

1. Which peers, and which probe fails:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-health status --probe
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg status --verbose
   ```

   Each peer row shows `1/1` per probe type when it's fine.
2. Only health endpoints fail: the tunnel between the nodes. VXLAN is UDP 8472 between the node addresses; check the Hetzner firewall and network for that node.
3. Node addresses fail too: the node's network link. `kubectl get nodes -o wide` for its internal address, then the node's network in the Hetzner console.

**On labk3s:** the node addresses are the nodes' tailnet addresses (`100.x`), and the VXLAN runs between them over `tailscale0`. So `nodes` failing means the tailnet between the two nodes, `health endpoints` alone the VXLAN in it (UDP 8472, allowed by the k3s nodes' tailnet grant, `api:labk3s-node-mesh` in SpechtLabs/homelab `modules/k3s-server`). On the node (`ssh` to it):

```sh
tailscale status            # is the peer there, direct or via DERP?
tailscale ping <peer node>  # does the tailnet reach it?
ip -d link show cilium_vxlan
```

A peer missing from `tailscale status` or only reachable through DERP for long: tailscaled on that node. Every peer failing at once after a change to the tailnet policy: the grant.

**Check:** `cilium-health status --probe` on that node shows every peer reachable.

## Cilium — agents can't reach their peers {#cil-network-partition}

**Fires:** at least three agents have failed their health probes to more peers than there are NotReady nodes, for 5 minutes. **Critical.**

**Impact:** traffic between nodes is failing while Kubernetes still sees the nodes as Ready. Services with backends on other nodes break.

1. The nodes are spread over three Hetzner locations; suspect the network between them first. Check <https://status.hetzner.com>.
2. Run the probe in two affected agents (the *Cilium — peers unreachable* alerts name the nodes) and compare which peers each misses:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-health status --probe
   kubectl get nodes -o wide
   ```

   All misses point at one location: that location's link. All misses point at one node: that node.
3. Nothing changed at Hetzner and no node stands out: a Cilium change that touched routing (`routingMode`, `tunnelProtocol`, `MTU` in the values). Revert it.

**On labk3s:** at least three of the five agents. The Pis sit on one LAN, but their VXLAN goes over Tailscale, so suspect the tailnet first: a change to the tailnet policy in SpechtLabs/homelab, tailscaled on the nodes, or Tailscale's coordination service (<https://status.tailscale.com>). `tailscale status` on two nodes shows whether they still see each other. A change to `MTU` (1280 is `tailscale0`'s) or the tunnel settings in [`apps/cilium/cluster/labk3s/helm-values.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/cluster/labk3s/helm-values.yaml) is the Cilium-side suspect.

**Check:** the *Unreachable nodes* and *Unreachable health endpoints* stats on *Cilium / Agent & operator* drop to 0.

## Cilium — controllers failing {#cil-controllers-failing}

**Fires:** an agent's controllers (its reconcile loops: endpoint and identity sync, ipcache, CRD writes) have kept failing for 15 minutes. Warning.

**Impact:** that agent's view of the cluster goes stale: new identities, endpoints or policies may not reach its datapath.

```sh
kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg status --all-controllers | grep -v 'healthy'
```

The failing ones show their last error. It usually points at the API server (timeouts, throttling) or a CRD the agent can't write. If the API server is fine and the error persists, restart that one agent: `kubectl -n kube-system delete $agent`. The DaemonSet replaces it.

**On labk3s:** the agents reach the API server through `svc:labk3s` on the tailnet, not a ClusterIP, so API errors in the controllers can be the node's tailnet. The SLO `hlk3sapiavail` and `kubectl get --raw /readyz` (it answers 401 without credentials; with your kubeconfig, `ok`) tell an API outage from one node's problem.

**Check:** `cilium-dbg status` shows `Controller Status: N/N healthy`.

## Cilium — endpoint regeneration failing {#cil-endpoint-regen-failing}

**Fires:** endpoints on a node have failed to regenerate in every 15-minute window for 15 minutes. Warning. Regeneration computes an endpoint's policy and loads its BPF programs and maps.

**Impact:** a failed endpoint keeps its old policy. A new allow doesn't take effect on that pod, and a new pod may get no traffic.

1. Which endpoints:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg endpoint list
   ```

   Look for `not-ready` or `regenerating` in STATUS.
2. Why:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg endpoint get <id>
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg endpoint log <id>
   ```

3. Once the default deny is in, a full policy map is the usual cause: see *Cilium — BPF policy map almost full*. Otherwise the error names the BPF program or map that failed to load.
4. To retry one endpoint: `kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg endpoint regenerate <id>`, or delete the pod.

**Check:** the endpoint shows `ready`, and *Endpoint regenerations by outcome* on *Cilium / Network policy* shows no new failures.

## Cilium — endpoints stuck not ready {#cil-endpoints-not-ready}

**Fires:** endpoints on a node have been in one state other than ready (or disconnecting) for 15 minutes; regeneration normally takes seconds. Warning. The `endpoint_state` label says which state:

- `waiting-for-identity`: the agent can't get a security identity. Check the API server and that it can write `CiliumIdentity` objects (*Cilium — controllers failing* often fires too).
- `waiting-to-regenerate`, `regenerating`: queued behind a slow or failing regeneration; see *Cilium — endpoint regeneration failing*.
- `restoring`: the agent restarted and can't restore the endpoint.

```sh
kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg endpoint list
kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg endpoint get <id>
```

A stuck `restoring` endpoint usually belongs to a pod that's gone; deleting the pod (or, if it's already gone, restarting the agent) clears it.

**Check:** *Endpoints by state* on *Cilium / Network policy* shows only `ready` for that node.

## Cilium — policy change rejected {#cil-policy-import-failed}

**Fires:** agents failed to apply a policy add, update or delete in the last 30 minutes. Fires at once. Warning. The labels name the operation and where the policy came from.

**Impact:** the change doesn't take effect. Under the default deny, a rejected allow means that traffic stays dropped.

1. What was rejected:

   ```sh
   kubectl -n kube-system logs ds/cilium -c cilium-agent --since 1h | grep -i policy
   kubectl get ccnp,cnp -A
   ```

   Usually it's a rule the CRD schema accepts but Cilium can't use: a selector, a port range, an FQDN pattern.
2. For the rendered policies (`app.kubernetes.io/managed-by=backstage`), don't fix the file. Find what changed in the last merged policy pull request (`gh pr list --repo SpechtLabs/k8s-deployment --head backstage/cilium-network-policies --state merged --limit 1`), then fix the catalog entry it came from, or the renderer if the rule is valid catalog input that Cilium refuses. [Check the change locally](check-a-policy-change-locally.md) before pushing.
3. If the rejected change locks something out now, revert the merge commit as an emergency stop (see [Review and merge the policy pull request](review-and-merge-the-policy-pull-request.md#if-it-didnt)).

**On labk3s:** the rendered policy is [`apps/cilium-network-policies/cluster/labk3s/`](https://github.com/SpechtLabs/k8s-deployment/tree/main/apps/cilium-network-policies/cluster/labk3s), from the pull request on `backstage/cilium-network-policies-labk3s`. labk3s has no L7 proxy, so a rule with an L7 section (`rules.dns`, `rules.http`) can't be enforced there. The renderer leaves them out because the policy entity says `spec.l7Proxy: false`; check that the rejected policy has no DNS rule or `toFQDNs` before anything else ([labk3s: a policy without an L7 proxy](../explanation/labk3s-without-an-l7-proxy.md)).

**Check:** *Policy change failures* on *Cilium / Network policy* stays at 0 after the fix syncs.

## Cilium — BPF policy map almost full {#cil-policy-map-pressure}

**Fires:** a per-endpoint BPF policy map has been over 80 % full for 15 minutes. Warning. The map holds one entry per identity and port the endpoint's policy allows; 16384 entries by default (`bpf.policyMapMax`). Cilium only reports maps above 10 % full.

**Impact:** a full map means the endpoint can't regenerate, and newly allowed peers stay dropped.

1. What fills it. The number at the end of the map name (`cilium_policy_v3_00077`) is the endpoint id:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg map list | grep policy
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg bpf policy get <endpoint id>
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg endpoint get <endpoint id>
   ```

2. Broad `toFQDNs` or `toCIDR` rules (every IP a name resolves to becomes an identity) and identity churn fill it. Narrow the catalog entry behind the endpoint's policy: give it ports, or fewer, tighter `fqdn:` destinations.
3. If the policy is right and just large, raise `bpf.policyMapMax` in `apps/cilium/base/helm-values.yaml` (labk3s: `apps/cilium/cluster/labk3s/helm-values.yaml`). That rolls every agent.

**Check:** *BPF map pressure* on *Cilium / Agent & operator* shows the map under 80 %.

## Cilium — BPF map almost full {#cil-bpf-map-pressure}

**Fires:** another BPF map (not a policy map) has been over 90 % full for 15 minutes. Warning.

```sh
kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg map list
```

By map:

- `cilium_ct*` (connection tracking): when full, new connections drop with *CT: Map insertion failed*. Raise `bpf.ctTcpMax` and `bpf.ctAnyMax`, or `bpf.mapDynamicSizeRatio`.
- `cilium_lb*` (Service maps): `bpf.lbMapMax`.
- `cilium_ipcache*`: one entry per IP the agent knows; grows with pods and with FQDN-resolved addresses.

All of these go in `apps/cilium/base/helm-values.yaml` (labk3s: `apps/cilium/cluster/labk3s/helm-values.yaml`), and changing them rolls every agent. Some map sizes only take effect when the agent recreates the map; read the Cilium docs for the setting before relying on a restart. `bpf.mapDynamicSizeRatio` (chart default 0.0025) sizes the maps by node memory, so on labk3s the 2 GB Pis (worker3, worker4) have the smallest.

**Check:** `cilium-dbg map list` shows the map well under its size, and *BPF map pressure* drops.

## Cilium — packets dropped (not policy) {#cil-drops-non-policy}

**Fires:** the datapath on a node has dropped more than 0.5 packets per second for 15 minutes for one reason other than policy. Warning. The `reason` label names it. Left out as this cluster's background: *Stale or unroutable IP* (pod churn), *Unsupported L3 protocol* (IPv6 on an IPv4 cluster), and *IGMP/Multicast handled* and *Punt to proxy*, which aren't drops. Policy drops belong to the `specht-labs-cilium-policy` group (`labk3s-cilium-policy`).

1. See the drops and who sends them:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- hubble observe --verdict DROPPED --follow
   ```

   Stop it after a minute. The agent keeps only 4095 flows, which on a busy node is a few seconds; `--last 200` may show nothing. `hubble_drop_total` has the namespace pairs too (*Hubble drops by namespace pair* on *Cilium / Network policy*).
2. By reason:
    - *CT: Map insertion failed*: see *Cilium — BPF map almost full*.
    - *Service backend not found*: a Service without ready endpoints. That's the app's problem; find it from the destination in step 1.
    - *FIB lookup failed*, *No tunnel/encapsulation endpoint*: routing between nodes; see *Cilium — peers unreachable*.
    - A reason that's new and harmless here: add it to the rule's exclusion list in [`hack/gen-cilium-alert-rules.py`](https://github.com/SpechtLabs/k8s-deployment/blob/main/hack/gen-cilium-alert-rules.py) and rerun it (it writes both clusters' rule files), and to the SLOs' (`slos/cilium-datapath-delivery.yaml`, `slos/cilium-labk3s-datapath-delivery.yaml`) if it counts there.

**On labk3s:** the same exclusions; labk3s's own background reasons weren't measured when the rules were written, so expect to add one. *FIB lookup failed* and *No tunnel/encapsulation endpoint* point at the tailnet between the nodes (see *Cilium — peers unreachable*). With no relay, run the `hubble observe` above in the agent of the node the alert names.

**Check:** *Agent drops by reason and direction* on *Cilium / Network policy* shows the reason gone or below 0.5/s.

## Cilium — DNS proxy failing {#cil-dns-proxy-errors}

**Fires:** the agent's DNS proxy on one node has had a timeout from upstream or failed itself (`proxyErr`) for more than 5 % of queries, for 10 minutes. Only counts on a node with at least 0.05 queries per second. Warning. Quiet until the default deny's DNS rule sends queries to the proxy. specht-labs only: labk3s has no DNS proxy.

**Impact:** every pod outside `kube-system` resolves through the proxy once the default deny is applied, and `toFQDNs` learns addresses from it. Pods on that node see DNS timeouts, and connections to FQDN-allowed destinations fail.

1. Timeouts: CoreDNS is slow or unreachable from that node.

   ```sh
   kubectl -n kube-system get pods -l k8s-app=kube-dns -o wide
   kubectl -n kube-system logs -l k8s-app=kube-dns --tail=50
   ```

2. `proxyErr`: the proxy itself.

   ```sh
   kubectl -n kube-system logs $agent -c cilium-agent --since 30m | grep -i dnsproxy
   ```

3. One node only, CoreDNS fine: restart that agent (`kubectl -n kube-system delete $agent`). Its restart costs the node's pods a few seconds of DNS.

**Check:** `kubectl -n kube-system exec $agent -c cilium-agent -- hubble observe --protocol dns --follow` shows answers coming back, and the *DNS responses by rcode* panel recovers.

## Cilium — DNS answers failing {#cil-dns-servfail}

**Fires:** more than 5 % of the DNS responses Hubble saw at the DNS proxy, cluster-wide, have been SERVFAIL for 15 minutes (with at least 0.05 responses per second). Warning. Quiet until the default deny's DNS rule is in. specht-labs only: labk3s has no DNS proxy, so Hubble sees no DNS there.

**Impact:** usually CoreDNS can't reach its upstream for external names. `toFQDNs` names then resolve to nothing and those connections fail.

1. CoreDNS's view:

   ```sh
   kubectl -n kube-system logs -l k8s-app=kube-dns --tail=100
   ```

2. Which names fail. Run it in a couple of agents, since each sees only its node:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- hubble observe --protocol dns --follow | grep -i 'server failure'
   ```

   On a response, the metric's `source` label is the answering server's namespace (kube-system) and `destination` is the asking pod's namespace; *DNS errors by rcode and namespace* on *Cilium / Network policy* splits them that way.
3. One external zone failing: their DNS, not ours; wait it out. Everything failing: CoreDNS's upstream (the nodes' resolvers).

**Check:** the SERVFAIL share on *DNS responses by rcode* drops back to near 0.

## Network policy — default deny would drop traffic {#cil-policy-audit}

**Fires:** in audit mode, the agents let through flows in the last hour that the rendered policy doesn't allow. Fires once the pair has kept doing it for 2 hours, once per workload pair and direction; resolves an hour after the last such flow. Warning, group `specht-labs-cilium-policy`. A pair's counter starts at its first flow, which `increase()` can't see, so the rule counts series created within the hour with their whole value. Clients that briefly dial the old IPs of replaced pods (a rollout, the labk3s nightly drain) stay under the 2 hours. So does a job that runs less often than hourly: look for those in *Top pairs by AUDIT verdicts* before turning audit mode off.

ICMP alone doesn't fire it (since 2026-12-02): a pair counts only if the same node and destination namespace also had a TCP or UDP audit verdict in that hour (`hubble_flows_processed_total` by `protocol`). Lone ICMP error replies (an answer to a connection Cilium no longer tracks: Tailscale's port probes, a late reply to a Cloudflare or GitHub call) paged several times a day and aren't traffic a policy has to allow. Hubble's AUDIT verdicts and *Top pairs by AUDIT verdicts* still show them.

**Impact:** none yet. Once audit mode is off, exactly these flows get dropped. This is the alert the [rollout](roll-out-the-default-deny.md) waits on.

1. The labels say who and which way: `source_namespace`/`source` to `destination_namespace`/`destination`, `direction` (`egress` means the source's policy is missing the allow, `ingress` the destination's). A `reserved:` name (`reserved:world`, `reserved:host`, `reserved:remote-node`, `reserved:kube-apiserver`) is a [Cilium identity](../explanation/cilium-identities.md), not a workload.
2. Find the port. Watch in the agent on the source pod's node for egress, the destination's for ingress:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- hubble observe --verdict AUDIT --follow
   ```

   For something rare, Hubble UI over all nodes is easier ([Watch flows with Hubble](watch-flows-with-hubble.md)). For `reserved:world`, the destination name and port are in `hubble_flows_to_world_total` for that source workload: *Flows to the world by source workload and destination* on *Cilium / Network policy*.
3. Decide whether the flow is wanted. If it is, add it to the catalog: [Allow a new flow](allow-a-new-flow.md) says which relation or annotation fits. Don't edit `policies.yaml`. If it isn't wanted, leave it; it gets dropped once enforcement is on, and that's the point.
4. Backstage updates its pull request within the hour; [review and merge it](review-and-merge-the-policy-pull-request.md).

This alert fires only in audit mode, so nothing is broken yet. If audit mode is already off and the flow is being dropped, see *Network policy — denied traffic rising* and, if it can't wait, [Break-glass](roll-out-the-default-deny.md#break-glass).

**On labk3s:** group `labk3s-cilium-policy`, and the policy is `cilium:labk3s` ([its rollout](roll-out-the-default-deny.md#labk3s)). No Hubble UI: run `hubble observe` in the agent of the source's node (egress) or the destination's (ingress). A `reserved:world` destination is an IP, never a name, because there's no DNS proxy; the render allows an `fqdn:` destination as the world on its ports, so a world flow on a port the source has an `fqdn:` destination for is already allowed.

**Check:** the pair doesn't come back in the hour after the merged policy syncs, and *Top pairs by AUDIT verdicts* on *Cilium / Network policy* no longer lists it.

## Network policy — denied traffic rising {#cil-policy-denied-rise}

**Fires:** the enforced policy has dropped more than 0.05 packets per second for one workload pair and direction, for 10 minutes, and that's new: nothing dropped for the pair in the day before, or it's over five times the pair's daily rate. Warning, group `specht-labs-cilium-policy`. Steady background drops (scanners, a client that never had access) don't fire it.

**Impact:** one relation is broken, not the cluster. Typically a new workload, port or external name the catalog doesn't have yet, or a policy update that lost an allow.

1. Find the port, in the agent on the source pod's node (egress) or the destination's (ingress):

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- hubble observe --type policy-verdict --verdict DROPPED --follow
   ```

2. Did a policy update just sync? Compare with the last merged policy pull request; a lost allow means a catalog change took something away.
3. Fix it in the catalog ([Allow a new flow](allow-a-new-flow.md)) and merge Backstage's pull request.
4. If it can't wait for Backstage's pull request, turn the default deny off with [Break-glass](roll-out-the-default-deny.md#break-glass) (seconds), or put audit mode back on (minutes); the other options are under [Roll back](roll-out-the-default-deny.md#roll-back).

**On labk3s:** the same, in group `labk3s-cilium-policy`, with `hubble observe` per agent (no relay). The policy pull request comes from `backstage/cilium-network-policies-labk3s`.

**Check:** `hubble observe --type policy-verdict --verdict DROPPED` no longer shows the pair, and the alert resolves after 10 minutes.

## Cilium — Datapath delivery (SLO) {#slo-ciliumdatapath}

**Fires:** the error budget of SLO `ciliumdatapath` (*Cilium — Datapath delivery*, 99.9 % over 28 days) burns too fast. *Error Budget Burn Rate is Very High* is critical (fast burn), *... is High* a warning (slow burn). Both are generated by Grafana SLO, in the folder *Grafana SLO*.

**Measures:** packets forwarded over forwarded plus dropped, from the agents' `cilium_forward_count_total` and `cilium_drop_count_total`, summed over all agents. Left out of the drops as intended or not a delivery failure: *Policy denied* (and by denylist), *Unsupported L3/L2 protocol*, *Stale or unroutable IP*, *Is a ClusterIP*, *Service backend not found*. Every other reason counts as bad, so a new one shows here first.

1. Which reason burns the budget. In Grafana Explore on `mimir-spechtlabs`:

   ```promql
   sum by (reason, node) (rate(cilium_drop_count_total{cluster="specht-labs", reason!~"Policy denied|Policy denied by denylist|Unsupported L3 protocol|Unsupported L2 protocol|Stale or unroutable IP|Is a ClusterIP|Service backend not found"}[10m]))
   ```

2. Then follow *Cilium — packets dropped (not policy)* above for that reason and node.

**On labk3s:** SLO `ciliumdatapathlab` (*Cilium (labk3s) — Datapath delivery*, the same 99.9 % and exclusions) links here. Run the query on `mimir-homelab` with `cluster="labk3s"`.

**Check:** the drop rate for that reason falls back, and the SLO's burn rate drops below 1 in the SLO view.

## Cilium — DNS resolution (SLO) {#slo-ciliumdnsavail}

**Fires:** the error budget of SLO `ciliumdnsavail` (*Cilium — DNS resolution*, 99.5 % over 28 days) burns too fast. Fast burn critical, slow burn warning. No data until the default deny is applied. specht-labs only: labk3s has no DNS proxy, so no DNS SLO.

**Measures:** DNS responses with rcode *No Error* or *Non-Existent Domain* over all queries through the DNS proxy (`hubble_dns_responses_total` over `hubble_dns_queries_total`, AAAA ignored, queries the proxy rejected by policy left out). A query the proxy can't forward gets no response at all and counts as bad. It covers every pod outside `kube-system`; kube-system and host-network pods don't go through the proxy.

1. Is it the proxy on one node, or DNS everywhere? *Cilium — DNS proxy failing* names a node; *Cilium — DNS answers failing* says SERVFAIL. Follow whichever is firing.
2. Neither fires: look at the rcodes.

   ```promql
   sum by (rcode, destination) (rate(hubble_dns_responses_total{cluster="specht-labs"}[10m]))
   ```

   `destination` is the asking namespace. REFUSED or other rcodes from one namespace point at that app's queries; everywhere points at CoreDNS.

**Check:** the burn rate in the SLO view drops below 1.

## Cilium — Endpoint regeneration (SLO) {#slo-ciliumepregen}

**Fires:** the error budget of SLO `ciliumepregen` (*Cilium — Endpoint regeneration*, 99 % over 28 days) burns too fast. Fast burn critical, slow burn warning.

**Measures:** successful endpoint regenerations over all, from `cilium_endpoint_regenerations_total` summed over the agents. Regenerations cancelled by an agent shutdown count as failures, so an agent rollout costs a few; volume is low, which is why the objective is looser than the traffic SLOs.

1. Did an agent rollout just happen? Then it's the cancellations, and the slow burn resolves by itself.
2. Otherwise, which node:

   ```promql
   sum by (node) (increase(cilium_endpoint_regenerations_total{cluster="specht-labs", outcome="fail"}[1h]))
   ```

   Then follow *Cilium — endpoint regeneration failing* on that node.

**On labk3s:** SLO `ciliumepregenlab` (*Cilium (labk3s) — Endpoint regeneration*, 99 %) links here. Run the query on `mimir-homelab` with `cluster="labk3s"`.

**Check:** no new failures in the query above, and the burn rate drops below 1.
