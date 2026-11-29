# Debug "a pod can't reach X"

Use this when a pod on specht-labs times out or gets refused talking to another pod, a Service, the API server or something on the internet, and you suspect the network or the policy.

**Before you start:** kubectl access to specht-labs, a Backstage login, and for step 6 the clones the renderer needs ([Check a policy change locally](check-a-policy-change-locally.md)). Everything below is read-only.

1. Is policy even in play? While the default deny isn't rolled out, nothing is enforced and a failure is not the policy.

   ```sh
   kubectl get ccnp default-deny
   kubectl -n kube-system get cm cilium-config -o jsonpath='{.data.policy-audit-mode}{"\n"}'
   ```

   No `default-deny`: the policy isn't the cause; steps 2 and 3 still show where the connection fails. `true`: audit mode, so nothing gets dropped by policy either, but an `AUDIT` verdict in step 3 tells you the policy would drop it later.
2. Find the source pod's node and agent:

   ```sh
   kubectl -n <namespace> get pod <pod> -o wide
   agent=$(kubectl -n kube-system get pod -l k8s-app=cilium --field-selector spec.nodeName=<node> -o name)
   ```

3. Reproduce the failure while watching ([Watch flows with Hubble](watch-flows-with-hubble.md) has more filters):

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- hubble observe --follow --pod <namespace>/<pod>
   ```

   - `DROPPED` with `Policy denied`: the policy. Note the direction: an egress drop is in the source's policy, an ingress drop in the destination's. For ingress, the drop shows in the destination node's agent; watch there too.
   - `AUDIT`: audit mode let it through; the policy doesn't allow it yet.
   - `DROPPED` with another reason: the datapath. See *Cilium — packets dropped (not policy)* in [Respond to a Cilium alert](respond-to-a-cilium-alert.md#cil-drops-non-policy).
   - `FORWARDED` and still failing: not Cilium's doing. The destination doesn't answer, or something behind it refuses.
   - Nothing at all: wrong node, or the pod never sends (DNS failed first: look for `--protocol dns` flows).
4. See who Cilium thinks the destination is. For a pod or a node IP:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg ip list | grep <ip>
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg identity get <id from hubble>
   ```

   `reserved:remote-node`, `reserved:host`, `reserved:kube-apiserver` and `reserved:world` mean a rule on a pod selector never matches. [Cilium identities you meet here](../explanation/cilium-identities.md) explains the usual surprises (webhooks from `remote-node`, host-network pods).
5. Check what the catalog allows. In Backstage open the source's page: its **Network policy** card lists what it reaches, with ports and the reason. The **Network policy** page in the sidebar has every flow under **Flows** and the endpoint's selector under **Endpoints**; the **Problems** tab lists what the renderer warns about (a destination reached on every port, a consumed API with nowhere to go). Missing flow: [Allow a new flow](allow-a-new-flow.md). Missing endpoint (the app isn't listed at all): [Add an app to the policy](add-an-app-to-the-policy.md).
6. The catalog has it, the cluster doesn't? Compare what's rendered with what's applied:

   ```sh
   gh pr list --repo SpechtLabs/k8s-deployment --head backstage/cilium-network-policies
   kubectl get ccnp <allow-kind-name> -o yaml
   ```

   An open pull request means the change isn't merged ([Review and merge it](review-and-merge-the-policy-pull-request.md)). Rendering your clones (`yarn cilium:render --policy specht-labs --flows`, or `--policy labk3s`) shows the flow as the catalog has it now.
7. For an FQDN destination, check the agent knows the name's addresses:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg fqdn cache list | grep <name>
   ```

   Empty while the pod resolves the name: the query didn't go through the DNS proxy, so `toFQDNs` can't match. Pods outside the default deny (kube-system) only get the proxy if their own policy has an FQDN rule. A name with two labels before the domain (`a.b.example.com`) doesn't match `fqdn:*.example.com`; see [Catalog annotations](../reference/annotations.md#fqdn-patterns).
8. Check the endpoint's policy took effect:

   ```sh
   kubectl -n kube-system exec $agent -c cilium-agent -- cilium-dbg endpoint list
   ```

   The pod's endpoint should be `ready`, with ingress and egress enforcement `Enabled` under the default deny. Anything else: *Cilium — endpoint regeneration failing* in the runbook.

## Check it worked

The same `hubble observe` shows the flow `FORWARDED`, with a policy-verdict `ALLOWED` once the default deny is enforced, and the pod's request succeeds.

## Causes to expect

| Symptom | Cause | Fix |
|---|---|---|
| An admission webhook times out (the API server can't call it) | the API server calls webhooks from its node's `cilium_host` address, which Cilium sees as `remote-node` | `specht-labs.de/cilium-allow: entity:kube-apiserver, entity:remote-node` and the webhook port in `cilium-ports` (as cert-manager, cloudnative-pg, envoy-gateway have) |
| Alloy can't scrape node-exporter, kubelets, Beyla or Cilium's own metrics | those run on the host network: `host` or `remote-node` | rule `cilium:scrape-nodes` (already there) |
| Kubelet probes fail | they don't: traffic from the local host is always allowed | look elsewhere |
| Cluster API can't reach its own cluster | it talks to the control-plane load balancer's public address, which is `world` | the `cidr:` in `api:specht-labs-kubernetes-api`'s `cilium-dst`; update it if the load balancer was recreated |
| `toFQDNs` rule present, flow still dropped | the name was resolved before the DNS proxy saw it, or the pattern has one label too few | restart the client pod; fix the pattern |
| External destinations show as bare IPs in Hubble | the pod's DNS doesn't go through the DNS proxy (no default deny yet) | expected until the rollout |
| A flow allowed "on every port" warning in Backstage | the destination has no `cilium-ports` | add the ports |
