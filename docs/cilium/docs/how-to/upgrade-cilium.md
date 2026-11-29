# Upgrade Cilium

Use this for a new Cilium chart version on specht-labs: a patch (1.20.5 to 1.20.6) or a minor (1.20 to 1.21). Renovate opens these as `chore(deps): update helm release cilium to ...`.

**Before you start:** an upgrade restarts every agent, two at a time. Running connections keep going through the restart, but each node's DNS proxy restarts with its agent and new pods on that node wait for it. Do it when you can watch for half an hour.

Renovate never automerges a Cilium chart update: a package rule in `renovate.json` exempts the `cilium` Helm release from the automerge that patch and minor updates of other charts get. Every Cilium pull request waits for a person, who runs the steps below before merging it.

1. Read the upgrade notes for the target version: <https://docs.cilium.io/en/stable/operations/upgrade/> (pick the version in the docs' selector). Upgrade one minor at a time; Cilium doesn't support skipping one. Look for removed or renamed Helm values, changed defaults, and metrics that changed name.
2. Bump the version in both places. The two clusters don't share values but should run the same version:
    - [`apps/cilium/base/kustomization.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/base/kustomization.yaml) (specht-labs)
    - [`apps/cilium/cluster/labk3s/kustomization.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium/cluster/labk3s/kustomization.yaml) (labk3s: no Envoy, no kube-proxy replacement)
3. Render both versions and compare:

   ```sh
   cd ~/src/gh/SpechtLabs/k8s-deployment
   git stash && kustomize build --enable-helm apps/cilium/cluster/specht-labs > /tmp/cilium-old.yaml
   git stash pop && kustomize build --enable-helm apps/cilium/cluster/specht-labs > /tmp/cilium-new.yaml
   diff -u /tmp/cilium-old.yaml /tmp/cilium-new.yaml | less
   ```

   The Hubble TLS certificates differ in every render; ignore them. Look at the `cilium-config` ConfigMap: a changed key there changes the agents' behaviour. `mise run check-apps` validates every overlay with kubeconform.
4. Compare the vendored dashboards with the new chart's. `components/grafana-dashboards/cilium/` holds copies of the chart's `files/*/dashboards/*.json` with a datasource and cluster variable added (its `kustomization.yaml` says how). The chart lands under `apps/cilium/base/charts/cilium-<version>/cilium/files/` after step 3; if the upstream dashboards changed, carry the changes over.
5. Check the alert rules' metric names still exist in the new version. The rules in `grafanaalertrules-cilium.yaml` were written against 1.20.5 and all treat no data as OK, so a renamed metric silences a rule without a sound. After the upgrade:

   ```sh
   kubectl -n kube-system exec ds/cilium -c cilium-agent -- cilium-dbg metrics list | grep -E 'cilium_(unreachable|controllers_failing|endpoint_regenerations|endpoint_state|policy_change|bpf_map_pressure|drop_count|forward_count|proxy_upstream_reply)' | cut -c1-80 | sort -u
   ```

   Each of those families should be there. The Hubble ones show up in Mimir (`hubble_flows_processed_total`, `hubble_policy_verdicts_total`, `hubble_dns_queries_total`).
6. Push, or merge Renovate's pull request (it's never merged for you). Argo CD syncs the `cilium` Application (wave -1).
7. Watch the rollout:

   ```sh
   kubectl -n kube-system rollout status ds/cilium
   kubectl -n kube-system rollout status ds/cilium-envoy
   kubectl -n kube-system rollout status deploy/cilium-operator
   kubectl -n kube-system get pods -l k8s-app=cilium -o jsonpath='{range .items[*]}{.spec.containers[0].image}{"\n"}{end}' | sort | uniq -c
   ```

   All nine agents end on the new image.

## Check it worked

- `kubectl -n kube-system exec ds/cilium -c cilium-agent -- cilium-dbg status` shows the new version, `Cluster health: 9/9 reachable` and every controller healthy.
- No Cilium alert fires in the next 30 minutes. *Cilium — agent restarted* doesn't count a rollout; *Cilium — Endpoint regeneration* may lose a little budget to regenerations cancelled by the restarts.
- *Cilium — metrics stopped* stays quiet: the metrics kept their names.

## If it didn't

- Agents crash-loop on the new version: revert the version bump and push. Before you do, read the target version's notes on downgrading; a minor sometimes needs the previous version's latest patch to go back to.
- An agent stays not ready: [Respond to a Cilium alert](respond-to-a-cilium-alert.md#cil-agents-not-ready).
- A rule went quiet because a metric was renamed: fix the query in `grafanaalertrules-cilium.yaml` (and the SLO in `slos/`, the dashboards), and note the version in the file's header comment.
