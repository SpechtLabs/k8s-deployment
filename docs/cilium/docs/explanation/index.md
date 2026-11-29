# Explanation

- [How the catalog becomes the policy](how-the-catalog-becomes-the-policy.md): endpoints, flows from each relation, ports, the manifests, checks and publishing.
- [Why gateways run the other way](why-gateways-run-the-other-way.md): `dependsOn` a Gateway means "exposed through it", so the flow starts at Envoy.
- [Cilium identities you meet here](cilium-identities.md): webhooks from `remote-node`, host-network pods, the local host, the API server's two addresses.
- [Why kube-system stays open](why-kube-system-stays-open.md): the blast radius, and what its endpoints still contribute.
- [Audit mode](audit-mode.md): what it reports, what it doesn't change, why it's cluster-wide.
- [Why these Hubble metric contexts](hubble-metric-contexts.md): the Mimir series limit, and namespaces and workloads instead of pods.
- [labk3s: a policy without an L7 proxy](labk3s-without-an-l7-proxy.md): `fqdn:` as the world, DNS without the proxy, the API server's tailnet VIP, and who depends on the tailnet.
