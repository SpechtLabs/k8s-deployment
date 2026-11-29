# Network policies

The specht-labs network policy (a default deny, rendered by Backstage from the catalog into `apps/cilium-network-policies/cluster/specht-labs/policies.yaml`) is documented with Cilium, in TechDocs:

- In Backstage: <https://backstage.k8s.specht-labs.de/docs/default/component/cilium/>
- In this repo: [`docs/cilium/docs/`](cilium/docs/index.md)

Where to go from here:

- Rolling out the default deny (audit mode, enforcing, rolling back): [Roll out the default deny](cilium/docs/how-to/roll-out-the-default-deny.md)
- Turning the default deny off in an emergency: [Break-glass](cilium/docs/how-to/roll-out-the-default-deny.md#break-glass)
- Allowing a flow: [Allow a new flow](cilium/docs/how-to/allow-a-new-flow.md)
- How the catalog turns into the policy: [How the catalog becomes the policy](cilium/docs/explanation/how-the-catalog-becomes-the-policy.md)
- Alerts: [Respond to a Cilium alert](cilium/docs/how-to/respond-to-a-cilium-alert.md)

Change the catalog, not `policies.yaml`.
