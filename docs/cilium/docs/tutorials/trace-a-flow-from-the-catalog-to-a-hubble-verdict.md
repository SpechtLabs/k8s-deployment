# Trace a flow from the catalog to a Hubble verdict

Backstage keeps its catalog in a CloudNativePG cluster, `backstage-db`, in the same namespace. This walk follows that one connection, Backstage to PostgreSQL on TCP 5432, from the catalog entry that allows it to the packets Cilium forwards. Everything here reads; nothing changes state. Expect about 20 minutes.

You'll need clones of SpechtLabs/k8s-deployment, SpechtLabs/backstage, SpechtLabs/backstage_resources and cedi/homelab (the renderer reads all four catalogs), `yarn install` done in the backstage clone, kubectl access to specht-labs (`KUBECONFIG=~/.kube/configs/specht-labs`; the k8s-deployment `mise.toml` sets it), and a Backstage login. The paths below assume `~/src/gh/SpechtLabs/` and `~/src/gh/cedi/homelab`.

## 1. Find the catalog fact

```sh
cd ~/src/gh/SpechtLabs/k8s-deployment
grep -n -A12 'name: backstage-db$' apps/backstage/cluster/specht-labs/catalog-info.yaml
```

The Resource `backstage-db` says where its pods are and on which port they're reached:

```yaml
backstage.io/kubernetes-namespace: backstage
backstage.io/kubernetes-label-selector: cnpg.io/cluster=backstage-db
specht-labs.de/cilium-ports: tcp:5432
```

It also `dependsOn` `resource:specht-labs`, the cluster. That line is what makes it an *endpoint* of the policy: something with pods on specht-labs. Now look at the Component `backstage` in the same file: under `dependsOn` it lists `resource:backstage-db`. An endpoint that depends on a Resource with pods reaches those pods, on the Resource's `cilium-ports`. That's the whole rule for this flow.

## 2. Render it

The renderer that Backstage runs every hour also runs from your clones:

```sh
cd ~/src/gh/SpechtLabs/backstage
mise exec -- yarn cilium:render --policy specht-labs --flows \
  ../k8s-deployment ~/src/gh/cedi/homelab ../backstage_resources | grep backstage-db
```

The first matching line is the endpoint, with its selector and flow counts:

```text
  resource:default/backstage-db  backstage/cnpg.io/cluster=backstage-db  in 3 / out 5
```

Among the flows:

```text
  component:backstage -> resource:backstage-db [tcp:5432]  component:backstage depends on resource:backstage-db
  component:cloudnative-pg -> resource:backstage-db [tcp:8000]  rule cilium:cnpg-instances
```

Every flow names its reason. The second one comes from a rule entity, because "the operator talks to its instance manager" isn't one entity using another's API; the relations can't say it.

## 3. Read the rendered rule

```sh
cd ~/src/gh/SpechtLabs/k8s-deployment/apps/cilium-network-policies/cluster/specht-labs
grep -n -A28 'name: allow-resource-backstage-db' policies.yaml
```

The ingress of `allow-resource-backstage-db` starts with:

```yaml
ingress:
  # from component:backstage
  #   component:backstage depends on resource:backstage-db
  - fromEndpoints:
      - matchLabels:
          io.kubernetes.pod.namespace: backstage
          app.kubernetes.io/name: backstage
    toPorts:
      - ports:
          - port: "5432"
            protocol: TCP
```

The comment is the flow's reason from step 2. The selector on `fromEndpoints` is Backstage's own `backstage.io/kubernetes-label-selector`, plus its namespace. The same flow shows up a second time, as egress, in `allow-component-backstage` (`# to resource:backstage-db`): a default deny in both directions needs both ends to allow it.

Both policies set `enableDefaultDeny: {ingress: false, egress: false}`. They only add allows. What turns the deny on is the separate `default-deny` policy at the top of the file.

## 4. Look at it in Backstage

Open the **Network policy** page in Backstage's sidebar and pick the **Endpoints** tab. `resource:backstage-db` is in the list; select it to see its flows in and out with the same reasons. Then open the Resource's own page, [`backstage-db`](https://backstage.k8s.specht-labs.de/catalog/default/resource/backstage-db): its Network policy card lists "What reaches it" and "What it reaches". The **File** tab on the policy page shows the manifests exactly as the pull request carries them.

## 5. Find the agent that sees the flow

Hubble runs in every cilium agent, and each agent sees only the traffic of its own node. Find the node Backstage runs on and that node's agent:

```sh
kubectl -n backstage get pods -l app.kubernetes.io/name=backstage -o wide
kubectl -n kube-system get pod -l k8s-app=cilium \
  --field-selector spec.nodeName=<node from the line above> -o name
```

## 6. Watch the packets

```sh
kubectl -n kube-system exec <agent pod> -c cilium-agent -- \
  timeout 30 hubble observe --follow --from-namespace backstage --to-port 5432
```

Backstage queries its database every second or so, so lines arrive straight away:

```text
Nov 29 00:15:12.775: backstage/backstage-575b76c796-cb8sr:39888 (ID:4419) -> backstage/backstage-db-1:5432 (ID:36853) to-overlay FORWARDED (TCP Flags: ACK, PSH)
```

Read it left to right: source pod and port with its security identity (`ID:4419`), destination pod with its identity, the observation point (`to-overlay`: leaving the node on the VXLAN tunnel, since the database runs elsewhere) and the verdict. `--follow` matters here. The agent keeps 4095 flows, which on a busy worker covers ten or twenty seconds; `--last 1000` would often show nothing.

The identities stand for label sets, not pods. Look one up:

```sh
kubectl -n kube-system exec <agent pod> -c cilium-agent -- cilium-dbg identity get 36853
```

It lists the database pods' labels, `cnpg.io/cluster=backstage-db` and `io.kubernetes.pod.namespace=backstage` among them. Policy matches on exactly those labels, which is why the rendered rule works however many replicas run or wherever they land.

## 7. See what enforcement would change

```sh
kubectl -n kube-system exec <agent pod> -c cilium-agent -- cilium-dbg endpoint list
```

Today every endpoint shows `Disabled` under POLICY ENFORCEMENT, because no policy selects any pod yet, and the flow above is FORWARDED with no policy check at all. Once the default deny is rolled out, the same `hubble observe` with `--type policy-verdict` shows a policy-verdict event for each new connection: `ALLOWED` for this one, and in audit mode `AUDIT` for connections the policy doesn't cover. [Audit mode](../explanation/audit-mode.md) explains the difference.

## Where to go next

You've seen the chain: two annotations and a `dependsOn`, the rendered flow, the rule with its comment, Backstage's views, and the packets with their identities. [How the catalog becomes the policy](../explanation/how-the-catalog-becomes-the-policy.md) covers every relation the renderer reads, and [Allow a new flow](../how-to/allow-a-new-flow.md) is the first real change most people make.
