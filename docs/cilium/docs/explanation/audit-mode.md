# Audit mode

`policyAuditMode: true` in the Helm values sets `policy-audit-mode` in `cilium-config`, and every agent then evaluates policy as usual but doesn't drop what policy denies. It forwards the packet and reports the decision with verdict `AUDIT` instead of `DROPPED`. Nothing else changes: drops for other reasons (a full conntrack map, a missing route) still happen.

That's what makes it possible to roll a default deny onto a running cluster. The catalog is the only description of the cluster's traffic, and nobody can be sure it's complete: a backup that runs at 03:00, a renewal every 60 days, a CronJob added last month. Audit mode lets the policy meet real traffic for as long as it takes, and every gap shows up as a verdict instead of an outage.

## What you see in audit mode

- **Hubble flows** with verdict `AUDIT` (`hubble observe --verdict AUDIT`), and policy-verdict events with action audit.
- **`hubble_policy_verdicts_total{action="audit"}`**, per workload pair and direction. The alert *Network policy — default deny would drop traffic* reads this, and it counts a pair's first appearance whole, so a single run of a rare job is enough to fire it.
- **`cilium_policy_endpoint_enforcement_status`** with `enforcement` values starting `audit-`: endpoints whose policy is computed but not enforced. *Endpoints in audit mode* on the network policy dashboard counts them.

`AUDIT` means "the policy would have dropped this". An allowed flow is still `ALLOWED`, so in audit mode the two together give the complete picture of what enforcement would do.

## What isn't audited

Audit mode is about the verdict, not about what the policy puts in the path. The default deny's DNS rule sends every query from pods outside kube-system through the agent's DNS proxy as soon as the policy is applied, audit or not. That's intended (the proxy is how `toFQDNs` learns addresses, and Hubble's DNS metrics only exist because of it), but it means the first step of the rollout already changes how every pod resolves names. The DNS alerts and the DNS SLO are there for that.

## Why the whole cluster, not one namespace

Cilium can also put a single endpoint into audit mode at runtime (`cilium-dbg endpoint config <id> PolicyAuditMode=Enabled`), but that's per agent, per pod, and gone when the pod restarts. The Helm value is in git, applies to every agent, and survives restarts, which is what a week-long rollout needs. The cost is that switching it rolls every agent, twice: on and off.

## Leaving it

Audit mode is a stage, not a setting to keep. While it's on, the policy protects nothing, and `Policy denied` drops can't happen, so *Network policy — denied traffic rising* stays silent. Turn it off once a week passes without a new `AUDIT` pair, and keep the option of turning it back on as the fastest rollback ([Roll out the default deny](../how-to/roll-out-the-default-deny.md#roll-back)).
