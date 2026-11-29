# Review and merge the policy pull request

Use this when Backstage has opened or updated its pull request against SpechtLabs/k8s-deployment from the branch `backstage/cilium-network-policies`, usually within 90 minutes of a catalog change.

**Before you start:** once the default deny is applied, merging changes what every pod may reach as soon as Argo CD syncs. An allow you remove stops that traffic (or, in audit mode, starts an `AUDIT` alert).

1. Find the pull request.

   ```sh
   gh pr list --repo SpechtLabs/k8s-deployment --head backstage/cilium-network-policies
   ```

   Its title reads like `feat(cilium): render resource:specht-labs network policies (30 policies, 188 flows)`.
2. Read the body.

   ```sh
   gh pr view <number> --repo SpechtLabs/k8s-deployment
   ```

   It counts the flows by where they come from (consumesApi, dependsOn, `cilium-allow`, metrics scraping, rule entities, within an endpoint) and lists warnings under **Problems**. There are no errors in it: Backstage doesn't publish a policy that has any.
3. Read the diff.

   ```sh
   gh pr diff <number> --repo SpechtLabs/k8s-deployment
   ```

   Only `apps/cilium-network-policies/cluster/specht-labs/policies.yaml` changes. Every rule has a comment naming its peer and the catalog fact behind it. Check that each change is one you, or the commit you're shipping, meant. Watch for:

    - a removed `fromEndpoints`/`toEndpoints` block: someone took a relation away, and the traffic it allowed stops;
    - a new `every port: no specht-labs.de/cilium-ports` comment: a destination without ports;
    - a changed `endpointSelector`: an app's labels or namespace changed in the catalog, and its pods might not match any more;
    - a whole new `allow-<kind>-<name>` policy: a new endpoint ([Add an app to the policy](add-an-app-to-the-policy.md)).

4. Compare with a local render if anything is surprising ([Check a policy change locally](check-a-policy-change-locally.md)).
5. Merge it.

   ```sh
   gh pr merge <number> --repo SpechtLabs/k8s-deployment --squash
   ```

6. Watch Argo CD sync it (Application `cilium-network-policies`, once it exists):

   ```sh
   kubectl -n argocd get application cilium-network-policies
   kubectl get ccnp
   ```

## Check it worked

The Application is Synced and Healthy, `kubectl get ccnp` lists the policies of the file, and *Cilium — policy change rejected* doesn't fire. For the change you made, run the check from its how-to (a `hubble observe` on the flow). On Backstage's next hourly run `main` equals the render and the pull request closes, or no new one opens.

## If it didn't

- Don't push to `backstage/cilium-network-policies` or edit the pull request. Backstage builds one commit on top of `main` whenever the render changes and force-pushes the branch to it.
- A conflict on `policies.yaml` means someone changed the file on `main` by hand. Revert that commit; Backstage's next run rebuilds the pull request on top.
- To undo a merged change, revert the catalog change that caused it (not the merge commit), and merge the next pull request. Reverting the merge commit works as an emergency stop, but Backstage opens a pull request that re-applies the change until the catalog says otherwise.
- Argo CD fails to apply a policy, or *Cilium — policy change rejected* fires: see that alert in [Respond to a Cilium alert](respond-to-a-cilium-alert.md#cil-policy-import-failed).
- No pull request appears although the render differs from `main`: look at the policy's **Overview** tab in Backstage (the *Publishing* card shows the last run and its error), or the Backstage logs for `cilium:`. A policy with errors isn't published (`not publishing ... the policy has errors`), and neither is one whose repo isn't in `cilium.allowedRepos`.
