# Check a policy change locally

Use this before pushing a catalog change that touches the specht-labs network policy (a relation, a `specht-labs.de/cilium-*` annotation, a rule entity), to see what Backstage will render without waiting for its pull request.

**Before you start:** clones of SpechtLabs/k8s-deployment, SpechtLabs/backstage, SpechtLabs/backstage_resources and cedi/homelab, with `yarn install` done in the backstage clone (its `mise.toml` pins node and yarn). The renderer reads all four, because the catalog spans them: `api:tsidp-oidc` and `resource:tailnet` live in homelab, the Users and Groups in backstage_resources. It reads your working copies, uncommitted and untracked files included.

1. Update the clones you didn't change, so you compare against what Backstage sees:

   ```sh
   for r in SpechtLabs/backstage SpechtLabs/backstage_resources cedi/homelab; do git -C ~/src/gh/$r pull --ff-only; done
   ```

2. Render, with flows, the manifests and the overview:

   ```sh
   cd ~/src/gh/SpechtLabs/backstage
   mise exec -- yarn cilium:render --policy specht-labs --flows \
     --out /tmp/policies.yaml --json /tmp/cilium-overview.json \
     ../k8s-deployment ~/src/gh/cedi/homelab ../backstage_resources
   ```

   `--policy` picks the policy the output and `--out` are about; without it the renderer takes the first by name, which is `labk3s`. For labk3s, `--policy labk3s` and compare with `apps/cilium-network-policies/cluster/labk3s/policies.yaml` in step 3. `--json` always holds every policy. The first line is the summary, `specht-labs network policy: 251 entities, 28 endpoints (24 under the default deny), 188 flows, 30 policies, 2902 lines` on 2026-11-29. Then every endpoint with its selector and flow counts (`(open)` marks the ones in kube-system), then under `flows:` every flow with its ports and reason, then `problems:` if there are any:

   ```text
   flows:
     component:backstage -> resource:backstage-db [tcp:5432]  component:backstage depends on resource:backstage-db
   ```

3. Compare with what's on `main`:

   ```sh
   git -C ~/src/gh/SpechtLabs/k8s-deployment show origin/main:apps/cilium-network-policies/cluster/specht-labs/policies.yaml > /tmp/policies-main.yaml
   diff -u /tmp/policies-main.yaml /tmp/policies.yaml
   ```

   The file is deterministic: the same catalog gives the same bytes, so the diff is exactly what Backstage's pull request will show. Each changed rule has its reason in the comment above it.

## Check it worked

Your flow is in the `flows:` list with the reason you meant, the diff contains only your change, and there's no `error:` line. The command exits 0 without errors, 1 with errors, 2 on bad arguments. Backstage doesn't publish a policy with errors at all, so an error here would also hold back everyone else's changes.

## If it didn't

- `skipped a document in <file>`: a YAML error in that file; Backstage would skip it too.
- `<ref> is defined twice; keeping the first`: the same entity in two places, often a copy in a clone's untracked file.
- `warning: ... consumes api:X, which isn't in the catalog`: a typo in `consumesApis`, or the API lives in a repo you didn't pass.
- To look at one endpoint as Backstage's UI does: `jq '.policies[] | select(.name=="specht-labs") | .endpoints[] | select(.entityRef=="component:default/<name>")' /tmp/cilium-overview.json`, and its flows by id in that policy's `.flows`.
- The render can't tell whether Cilium accepts the manifests. `kubectl apply --dry-run=server -f /tmp/policies.yaml` asks the API server to validate them without applying anything.
