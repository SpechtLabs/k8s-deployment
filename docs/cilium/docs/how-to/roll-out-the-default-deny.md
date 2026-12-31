# Roll out the default deny

Use this to turn the rendered policy from a file into enforcement: first in audit mode, where Cilium only reports what it would drop, then for real. It's also where to come back to for rolling it back.

**Where it stands:** on specht-labs, steps 1 and 2 were done on 2026-11-29 (audit mode on at 14:57 UTC, the policy applied at 15:45 UTC), so the cluster is in step 3; enforcement (step 4) hasn't started. labk3s is at the same stage since 2026-11-29 16:46 UTC ([below](#labk3s)). Plan for at least a week in audit mode: CronJobs, nightly backups and certificate renewals run rarely, and each one that's missing from the catalog only shows up when it runs.

Make sure first:

- **The Cilium metrics are in Mimir.** The *Agents up / nodes* stat on [Cilium / Agent & operator](https://spechtlabs.grafana.net/d/cilium-agent-operator) shows 9/9, and [Cilium / Network policy](https://spechtlabs.grafana.net/d/cilium-network-policy) has data. Without them the audit alert can't fire and you'd be reviewing blind.
- **`policies.yaml` on `main` is the current render.** Merge Backstage's open pull request, or [render locally](check-a-policy-change-locally.md) and compare. On 2026-11-29 the committed file still had the old `cilium:scrape-pods` rule, which the catalog no longer has.
- **The render has no problems.** The **Problems** tab on Backstage's Network policy page is empty, or every warning is understood.

## 1. Turn on audit mode

In [`apps/cilium/base/helm-values.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/base/helm-values.yaml), at the top level:

```yaml
# The default deny (apps/cilium-network-policies) reports what it would
# drop (Hubble verdict AUDIT) and forwards it. docs/cilium: Roll out the
# default deny.
policyAuditMode: true
```

Only specht-labs uses `base/`; labk3s has its own values. Push it. Argo CD syncs the `cilium` Application, and since `rollOutCiliumPods: true` the agents restart, two at a time: about five minutes for all nine. Check:

```sh
kubectl -n kube-system get cm cilium-config -o jsonpath='{.data.policy-audit-mode}{"\n"}'
kubectl -n kube-system rollout status ds/cilium
```

The first prints `true`.

## 2. Apply the policy

Add the Application to [`argo-apps/specht-labs/network.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/argo-apps/specht-labs/network.yaml), after `cilium`:

```yaml
- name: cilium-network-policies
  path: apps/cilium-network-policies/cluster/specht-labs
  namespace: kube-system
  wave: "-1"
```

Push it, then check:

```sh
kubectl -n argocd get application cilium-network-policies
kubectl get ccnp
```

`kubectl get ccnp` lists `default-deny` and the `allow-*` policies.

From this moment, audit mode or not, two things change for every pod outside kube-system. Its DNS queries go through each node's DNS proxy, because the default deny's one allow is DNS with a DNS rule. And every new connection gets a policy verdict. So the DNS series (`hubble_dns_*`), the policy verdicts and the DNS SLO start reporting now, and Hubble starts showing names for destinations outside the cluster.

## 3. Watch what would be dropped

For a week or more:

- **The alert.** *Network policy — default deny would drop traffic* fires once per workload pair and direction that audit mode has let through for 2 hours; [its runbook section](respond-to-a-cilium-alert.md#cil-policy-audit) covers the fix. It doesn't catch a job that runs less often than hourly: check *Top pairs by AUDIT verdicts* for those.
- **The dashboard.** The *Rollout status* and *Top workload pairs* rows on [Cilium / Network policy](https://spechtlabs.grafana.net/d/cilium-network-policy): *Top pairs by AUDIT verdicts (would be dropped)* over the last 7 days is your to-do list, and *Dropped or AUDIT flows to the world by workload* names the external destinations.
- **The flows**, for the port of a pair:

  ```sh
  kubectl -n kube-system exec $agent -c cilium-agent -- hubble observe --verdict AUDIT --follow
  ```

  `$agent` is the agent on the source's node for egress, the destination's for ingress (how to find it: [Watch flows with Hubble](watch-flows-with-hubble.md)); Hubble UI covers all nodes at once.
- **DNS.** *Cilium — DNS proxy failing* and the *Cilium — DNS resolution* SLO. If DNS through the proxy goes badly, roll back (below) before anything else.

Each `AUDIT` is a missing relation, port or destination. Fix it in the catalog ([Allow a new flow](allow-a-new-flow.md)), and merge Backstage's pull request. Don't edit `policies.yaml`.

Known gaps to look for:

- The control-plane load balancer's address is pinned as `cidr:91.98.221.216/32` on `api:specht-labs-kubernetes-api` (`apps/cluster-api/cluster/specht-labs/catalog-info.yaml`). It changes if the load balancer is recreated.
- `component:tailscale` and `component:tka` reach `entity:world` on every port (their `dependsOn: resource:tailnet`): WireGuard to peers and DERP anywhere. The other direction is modelled too: `component:tailscale` has `specht-labs.de/cilium-allow: entity:world` with `cilium-ports: udp:*`, so direct WireGuard connections that peers start reach the proxies on any UDP port. Watch for `AUDIT` verdicts into the `tailscale` namespace on TCP, which that allow doesn't cover.
- Alloy reaches the nodes (`entity:host`, `entity:remote-node`) on every port (rule `cilium:scrape-nodes`). Narrow it to the node ports the audit shows, if you want.

## 4. Enforce

When a full week has gone by without a new `AUDIT` pair, set `policyAuditMode: false` (or remove the line and its comment) and push. The agents restart again. Then watch for a day:

- *Network policy — denied traffic rising* for drops that are new;
- *Agent policy-denied drops by node* and *Top pairs by dropped verdicts* on Cilium / Network policy;
- the app alerts, which will be the first to notice a missed flow.

`kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg endpoint list` shows ingress and egress enforcement `Enabled` for pods outside kube-system.

## Roll back {#roll-back}

From quickest to narrowest:

1. **Break-glass: the default deny off now.** Stop Argo CD from re-applying, delete `default-deny`. Everything is allowed again within seconds. See [Break-glass](#break-glass) below; use it when traffic is failing and can't wait.
2. **Audit mode back on.** Set `policyAuditMode: true` again and push. Nothing gets dropped by policy once Argo CD has synced and the agents have restarted, five minutes or so; the policies stay, and you can keep watching `AUDIT`.
3. **One namespace out.** Add it to `spec.defaultDeny.exclude` in [`policy/policy.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/policy/policy.yaml). Its pods go back to open, everyone else stays enforced. It goes through Backstage's pull request, so it takes up to 90 minutes: right for a lasting exception, too slow for an outage.
4. **The policy gone for good.** Remove the `cilium-network-policies` element from `network.yaml` and push. The Applications the `network` ApplicationSet generates carry Argo CD's `resources-finalizer.argocd.argoproj.io` (the `cilium` one does), so deleting the Application deletes its policies with it. Check with `kubectl get ccnp`.

## Break-glass {#break-glass}

Use this when the enforced policy is dropping traffic that matters and the catalog fix can't wait for Backstage's pull request. It turns the whole default deny off at once: every `allow-*` policy sets `enableDefaultDeny: false`, so without `default-deny` no pod is in default deny any more, and Cilium allows everything again as soon as the agents drop the policy.

The Application is `cilium-network-policies`, the one [step 2](#2-apply-the-policy) adds to `argo-apps/specht-labs/network.yaml`. Three things would put `default-deny` back, and each needs stopping, from the top down:

- the root Application `1-meta-specht-labs-cluster` (`argo-apps/specht-labs/specht-labs.yaml`) re-applies the `network` ApplicationSet on its next automated sync, which a push to `main` triggers;
- the `network` ApplicationSet resets its Applications to its template (`applicationsetcontroller.policy: sync`), so a sync policy you change on the Application alone comes back within seconds;
- the Application's own automated sync with self-heal re-creates a deleted `default-deny`.

1. Stop the root Application from re-applying the ApplicationSet:

   ```sh
   kubectl -n argocd patch application 1-meta-specht-labs-cluster --type merge -p '{"spec":{"syncPolicy":null}}'
   ```

2. Tell the ApplicationSet to leave the Application's sync policy alone:

   ```sh
   kubectl -n argocd patch applicationset network --type merge \
     -p '{"spec":{"ignoreApplicationDifferences":[{"name":"cilium-network-policies","jsonPointers":["/spec/syncPolicy"]}]}}'
   ```

3. Turn off the Application's automated sync:

   ```sh
   kubectl -n argocd patch application cilium-network-policies --type merge -p '{"spec":{"syncPolicy":null}}'
   ```

   With the argocd CLI logged in, `argocd app set cilium-network-policies --sync-policy none` does the same.
4. Delete the default deny:

   ```sh
   kubectl delete ciliumclusterwidenetworkpolicy default-deny
   ```

5. Check traffic flows: `hubble observe --verdict DROPPED --follow` in the affected agent shows no more `Policy denied`, and the app recovers. Argo CD now shows `cilium-network-policies` OutOfSync; that's expected.
6. Fix the catalog ([Allow a new flow](allow-a-new-flow.md)) and merge Backstage's pull request with the fix.

!!! warning "Unverified"
    Written from Argo CD's documented behaviour and this cluster's setup (root Application without self-heal, ApplicationSet policy `sync`); nobody has run it here yet. After step 3, check within a minute that `kubectl -n argocd get application cilium-network-policies -o jsonpath='{.spec.syncPolicy}'` stays empty, and after step 4 that `kubectl get ccnp default-deny` stays gone.

### Back to normal

Once the fix is merged and `policies.yaml` on `main` has the missing allow:

1. Re-sync the root Application from git. In the Argo CD UI, *Sync* on `1-meta-specht-labs-cluster`, or `argocd app sync 1-meta-specht-labs-cluster`. That restores its own sync policy and the ApplicationSet without `ignoreApplicationDifferences`.
2. The ApplicationSet then resets `cilium-network-policies` to its template, automated sync with self-heal included, and Argo CD re-creates `default-deny`.
3. Check: `kubectl get ccnp default-deny` exists again, the Application is Synced, and the flow that broke shows `ALLOWED` with `hubble observe --type policy-verdict`.

## Check it worked

After step 4, pods outside kube-system reach what the catalog says and nothing else: `hubble observe --type policy-verdict` shows `ALLOWED` for their usual flows, and the only drops are ones you expected.

## labk3s {#labk3s}

The same stages for `cilium:labk3s`, with what's different on the Pi cluster. Steps 1 and 2 were done on 2026-11-29 (audit mode on at 16:45 UTC, the policy applied by `argo-apps/labk3s/cilium-network-policies.yaml` right after), so labk3s is in step 3. Read [labk3s: a policy without an L7 proxy](../explanation/labk3s-without-an-l7-proxy.md) first: `fqdn:` destinations are `world` there, and Hubble shows no names.

**What you can't lean on.** labk3s's agent, operator and Hubble metrics have ServiceMonitors since 2026-11-29, which labk3s's Alloy scrapes into the `homelab` tenant, and on 2026-11-29 at 16:44 UTC all eight agents were scraped. Check `count(up{cluster="labk3s", job="cilium-agent"} == 1)` against the node count before you rely on the audit alert or the dashboards: that afternoon Alloy's Kubernetes discovery went stale after an etcd blip and scraped none of the four new blades until its pod was restarted. The DNS metrics stay empty either way, since there's no DNS proxy. There's no Hubble relay or UI. For the flows themselves, run `hubble observe` in each agent; it only sees its own node's flows, and on a busy node the ring buffer holds a few minutes:

```sh
for p in $(kubectl -n kube-system get pods -l k8s-app=cilium -o name); do
  kubectl -n kube-system exec $p -c cilium-agent -- hubble observe --verdict AUDIT --last 4095
done
```

A rollout or a node drain leaves pods talking to old pod addresses for a minute or two; Hubble shows those as `world 10.42.x.y` with `STALE_OR_UNROUTABLE_IP`, and they aren't policy gaps. A node that's down without its agent (clusterpi-worker3, tainted `node.kubernetes.io/out-of-service` since its PoE HAT died) has no flows of its own to show, and Cilium forgets it, so Alloy's kubelet scrape of it goes to `world`; rule `labk3s-scrape-nodes-without-agent` allows that (tcp:10250 on the tailnet's 100.64.0.0/10).

1. **Audit mode.** `policyAuditMode: true` in [`apps/cilium/cluster/labk3s/helm-values.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/cluster/labk3s/helm-values.yaml). Argo CD's `cilium` Application rolls the agents. Check `kubectl -n kube-system get cm cilium-config -o jsonpath='{.data.policy-audit-mode}'` prints `true`.
2. **Apply the policy.** A new Application, `argo-apps/labk3s/cilium-network-policies.yaml`, shaped like `argo-apps/labk3s/cilium.yaml`: `path: apps/cilium-network-policies/cluster/labk3s`, destination namespace `kube-system`, automated sync with prune and self-heal. The root `1-meta-labk3s` picks it up. `kubectl get ccnp` then lists `default-deny` and the `allow-*` policies in `policies.yaml`. Unlike specht-labs, DNS doesn't change here: there's no proxy to send it through.
3. **Watch** with the loop above for a week, on every node, and expect gaps where the catalog doesn't know yet:
    - php-web-hoster's rclone sync and seed job reach an object store whose address is still `REPLACE_ME` in `site.env`. Give the bucket a Resource with `cilium-dst` (and `dependsOn` it) before the app runs under enforcement.
    - Argo CD's Dex reaches tsidp only at sign-in (rule `cilium:labk3s-argocd-tsidp-egress`), cert-manager's webhook only when cert-manager objects change, and ceph-csi-rbd's provisioner reaches the Ceph hosts only when it creates or deletes a volume. Do each once while you watch.
    - `component:tailscale-labk3s` and `component:tka-labk3s` reach `world` on every port (`dependsOn: resource:tailnet`), as on specht-labs.
4. **Enforce.** `policyAuditMode: false` once a week passes without a new `AUDIT` pair. `kubectl -n kube-system exec ds/cilium -c cilium-agent -- cilium-dbg endpoint list` shows enforcement `Enabled` outside kube-system.

!!! danger "Turning on the DNS proxy is not an audit-mode change"
    labk3s has run cilium-envoy since 2026-11-29, but its policy keeps `l7Proxy: false` (`policy/policy.yaml`). Setting it to `true` adds the DNS rule to `default-deny`, and from the moment that applies every pod's lookups go through each node's DNS proxy, audit mode or not. On 2026-11-29 that broke DNS on all of labk3s for 12 minutes (20:27 to 20:39 UTC): the queries reached the proxy and no answer came back, Argo CD couldn't resolve its own repo-server to apply the revert, and only the break-glass below brought it back. The kernels have the TPROXY and socket modules loaded, so the cause is in the proxy's path on labk3s (transparent mode, k3s's own kube-proxy, the tailnet routing), not yet found. Before trying again, reproduce it on one pod: a CiliumNetworkPolicy with a `rules.dns` rule in a test namespace, `cilium-dbg monitor -t l7` on that pod's node, and `dnsproxy-enable-transparent-mode: false` as the first experiment.

**Rolling back** works as above with labk3s's names. There's no ApplicationSet in between: the root `1-meta-labk3s` (Buckle applies it, with self-heal) owns the `cilium-network-policies` Application directly. For the break-glass, turn off the root's sync policy, then the Application's, then `kubectl delete ccnp default-deny`; the next Buckle run of the `argocd-root` workload (homelab) restores the root's sync policy, which is the way back to normal once the fix is merged. Audit mode back on, or a namespace in `spec.defaultDeny.exclude` of `cilium:labk3s`, are the slower options.
