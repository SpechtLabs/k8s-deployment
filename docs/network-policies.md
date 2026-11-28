# Network policies

specht-labs is meant to deny every pod-to-pod and pod-to-internet connection
the catalog doesn't know about. Backstage renders the policy from the catalog
and keeps it in a pull request: Change the catalog, not the file.

- `apps/cilium-network-policies/cluster/specht-labs/policy/`: the policy
  entity (`kind: Cilium`) and the rules the relations can't express.
- `apps/cilium-network-policies/cluster/specht-labs/policies.yaml`: the
  rendered `CiliumClusterwideNetworkPolicies`. `default-deny` turns on the
  deny for every pod outside `kube-system`; every `allow-*` policy only
  allows, with a comment on each rule naming the catalog fact behind it.
- The rest is in the catalog: `consumesApis`, `dependsOn`, and the
  `specht-labs.de/cilium-*` annotations (ports, destinations outside the
  cluster, extra sources). The model is in the Cilium plugin's README
  (SpechtLabs/backstage, `plugins/cilium-backend`).

## Not deployed yet

No Argo CD Application syncs `apps/cilium-network-policies` yet: the
default deny drops whatever the catalog misses. Roll it out in audit mode:

1. Turn on audit mode in `apps/cilium/base/helm-values.yaml`:

   ```yaml
   policyAuditMode: true
   ```

   Cilium then logs what a policy would drop (verdict `AUDIT`) and forwards
   it.

2. Add the Application, in `argo-apps/specht-labs/network.yaml`, after
   cilium:

   ```yaml
   - name: cilium-network-policies
     path: apps/cilium-network-policies/cluster/specht-labs
     namespace: kube-system
     wave: "-1"
   ```

3. Watch what would be dropped, for a few days (CronJobs, backups, renewals
   run rarely):

   ```sh
   kubectl -n kube-system exec ds/cilium -c cilium-agent -- \
     hubble observe --verdict AUDIT --last 1000
   ```

   Each one is a missing relation, port or destination: fix it in the
   catalog, and Backstage updates the pull request. `--flows` on
   `yarn cilium:render` (in SpechtLabs/backstage) shows what the catalog
   allows today.

4. Turn audit mode off (`policyAuditMode: false`). From then on a pod reaches
   only what the catalog says.

Known gaps to look for in step 3:

- cert-checker on `:80` (OCSP and CRL lookups, by names no rule has yet).
- The Alloy scrape rule (`policy/rules.yaml`, `scrape-pods`) allows every
  port: narrow it to the metrics ports the audit shows.
- The control-plane load balancer address (`specht-labs-kubernetes-api` in
  `apps/cluster-api/cluster/specht-labs/catalog-info.yaml`) is pinned as a
  CIDR: it changes if the load balancer is recreated.
