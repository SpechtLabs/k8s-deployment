# Policy pipeline files

Everything between a catalog edit and an enforced rule.

## In this repo

| File | What |
|---|---|
| [`apps/cilium-network-policies/cluster/specht-labs/policy/policy.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/policy/policy.yaml) | the policy entity, `cilium:specht-labs` |
| [`.../policy/rules.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/policy/rules.yaml) | the rule entities |
| [`.../policies.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/policies.yaml) | the rendered CiliumClusterwideNetworkPolicies. Written by Backstage only |
| [`.../kustomization.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/cilium-network-policies/cluster/specht-labs/kustomization.yaml) | `resources: [policies.yaml]`; `policy/` is catalog data, not a resource |
| `apps/*/cluster/specht-labs/catalog-info.yaml`, [`catalog/external.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/catalog/external.yaml) | the entities, their relations and `specht-labs.de/cilium-*` annotations |
| [`apps/backstage/cluster/specht-labs/app-config.cluster.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/apps/backstage/cluster/specht-labs/app-config.cluster.yaml) | the catalog location allowed to define `kind: Cilium`, and `cilium.allowedRepos: [SpechtLabs/k8s-deployment]` |
| [`argo-apps/specht-labs/network.yaml`](https://github.com/SpechtLabs/k8s-deployment/blob/main/argo-apps/specht-labs/network.yaml) | where the `cilium-network-policies` Application goes ([not there yet](../how-to/roll-out-the-default-deny.md)) |

The catalog also reads entities from cedi/homelab (`api:tsidp-oidc`, `resource:tailnet`) and SpechtLabs/backstage_resources (Users and Groups).

## In SpechtLabs/backstage

| Package | What |
|---|---|
| [`plugins/cilium-backend`](https://github.com/SpechtLabs/backstage/tree/main/plugins/cilium-backend) | renders (`graph.ts` reads the flows, `compile.ts` writes the manifests), serves `/api/cilium`, publishes (`publish.ts`), and the `yarn cilium:render` CLI (`cli.ts`) |
| [`plugins/cilium`](https://github.com/SpechtLabs/backstage/tree/main/plugins/cilium) | the `/cilium` page, the Network policy tab on the policy entity, the cards on entity pages |
| [`plugins/catalog-backend-module-cilium`](https://github.com/SpechtLabs/backstage/tree/main/plugins/catalog-backend-module-cilium) | `kind: Cilium`: validation and relations |
| [`plugins/cilium-common`](https://github.com/SpechtLabs/backstage/tree/main/plugins/cilium-common) | the model, the annotations, port, selector and peer syntax |

## Timing

| Step | When |
|---|---|
| Backstage reads `catalog-info.yaml` files (GitHub discovery) | every 30 minutes |
| task `cilium-publish` renders and publishes | every 60 minutes, first run 3 minutes after Backstage starts; DevTools can run it now |
| Argo CD syncs a merged `policies.yaml` | within its poll interval of `main` |
| Agents apply a changed policy | seconds; each affected endpoint regenerates |

## Backstage's API

| Endpoint | Returns |
|---|---|
| `GET /api/cilium/overview` | every policy: endpoints, flows and why, rules, problems, the rendered file, the publish status |
| `GET /api/cilium/policies/default/specht-labs/file` | the manifests |

`yarn cilium:render --json <file>` writes the same overview from local clones.

## Publishing

With `flow: pullRequest`, on each run: if `main` already has the rendered file, close any open pull request and stop. Otherwise build one commit on top of `main` holding the new file and point `backstage/cilium-network-policies` at it in a single ref update, then open or update the pull request (title `feat(cilium): render resource:specht-labs network policies (<n> policies, <m> flows)`). A policy with errors, or a repo outside `cilium.allowedRepos`, isn't published; the policy's Overview tab in Backstage shows why under *Publishing*.
