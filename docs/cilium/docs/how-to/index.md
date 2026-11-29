# How-to guides

When something's wrong:

- [Respond to a Cilium alert](respond-to-a-cilium-alert.md): one section per alert rule and SLO; the rules' `runbook_url` points here.
- [Debug "a pod can't reach X"](debug-a-pod-cant-reach-x.md): from a failing connection to the verdict, the identity and the missing catalog fact.
- [Watch flows with Hubble](watch-flows-with-hubble.md): `hubble observe` in an agent, Hubble UI, the relay.

Changing what's allowed:

- [Allow a new flow](allow-a-new-flow.md): `consumesApis`, `dependsOn`, the annotations or a rule entity, and which one to choose.
- [Add an app to the policy](add-an-app-to-the-policy.md): namespace, selector, ports, metrics ports.
- [Check a policy change locally](check-a-policy-change-locally.md): `yarn cilium:render` from your clones.
- [Review and merge the policy pull request](review-and-merge-the-policy-pull-request.md): Backstage's PR from `backstage/cilium-network-policies`.

Running Cilium:

- [Roll out the default deny](roll-out-the-default-deny.md): audit mode, what to watch, enforcing, rolling back.
- [Upgrade Cilium](upgrade-cilium.md): both clusters, the render diff, dashboards and metric names.
