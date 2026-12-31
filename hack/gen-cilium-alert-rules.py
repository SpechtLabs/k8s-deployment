#!/usr/bin/env python3
"""Generate the Cilium alert rule files for both clusters, in the style of grafanaalertrules-platform.yaml.

Run: python3 hack/gen-cilium-alert-rules.py [out-dir]
  out-dir defaults to apps/grafana-operator/cluster/specht-labs and gets
  grafanaalertrules-cilium.yaml         specht-labs (mimir-spechtlabs)
  grafanaalertrules-cilium-labk3s.yaml  labk3s (mimir-homelab)
Edit this, not the YAML. Runbook: docs/cilium, how-to/respond-to-a-cilium-alert.md,
one section per base uid.

The same rules, uids and runbook anchors for both clusters. labk3s's rules get
uid suffix -lab, "(labk3s)" in the title, a labk3s summary, and leave out what
can't exist there (hubble-relay, cilium-envoy, the DNS proxy).
"""
import sys
import textwrap

RUNBOOK = "https://backstage.k8s.specht-labs.de/docs/default/component/cilium/how-to/respond-to-a-cilium-alert/#"


class Cluster:
    def __init__(self, name, ds, lab):
        self.name = name
        self.ds = ds
        self.lab = lab
        self.C = f'cluster="{name}"'
        self.KS = f'cluster="{name}", namespace="kube-system"'
        # Nodes tainted node.kubernetes.io/out-of-service are down on purpose
        # (dead hardware waiting for parts: clusterpi-worker3 on labk3s,
        # 2026-11-29), as in grafanaalertrules-labk3s.yaml.
        self.OOS_NODES = f'max by (node) (kube_node_spec_taint{{{self.C}, key="node.kubernetes.io/out-of-service"}})'
        self.OOS = f'scalar(count({self.OOS_NODES}) or vector(0))'
        # Nodes excused from the agent and peer rules: NotReady (the node
        # alert's) or out of service. Per node (max by), so two
        # kube-state-metrics instances (a rollout) count a node once.
        self.NOTREADY = (
            f'scalar(count(max by (node) (kube_node_status_condition{{{self.C}, condition="Ready", status="true"}}) == 0 '
            f'or {self.OOS_NODES}) or vector(0))'
        )


SL = Cluster("specht-labs", "mimir-spechtlabs", False)
LAB = Cluster("labk3s", "mimir-homelab", True)

PAIR = "source_namespace, source, destination_namespace, destination, direction"
SRC = '{{ with $labels.source_namespace }}{{ . }}/{{ end }}{{ or $labels.source "unknown" }}'
DST = '{{ with $labels.destination_namespace }}{{ . }}/{{ end }}{{ or $labels.destination "unknown" }}'
AGENT = ('`kubectl -n kube-system exec $(kubectl -n kube-system get pod -l k8s-app=cilium '
         '--field-selector spec.nodeName={{ $labels.node }} -o name) -c cilium-agent -- ')


def q(s):
    """Single-quoted YAML scalar."""
    return "'" + s.replace("'", "''") + "'"


def rule(cl, uid, title, sev, service, for_, expr, op, thr, summary, desc, rng=600,
         nodata="OK", execerr="KeepLast", comment=None, category="health"):
    if cl.lab:
        ruid = uid + "-lab"
        title = title.replace("Cilium — ", "Cilium (labk3s) — ").replace("Network policy — ", "Network policy (labk3s) — ")
        summary = "labk3s: " + summary
    else:
        ruid = uid
    assert len(ruid) <= 40, ruid
    out = []
    out.append(f"  - uid: {ruid}")
    out.append(f"    title: {title}")
    out.append("    condition: B")
    out.append(f"    for: {for_}")
    out.append(f"    noDataState: {nodata}")
    out.append(f"    execErrState: {execerr}")
    out.append("    labels:")
    out.append(f"      severity: {sev}")
    out.append(f"      service: {service}")
    out.append(f"      category: {category}")
    out.append(f"      cluster: {cl.name}")
    out.append("    annotations:")
    out.append(f"      runbook_url: {RUNBOOK}{uid}")
    out.append(f"      summary: {q(summary)}")
    out.append(f"      description: {q(desc)}")
    out.append("    data:")
    out.append("    - refId: A")
    out.append("      relativeTimeRange:")
    out.append(f"        from: {rng}")
    out.append("        to: 0")
    out.append(f"      datasourceUid: {cl.ds}")
    out.append("      model:")
    out.append("        datasource:")
    out.append("          type: prometheus")
    out.append(f"          uid: {cl.ds}")
    out.append("        editorMode: code")
    out.append("        expr: |-")
    body = textwrap.dedent(expr).strip("\n")
    if comment:
        body = "\n".join(("# " + l).rstrip() for l in comment.strip().splitlines()) + "\n" + body
    for line in body.splitlines():
        out.append(("          " + line).rstrip())
    out.append("        instant: true")
    out.append("        intervalMs: 1000")
    out.append("        maxDataPoints: 43200")
    out.append("        range: false")
    out.append("        refId: A")
    out.append("    - refId: B")
    out.append("      relativeTimeRange:")
    out.append(f"        from: {rng}")
    out.append("        to: 0")
    out.append("      datasourceUid: __expr__")
    out.append("      model:")
    out.append("        type: threshold")
    out.append("        datasource:")
    out.append("          type: __expr__")
    out.append("          uid: __expr__")
    out.append("        expression: A")
    out.append("        conditions:")
    out.append("        - type: query")
    out.append("          evaluator:")
    out.append(f"            type: {op}")
    out.append("            params:")
    out.append(f"            - {thr}")
    out.append("          operator:")
    out.append("            type: and")
    out.append("          query:")
    out.append("            params:")
    out.append("            - A")
    out.append("          reducer:")
    out.append("            type: last")
    out.append("            params: []")
    out.append("        refId: B")
    return "\n".join(out)


def group(name, rules, interval):
    head = f"""apiVersion: grafana.integreatly.org/v1beta1
kind: GrafanaAlertRuleGroup
metadata:
  name: {name}
spec:
  instanceSelector:
    matchLabels:
      dashboards: grafana-cloud
  folderRef: kubernetes-platform
  name: {name}
  interval: {interval}
  rules:"""
    return head + "\n" + "\n".join(rules)


HEADER_SL = """\
# specht-labs CILIUM HEALTH TARGETS: the stateful half of Cilium monitoring, the
# part no SLO can see (an SLO is a ratio of events; a dead agent, a full BPF map
# or a partitioned node produces none). Two groups, both Grafana-managed rules
# on the spechtlabs Mimir tenant over PDC, in Kubernetes Platform:
#   specht-labs-cilium         agents, operator, relay, node-to-node health,
#                              policy engine, BPF maps, drops, the DNS proxy
#   specht-labs-cilium-policy  the default-deny rollout (docs/network-policies.md):
#                              AUDIT verdicts in audit mode, rising policy
#                              drops per workload pair once it is enforced
# Generated, with labk3s's twin grafanaalertrules-cilium-labk3s.yaml, by
# hack/gen-cilium-alert-rules.py: edit that and rerun it, not this file.
# Sources: kube-state-metrics (every query on it checked against
# mimir-spechtlabs on 2026-11-29, none firing), and Cilium's own metrics: the
# agent :9962 (cilium_*) and Hubble :9965 (hubble_*), scraped by Alloy through
# the chart's ServiceMonitors, whose relabeling adds `node`. The Cilium names
# and label values are from Cilium 1.20.5 (source, the vendored dashboards, a
# live agent's `cilium-dbg metrics list`); they weren't in Mimir yet when this
# was written. So every rule on them has noDataState OK and stays quiet until
# they arrive, and "metrics stopped" only fires for series seen in the last day.
# hubble_policy_verdicts_total and hubble_dns_* only appear once policies select
# pods and the DNS proxy runs (the default deny), so those rules wait for that.
# Every query selects cluster="specht-labs", and the rules carry a cluster label.
# The agent on node N, for the commands in the descriptions (`ds/cilium` picks
# an arbitrary agent, and `hubble observe` in it only sees its own node):
#   kubectl -n kube-system get pod -l k8s-app=cilium --field-selector spec.nodeName=N -o name
# Not here, on purpose: crash-looping pods in general and NotReady nodes
# (grafanaalertrules-platform.yaml), identity count (no baseline; what it
# breaks is the policy map, which is alerted on). Severity critical (pages via
# Grafana IRM) only for a broken cluster network: a third of the agents down,
# or 3+ agents failing to reach more peers than there are NotReady nodes.
# Routing: grafananotificationpolicy.yaml.
# Evaluated every 2m (health) and 5m (policy: [1h] and 1d windows), not every
# minute: Mimir's queriers queue when every group evaluates at once. A `for`
# that isn't a multiple of the interval ends at the next evaluation after it
# (5m pends 6m, 15m 16m); "fires at once" means within one interval.
"""

HEADER_LAB = """\
# labk3s CILIUM HEALTH TARGETS: the rules of grafanaalertrules-cilium.yaml
# (specht-labs) for the homelab k3s cluster. Generated with it by
# hack/gen-cilium-alert-rules.py: edit that and rerun it, not this file.
# Two groups, Grafana-managed, on the homelab Mimir tenant
# (mimir-homelab, where labk3s's Alloy ships with cluster="labk3s"), in
# Kubernetes Platform like labk3s-platform:
#   labk3s-cilium         agents, operator, node-to-node health, policy engine,
#                         BPF maps, drops
#   labk3s-cilium-policy  the default deny: AUDIT verdicts in audit mode,
#                         rising policy drops per workload pair once enforced
# uids are specht-labs's with -lab; titles say (labk3s), so the two clusters'
# alerts don't group together (grouping is by folder and alert name), and the
# rules carry cluster: labk3s. runbook_url points at the same section as the
# specht-labs rule (the base uid): one runbook, with labk3s notes where the
# checks differ.
# labk3s runs Cilium as the CNI only (apps/cilium/cluster/labk3s/helm-values.yaml):
# kube-proxy stays, no Envoy, no L7 or DNS proxy, Hubble in the agent without
# relay or UI, one operator replica, VXLAN between the nodes' tailnet addresses
# over tailscale0. So these specht-labs rules are left out: hubble-relay down
# (no relay), DNS proxy failing and DNS answers failing (no DNS proxy:
# hubble_dns_* and cilium_proxy_* never exist), and cilium-envoy is dropped from
# the DaemonSet and restart rules. No rule counts nodes: the DaemonSet rules
# compare desired with ready, so nodes that join (the blades, 2026-11-29: three
# k3s servers with embedded etcd, nine nodes) are covered as they come.
# The Cilium metrics weren't in mimir-homelab yet when this was written
# (2026-11-29); every rule on them has noDataState OK, and "metrics stopped"
# only fires for series seen in the last day, so nothing fires before they
# flow. Every query was checked against mimir-homelab that day, none firing.
# The agent on node N: kubectl -n kube-system get pod -l k8s-app=cilium
# --field-selector spec.nodeName=N -o name, with KUBECONFIG=~/.kube/configs/labk3s.
# NotReady nodes and crash-looping pods in general are grafanaalertrules-labk3s.yaml's.
# Critical (pages) only for a broken cluster network: 3 of the 5 agents down,
# or 3+ agents failing to reach more peers than there are NotReady nodes.
# Evaluated every 2m (health) and 5m (policy: [1h] and 1d windows), not every
# minute: Mimir's queriers queue when every group evaluates at once. A `for`
# that isn't a multiple of the interval ends at the next evaluation after it
# (5m pends 6m, 15m 16m); "fires at once" means within one interval.
"""


def health(cl):
    C, KS, NOTREADY, lab = cl.C, cl.KS, cl.NOTREADY, cl.lab
    values = "apps/cilium/cluster/labk3s/helm-values.yaml" if lab else "apps/cilium/base/helm-values.yaml"
    rules = []
    rules.append(rule(
        cl, "cil-metrics-stopped", "Cilium — metrics stopped", "warning", "cilium", "15m",
        f"""
        (
          label_replace(
            count by (node) (last_over_time(cilium_version{{{C}}}[1d]))
              unless on (node) count by (node) (cilium_version{{{C}}}),
            "metrics", "agent", "", "")
          or
          label_replace(
            count by (node) (last_over_time(hubble_flows_processed_total{{{C}}}[1d]))
              unless on (node) count by (node) (hubble_flows_processed_total{{{C}}}),
            "metrics", "hubble", "", "")
        )
        and on (node) kube_node_info{{{C}}}
        unless on (node) {cl.OOS_NODES}
        """,
        "gt", 0,
        "Cilium {{ $labels.metrics }} metrics from {{ $labels.node }} stopped arriving",
        "The Cilium {{ $labels.metrics }} metrics of node {{ $labels.node }} (agent :9962, Hubble :9965) "
        f"were in {cl.ds} in the last day and haven't been for 15m, and the node still exists. "
        "Every Cilium rule here treats NoData as OK, so they are blind for that node meanwhile. "
        "Check the agent pod on the node is Running, the ServiceMonitors "
        "(`kubectl -n kube-system get servicemonitor cilium-agent hubble`) and Alloy (monitoring ns). "
        "Only metrics seen in the last day count: silent before the metrics are first deployed, "
        "and fires for a day if they are turned off on purpose.",
        rng=86400,
        comment="Per node, and only nodes that still exist and aren't out of service: a\n"
                "replaced node's series stay in the 1d window. Silent until the metrics have\n"
                "arrived once.",
    ))
    if lab:
        rules.append(rule(
            cl, "cil-agents-not-ready", "Cilium — agent not ready on every node", "warning", "cilium", "10m",
            f"""
            (
              max(kube_daemonset_status_desired_number_scheduled{{{KS}, daemonset="cilium"}})
              - max(kube_daemonset_status_number_ready{{{KS}, daemonset="cilium"}})
            )
            - {NOTREADY}
            """,
            "gt", 0,
            '{{ printf "%.0f" $values.A.Value }} cilium agent pod(s) not ready on Ready nodes',
            "DaemonSet kube-system/cilium has had fewer ready pods than nodes for 10m, not counting "
            "NotReady nodes (labk3s — node NotReady's alert) or ones tainted node.kubernetes.io/out-of-service "
            "(kube-state-metrics). "
            "A node without a ready agent starts no new pods (no CNI) and stops getting policy and identity "
            "updates. A rollout takes 2 at a time; a Pi 4 needs a minute or two per agent. "
            "`kubectl -n kube-system get pods -l k8s-app=cilium -o wide`, then that pod's events and "
            "`kubectl -n kube-system logs <pod> --previous`: CrashLoopBackOff, OOMKilled at the 512Mi limit "
            f"({values}; worker3 and worker4 have 2 GB), Pending (the image pull on a Pi). "
            "No cilium-envoy on labk3s.",
            comment="NotReady and out-of-service nodes subtracted: a dead node is lab-node-not-ready.",
        ))
    else:
        rules.append(rule(
            cl, "cil-agents-not-ready", "Cilium — agent not ready on every node", "warning", "cilium", "10m",
            f"""
            (
              max by (daemonset) (kube_daemonset_status_desired_number_scheduled{{{KS}, daemonset=~"cilium|cilium-envoy"}})
              - max by (daemonset) (kube_daemonset_status_number_ready{{{KS}, daemonset=~"cilium|cilium-envoy"}})
            )
            - {NOTREADY}
            """,
            "gt", 0,
            '{{ printf "%.0f" $values.A.Value }} {{ $labels.daemonset }} pod(s) not ready on Ready nodes',
            "DaemonSet kube-system/{{ $labels.daemonset }} has had fewer ready pods than nodes for 10m, not "
            "counting NotReady or out-of-service nodes (kube-state-metrics; a NotReady node is Node NotReady's alert). A node "
            "without a ready cilium agent starts no new pods (no CNI) and stops "
            "getting policy, service and identity updates; without cilium-envoy, L7 policy and visibility fail "
            "on that node. A rollout takes 2 at a time, for under a minute each. "
            "`kubectl -n kube-system get pods -l k8s-app={{ $labels.daemonset }} -o wide`, then that pod's "
            "events and `kubectl -n kube-system logs <pod> --previous`: CrashLoopBackOff, OOMKilled at the "
            "memory limit (apps/cilium/base/helm-values.yaml), or Pending (node resources).",
            comment="NotReady and out-of-service nodes subtracted: a dead node is pf-node-not-ready.",
        ))
    if lab:
        down_desc = (
            "At least 3 of the 5 nodes (not counting out-of-service ones) have had no ready cilium agent for 5m: more than the rollout's "
            "maxUnavailable of 2, so not an upgrade. Pods there can't start, and policy and identity "
            "changes don't reach them: the cluster network is breaking. Check `kubectl get nodes -o wide` "
            "first (a power or switch problem takes several Pis at once); then "
            "`kubectl -n kube-system get pods -l k8s-app=cilium -o wide` and the agents' logs. "
            "`kubectl -n kube-system exec ds/cilium -c cilium-agent -- cilium-dbg status` in a ready agent "
            "shows the cluster view. KUBECONFIG=~/.kube/configs/labk3s."
        )
    else:
        down_desc = (
            "At least 3 of the 9 nodes have had no ready cilium agent for 5m: more than the rollout's "
            "maxUnavailable of 2, so not an upgrade. Pods there can't start, and policy, service and "
            "identity changes don't reach them: the cluster network is breaking. Three nodes is also "
            "a whole Hetzner location (fsn/hel/nbg), so check `kubectl get nodes -o wide` first; then "
            "`kubectl -n kube-system get pods -l k8s-app=cilium -o wide` and the agents' logs. "
            "`kubectl -n kube-system exec ds/cilium -c cilium-agent -- cilium-dbg status` in a ready agent "
            "shows the cluster view."
        )
    rules.append(rule(
        cl, "cil-agents-down", "Cilium — many agents down", "critical", "cilium", "5m",
        f"""
        max(kube_daemonset_status_desired_number_scheduled{{{KS}, daemonset="cilium"}})
        - max(kube_daemonset_status_number_ready{{{KS}, daemonset="cilium"}})
        - {cl.OOS}
        """,
        "gt", 2,
        '{{ printf "%.0f" $values.A.Value }} of the cilium agents are not ready',
        down_desc,
        comment="Out-of-service nodes (taint node.kubernetes.io/out-of-service) don't count;\n"
                "NotReady ones do: three nodes down at once is what this pages for.",
    ))
    containers = "cilium-agent" if lab else "cilium-agent|cilium-envoy"
    if lab:
        restart_desc = (
            "A cilium-agent container restarted in the last hour (no baseline on labk3s yet; a rollout "
            "replaces pods and doesn't count). While the agent restarts, its node's endpoints are restored "
            "and new pods there wait for the CNI. OOMKilled: the 512Mi limit in "
            f"{values} is too small for the policy state, or the node (worker3 and worker4 have 2 GB) "
            "ran out of memory. Otherwise `kubectl -n kube-system logs {{ $labels.pod }} -c {{ $labels.container }} "
            "--previous`. cilium-operator is left out: it exits whenever it loses its leader lease; "
            "labk3s — pod restarting repeatedly covers it."
        )
    else:
        restart_desc = (
            "A {{ $labels.container }} container restarted in the last hour (none in the 7 days to "
            "2026-11-29; a rollout replaces pods and doesn't count). While the agent restarts, its node's "
            "endpoints are restored and the DNS proxy restarts, so toFQDNs connections can stall. "
            "OOMKilled: the memory limit in apps/cilium/base/helm-values.yaml is too small for the policy "
            "and FQDN state. Otherwise `kubectl -n kube-system logs {{ $labels.pod }} -c {{ $labels.container }} "
            "--previous`. cilium-operator is left out: it exits whenever it loses its leader lease "
            "(6 restarts by 2026-11-29); Pod restarting repeatedly covers it."
        )
    rules.append(rule(
        cl, "cil-agent-restarted", "Cilium — agent restarted", "warning", "cilium", "0s",
        f"""
        (
          (
            max by (namespace, pod, uid, container) (increase(kube_pod_container_status_restarts_total{{{KS}, container=~"{containers}"}}[1h]))
            * on (uid, container) group_left (reason)
            max by (uid, container, reason) (kube_pod_container_status_last_terminated_reason{{{KS}}} == 1)
          )
          or
          (
            max by (namespace, pod, uid, container) (increase(kube_pod_container_status_restarts_total{{{KS}, container=~"{containers}"}}[1h]))
            unless on (uid, container)
            kube_pod_container_status_last_terminated_reason{{{KS}}} == 1
          )
        )
        and on (uid, container) kube_pod_container_info{{{KS}}}
        """,
        "gt", 0.5,
        '{{ $labels.pod }} ({{ $labels.container }}) restarted, last: {{ or $labels.reason "unknown" }}',
        restart_desc,
        rng=3600,
        comment=("Agent only (no Envoy on labk3s): cilium-operator restarts when it loses its leader lease.\n"
                 if lab else
                 "Agent and envoy only: cilium-operator restarts when it loses its leader lease.\n")
        + "max by: two kube-state-metrics instances (a rollout) must not double the count.",
    ))
    rules.append(rule(
        cl, "cil-operator-down", "Cilium — operator down", "warning", "cilium", "5m",
        f'max(kube_deployment_status_replicas_available{{{KS}, deployment="cilium-operator"}})',
        "lt", 1,
        "No cilium-operator replica is available",
        "Deployment kube-system/cilium-operator has had no available replica for 5m "
        + ("(1 on labk3s: with ipam kubernetes it only garbage-collects). " if lab else "(2 normally). ")
        + "Traffic keeps flowing, but CiliumIdentity and CiliumEndpoint garbage collection, policy "
        "status and node bookkeeping stop, and stale identities pile up in the policy maps. "
        "`kubectl -n kube-system get pods -l io.cilium/app=operator -o wide`, "
        "`kubectl -n kube-system logs deploy/cilium-operator`.",
    ))
    if not lab:
        rules.append(rule(
            cl, "cil-relay-down", "Cilium — hubble-relay down", "warning", "cilium", "15m",
            f'max(kube_deployment_status_replicas_available{{{KS}, deployment="hubble-relay"}})',
            "lt", 1,
            "hubble-relay is unavailable",
            "Deployment kube-system/hubble-relay has had no available replica for 15m. Hubble UI and "
            "cluster-wide flow queries don't work, which is what the audit-mode review needs. The Hubble "
            "metrics (and the policy alerts here) come from each agent and keep working. "
            "`kubectl -n kube-system logs deploy/hubble-relay`: usually it can't reach the agents' Hubble "
            "peer service (:4244, TLS).",
        ))
    if lab:
        unreach_desc = (
            "The cilium-health probes from {{ $labels.node }} have failed to more peers than there are "
            "NotReady or out-of-service nodes for 10m (a node that is down is labk3s — node NotReady's alert, not this). "
            "labk3s's VXLAN runs between the nodes' tailnet addresses over tailscale0. nodes: the peer's "
            "tailnet address (tailscaled on either node, or the tailnet grant between tag:k3s-node, "
            "SpechtLabs/homelab). health endpoints: the peer's health endpoint through the VXLAN tunnel "
            "(udp 8472 over the tailnet, MTU 1280). Pods on {{ $labels.node }} can't reach some pods elsewhere. "
            + AGENT + "cilium-health status --probe` lists the peers and which probe fails; "
            "`tailscale status` on the node shows whether the peer is connected (direct or DERP)."
        )
    else:
        unreach_desc = (
            "The cilium-health probes from {{ $labels.node }} have failed to more peers than there are "
            "NotReady nodes for 10m (a node that is down is Node NotReady's alert, not this). nodes: the "
            "peer's node IP, over the host network (Hetzner network, firewall). health endpoints: the "
            "peer's health endpoint on the pod network (routing between nodes). Pods on {{ $labels.node }} "
            "can't reach some pods elsewhere. " + AGENT + "cilium-health status --probe` lists the peers "
            "and which probe fails; `cilium-dbg status --verbose` in the same agent."
        )
    rules.append(rule(
        cl, "cil-nodes-unreachable", "Cilium — peers unreachable", "warning", "cilium", "10m",
        f"""
        label_replace(
          max by (node) (cilium_unreachable_nodes{{{C}}})
            > {NOTREADY},
          "target", "nodes", "", "")
        or
        label_replace(
          max by (node) (cilium_unreachable_health_endpoints{{{C}}})
            > {NOTREADY},
          "target", "health endpoints", "", "")
        """,
        "gt", 0,
        "Cilium on {{ $labels.node }} can't reach {{ printf \"%.0f\" $values.A.Value }} {{ $labels.target }}",
        unreach_desc,
        comment="More unreachable peers than NotReady or out-of-service nodes: a dead node is "
                + ("lab-node-not-ready." if lab else "pf-node-not-ready."),
    ))
    if lab:
        part_desc = (
            "At least 3 of the 5 agents have failed their cilium-health probes to more peers than there "
            "are NotReady nodes for 5m: traffic between nodes is failing while Kubernetes still sees the "
            "nodes as fine. The Pis share one LAN, but their VXLAN runs over the tailnet: suspect "
            "tailscaled on the nodes and the tailnet policy (the tag:k3s-node grant, SpechtLabs/homelab) "
            "first. `cilium-health status --probe` in two of the affected agents shows which peers each "
            "misses (see Cilium (labk3s) — peers unreachable); `tailscale status` on a node."
        )
    else:
        part_desc = (
            "At least 3 agents have failed their cilium-health probes to more peers than there are "
            "NotReady nodes for 5m: traffic between nodes is failing while Kubernetes still sees the "
            "nodes as fine. The nodes sit in three Hetzner locations (fsn/hel/nbg): suspect the network "
            "between them first. `cilium-health status --probe` in two of the affected agents shows which "
            "peers each misses (see Cilium — peers unreachable for the node names); `kubectl get nodes "
            "-o wide` for their addresses."
        )
    rules.append(rule(
        cl, "cil-network-partition", "Cilium — agents can't reach their peers", "critical", "cilium", "5m",
        f"""
        count(
          max by (node) (cilium_unreachable_nodes{{{C}}})
            > {NOTREADY}
          or
          max by (node) (cilium_unreachable_health_endpoints{{{C}}})
            > {NOTREADY}
        )
        """,
        "gt", 2,
        '{{ printf "%.0f" $values.A.Value }} cilium agents can\'t reach their peers',
        part_desc,
    ))
    rules.append(rule(
        cl, "cil-controllers-failing", "Cilium — controllers failing", "warning", "cilium", "15m",
        f"max by (node) (cilium_controllers_failing{{{C}}})",
        "gt", 0,
        "Cilium on {{ $labels.node }} has {{ printf \"%.0f\" $values.A.Value }} failing controller(s)",
        "Agent controllers (the reconcile loops: endpoint and identity sync, ipcache, CRD writes) have "
        "kept failing on {{ $labels.node }} for 15m, so that agent's view of the cluster is going stale. "
        + AGENT + "cilium-dbg status --all-controllers` names them and their last error; it usually "
        "points at the API server or a CRD the agent can't write."
        + (" On labk3s the agents reach the API through svc:labk3s (labk3s.sphinx-map.ts.net:6443), "
           "so a tailnet problem on the node shows up here too." if lab else ""),
    ))
    rules.append(rule(
        cl, "cil-endpoint-regen-failing", "Cilium — endpoint regeneration failing", "warning", "cilium", "15m",
        f'sum by (node) (increase(cilium_endpoint_regenerations_total{{{C}, outcome="fail"}}[15m]))',
        "gt", 0,
        "Endpoint regeneration keeps failing on {{ $labels.node }}",
        "Endpoints on {{ $labels.node }} have failed to regenerate (compute their policy and load "
        "their BPF programs and maps) in every 15m window for 15m. A failed endpoint keeps its old "
        "policy: a new allow rule doesn't take effect there, and new pods may get no traffic. "
        + AGENT + "cilium-dbg endpoint list` (state not-ready or regenerating), then "
        "`cilium-dbg endpoint get <id>` for the error. A full policy map (BPF policy map almost full) "
        "is the usual cause once the default deny is in.",
    ))
    rules.append(rule(
        cl, "cil-endpoints-not-ready", "Cilium — endpoints stuck not ready", "warning", "cilium", "15m",
        f'sum by (node, endpoint_state) (cilium_endpoint_state{{{C}, endpoint_state!~"ready|disconnecting|disconnected"}})',
        "gt", 0,
        "{{ printf \"%.0f\" $values.A.Value }} endpoint(s) on {{ $labels.node }} stuck in {{ $labels.endpoint_state }}",
        "Endpoints (pods) on {{ $labels.node }} have been in state {{ $labels.endpoint_state }} for 15m; "
        "regeneration normally takes seconds. waiting-for-identity: the agent can't get a security "
        "identity (API server, CiliumIdentity CRD). waiting-to-regenerate, regenerating: regeneration "
        "is queued behind a slow or failing one (see endpoint regeneration failing). restoring: the "
        "agent restarted and can't restore it. " + AGENT + "cilium-dbg endpoint list`.",
    ))
    if lab:
        import_desc = (
            "Agents failed to apply a policy {{ $labels.operation }} from {{ $labels.source }} in the last "
            "30m ({{ printf \"%.0f\" $values.A.Value }} failures summed over all agents). The change doesn't "
            "take effect: under the default deny, a rejected allow policy means that traffic stays dropped. "
            "On labk3s, l7Proxy is off: a rule with an L7 section (rules.dns, rules.http) can't be enforced "
            "there, so check first that the render still has the policy entity's spec.l7Proxy: false (no "
            "DNS rule, no toFQDNs). Otherwise a rule the CRD schema accepts but Cilium can't use (selector, "
            "port range). "
            "`kubectl -n kube-system logs ds/cilium -c cilium-agent --since 1h | grep -i policy` and "
            "`kubectl get ccnp,cnp -A`. For the Backstage-rendered ones (apps/cilium-network-policies), fix "
            "the catalog or the renderer, not the file."
        )
    else:
        import_desc = (
            "Agents failed to apply a policy {{ $labels.operation }} from {{ $labels.source }} in the last "
            "30m ({{ printf \"%.0f\" $values.A.Value }} failures summed over all agents). The change doesn't "
            "take effect: under the default deny, a rejected allow policy means that traffic stays dropped. "
            "Usually a rule the CRD schema accepts but Cilium can't use (selector, port range, FQDN pattern). "
            "`kubectl -n kube-system logs ds/cilium -c cilium-agent --since 1h | grep -i policy` and "
            "`kubectl get ccnp,cnp -A`. For the Backstage-rendered ones (apps/cilium-network-policies), fix "
            "the catalog or the renderer, not the file."
        )
    rules.append(rule(
        cl, "cil-policy-import-failed", "Cilium — policy change rejected", "warning", "cilium", "0s",
        f'sum by (source, operation) (increase(cilium_policy_change_total{{{C}, outcome="fail"}}[30m]))',
        "gt", 0,
        "Cilium rejected a network policy {{ $labels.operation }} from {{ $labels.source }}",
        import_desc,
        rng=1800,
    ))
    rules.append(rule(
        cl, "cil-policy-map-pressure", "Cilium — BPF policy map almost full", "warning", "cilium", "15m",
        f'max by (node, map_name) (cilium_bpf_map_pressure{{{C}, map_name=~".*policy.*"}})',
        "gt", 0.8,
        "Policy map {{ $labels.map_name }} on {{ $labels.node }} is {{ humanizePercentage $values.A.Value }} full",
        "A per-endpoint BPF policy map on {{ $labels.node }} has been over 80% full for 15m (16384 "
        "entries by default, bpf.policyMapMax). It holds one entry per identity and port the "
        "endpoint's policy allows, so broad toFQDNs/toCIDR rules and identity churn fill it. When it "
        "is full the endpoint can't regenerate and newly allowed peers stay dropped. " + AGENT +
        "cilium-dbg bpf policy get --all` shows what fills it (the number at the end of the map name is "
        "the endpoint id). Narrow the policy, or raise bpf.policyMapMax in "
        f"{values}. Reported only above 10% (policyMapPressureMetricsThreshold).",
    ))
    rules.append(rule(
        cl, "cil-bpf-map-pressure", "Cilium — BPF map almost full", "warning", "cilium", "15m",
        f'max by (node, map_name) (cilium_bpf_map_pressure{{{C}, map_name!~".*policy.*"}})',
        "gt", 0.9,
        "BPF map {{ $labels.map_name }} on {{ $labels.node }} is {{ humanizePercentage $values.A.Value }} full",
        "BPF map {{ $labels.map_name }} on {{ $labels.node }} has been over 90% full for 15m. ct*: "
        "connection tracking; when full, new connections are dropped (drop reason CT: Map insertion "
        "failed): raise bpf.ctTcpMax/bpf.ctAnyMax or bpf.mapDynamicSizeRatio. lb*: service maps "
        "(bpf.lbMapMax). ipcache: one entry per IP the agent knows. " + AGENT + "cilium-dbg map list` "
        "shows each map's size and entries."
        + (f" Settings in {values}; bpf.mapDynamicSizeRatio sizes maps by node memory, so the 2 GB "
           "Pis (worker3, worker4) get the smallest." if lab else ""),
    ))
    if lab:
        drops_desc = (
            "The datapath on {{ $labels.node }} has dropped over 0.5 packets/s for 15m for a reason other "
            "than policy. Left out, as on specht-labs: Stale or unroutable IP (pod churn), Unsupported L3 "
            "protocol (IPv6), and IGMP/Multicast handled and Punt to proxy, which aren't drops; labk3s's "
            "own background wasn't measured yet. Policy drops are the labk3s-cilium-policy rules. "
            "CT: Map insertion failed: see BPF map almost full. FIB lookup failed, No tunnel/encapsulation "
            "endpoint: the VXLAN between the nodes' tailnet addresses (see peers unreachable). Service "
            "backend not found: a Service without ready endpoints. "
            + AGENT + "hubble observe --verdict DROPPED --last 200` shows the flows and their "
            "namespaces (no hubble-relay on labk3s, so one agent at a time)."
        )
    else:
        drops_desc = (
            "The datapath on {{ $labels.node }} has dropped over 0.5 packets/s for 15m for a reason other "
            "than policy. Left out as background on this cluster: Stale or unroutable IP (pod churn), "
            "Unsupported L3 protocol (IPv6 on an IPv4 cluster), and IGMP/Multicast handled and Punt to "
            "proxy, which aren't drops; policy drops are the specht-labs-cilium-policy rules. "
            "CT: Map insertion failed: see BPF map almost full. Service backend not found: a Service "
            "without ready endpoints. FIB lookup failed, No tunnel/encapsulation endpoint: routing between "
            "nodes. " + AGENT + "hubble observe --verdict DROPPED --last 200` shows the flows and their "
            "namespaces (hubble_drop_total has them per namespace pair too)."
        )
    rules.append(rule(
        cl, "cil-drops-non-policy", "Cilium — packets dropped (not policy)", "warning", "cilium", "15m",
        f"""
        sum by (node, reason) (rate(cilium_drop_count_total{{{C}, reason!~"Policy denied|Policy denied by denylist|Authentication required|Stale or unroutable IP|Unsupported L3 protocol|IGMP handled|IGMP subscribed|Multicast handled|Punt to proxy"}}[10m]))
        """,
        "gt", 0.5,
        "Cilium on {{ $labels.node }} drops {{ printf \"%.1f\" $values.A.Value }} packets/s: {{ $labels.reason }}",
        drops_desc,
        comment=("Excluded: policy (the policy group), the background reasons seen on\n"
                 "specht-labs on 2026-11-29 (Stale or unroutable IP, Unsupported L3 protocol:\n"
                 "IPv6), and reasons that aren't drops (IGMP/Multicast handled, Punt to proxy).\n"
                 "labk3s's own background wasn't measured yet." if lab else
                 "Excluded: policy (the policy group), the background reasons seen on\n"
                 "2026-11-29 (Stale or unroutable IP, Unsupported L3 protocol: IPv6), and\n"
                 "reasons that aren't drops (IGMP/Multicast handled, Punt to proxy)."),
    ))
    if lab:
        return rules
    rules.append(rule(
        cl, "cil-dns-proxy-errors", "Cilium — DNS proxy failing", "warning", "cilium", "10m",
        f"""
        (
          sum by (node) (rate(cilium_proxy_upstream_reply_seconds_count{{{C}, protocol_l7="dns", scope="totalTime", error=~"timeout|proxyErr"}}[10m]))
          /
          sum by (node) (rate(cilium_proxy_upstream_reply_seconds_count{{{C}, protocol_l7="dns", scope="totalTime"}}[10m]))
        )
        and on (node)
        (sum by (node) (rate(cilium_proxy_upstream_reply_seconds_count{{{C}, protocol_l7="dns", scope="totalTime"}}[10m])) > 0.05)
        """,
        "gt", 0.05,
        "DNS proxy on {{ $labels.node }}: {{ humanizePercentage $values.A.Value }} of queries time out or fail",
        "The agent's DNS proxy on {{ $labels.node }} has had no answer from upstream (timeout) or "
        "failed itself (proxyErr) for over 5% of queries for 10m. Once the default deny is in, every "
        "pod outside kube-system resolves through it and toFQDNs learns its IPs from it: pods there "
        "see DNS timeouts, and connections to FQDN-allowed destinations fail. Timeouts: CoreDNS slow "
        "or unreachable from that node (`kubectl -n kube-system get pods -l k8s-app=kube-dns -o wide`). "
        "proxyErr: `kubectl -n kube-system logs <agent on {{ $labels.node }}> -c cilium-agent | grep -i dnsproxy`. "
        "Quiet until a DNS rule redirects queries to the proxy.",
        comment="Only with at least 0.05 queries/s on the node, so a single lost query on an\n"
                "idle node doesn't count.",
    ))
    rules.append(rule(
        cl, "cil-dns-servfail", "Cilium — DNS answers failing", "warning", "cilium", "15m",
        f"""
        (
          sum(rate(hubble_dns_responses_total{{{C}, rcode="Server Failure"}}[10m]))
          /
          sum(rate(hubble_dns_responses_total{{{C}}}[10m]))
        )
        and on ()
        (sum(rate(hubble_dns_responses_total{{{C}}}[10m])) > 0.05)
        """,
        "gt", 0.05,
        "{{ humanizePercentage $values.A.Value }} of DNS answers are SERVFAIL",
        "Over 5% of the DNS responses Hubble saw at the DNS proxy, cluster-wide, have been SERVFAIL "
        "(rcode Server Failure) for 15m. Usually CoreDNS can't reach its upstream for external names: "
        "toFQDNs names then resolve to nothing and those connections fail. `kubectl -n kube-system "
        "logs deploy/coredns`; `kubectl -n kube-system exec ds/cilium -c cilium-agent -- hubble observe "
        "--protocol dns --last 200` shows which names (that node only). hubble_dns_* count only what "
        "the DNS proxy sees, so this is quiet until the default deny's DNS rule is deployed; the "
        "`source` label is the answering server's namespace, so it can't say which client.",
    ))
    return rules


def policy(cl):
    C, lab = cl.C, cl.lab
    audits = f'hubble_policy_verdicts_total{{{C}, action="audit"}}'
    flows = f'hubble_flows_processed_total{{{C}, verdict="AUDIT", protocol!~"ICMP.*"}}'
    audit_expr = f"""
sum by ({PAIR}) (
  (
    (
      increase({audits}[1h])
      and {audits} offset 1h
    )
    or
    (
      last_over_time({audits}[1h])
      unless {audits} offset 1h
    )
  )
  and on (node, destination_namespace)
  (
    sum by (node, destination_namespace) (
      (
        increase({flows}[1h])
        and {flows} offset 1h
      )
      or
      (
        last_over_time({flows}[1h])
        unless {flows} offset 1h
      )
    ) > 0
  )
)
"""
    denied_now = f'sum by ({PAIR}) (rate(hubble_policy_verdicts_total{{{C}, action="dropped"}}[10m]))'
    denied_base = f'sum by ({PAIR}) (rate(hubble_policy_verdicts_total{{{C}, action="dropped"}}[1d] offset 10m))'
    denied_expr = f"""
(
  {denied_now}
    > 0.05
)
and
(
  {denied_now}
    > 5 * {denied_base}
  or
  (
    {denied_now}
    unless {denied_base}
  )
)
"""
    if lab:
        audit_port = (
            "For the port: `hubble observe --verdict AUDIT --last 1000` in the agent on the source pod's node "
            "(egress) or the destination's (ingress); labk3s has no hubble-relay or Hubble UI. For "
            "reserved:world, hubble_flows_to_world_total by port for that source workload: IPs only, as "
            "labk3s has no DNS proxy, and its render turns fqdn: destinations into world on their ports. "
        )
    else:
        audit_port = (
            "For the port: "
            "`hubble observe --verdict AUDIT --last 1000` in the agent on the source pod's node (egress) "
            "or the destination's (ingress), or Hubble UI; for reserved:world, hubble_flows_to_world_total "
            "by port for that source workload. "
        )
    return [
        rule(
            cl, "cil-policy-audit", "Network policy — default deny would drop traffic", "warning", "cilium", "2h",
            audit_expr, "gt", 0,
            "Default deny would drop " + SRC + " → " + DST + " ({{ $labels.direction }})",
            "Policy audit mode let through {{ printf \"%.0f\" $values.A.Value }} flow(s) in the last hour "
            "that the rendered network policy (apps/cilium-network-policies) doesn't allow: " + SRC + " → "
            + DST + ", {{ $labels.direction }}. Once audit mode is off, these are dropped. Fix the catalog "
            "(consumesApis, dependsOn, the specht-labs.de/cilium-* annotations) and let Backstage update "
            "the policy pull request; don't edit policies.yaml (docs/network-policies.md). "
            + audit_port + "ICMP alone doesn't fire this (a lone ICMP error reply is noise, see the query). "
            "Fires once the pair has kept doing it for 2h. Resolves an hour after the last such flow.",
            rng=3600, category="network-policy",
            comment="Flows in the last hour per workload pair. A pair's counter starts at its first\n"
                    "flow, which increase() can't see: series created within the hour count with\n"
                    "their whole value.\n"
                    "\n"
                    "Only where the same node and destination namespace also had a TCP or UDP\n"
                    "audit verdict in that hour: a lone ICMP reply (an error answering a\n"
                    "connection Cilium no longer tracks, such as Tailscale's port probes or a late\n"
                    "reply to a Cloudflare or GitHub call) isn't traffic the policy has to allow,\n"
                    "and it paged several times a day. hubble_policy_verdicts_total has no\n"
                    "protocol label; hubble_flows_processed_total has, per node and destination\n"
                    "namespace.\n"
                    "\n"
                    "for: 2h, over the 1h window: replaced pods (a rollout, the labk3s nightly\n"
                    "drain) leave clients dialing old pod IPs for a moment, which Cilium sees as\n"
                    "reserved:world. Those pairs last up to 80 min (back-tested 2026-12-31 over\n"
                    "14 days). A flow that runs less often than hourly stays on the dashboard.",
        ),
        rule(
            cl, "cil-policy-denied-rise", "Network policy — denied traffic rising", "warning", "cilium", "10m",
            denied_expr, "gt", 0.05,
            "Policy drops {{ printf \"%.2f\" $values.A.Value }}/s from " + SRC + " to " + DST + " ({{ $labels.direction }})",
            "The enforced network policy has dropped over 0.05 packets/s from " + SRC + " to " + DST +
            " ({{ $labels.direction }}) for 10m, and that is new: nothing was dropped for this pair in the "
            "day before, or it is over 5x the pair's daily rate. Typically a new workload, port or "
            "external name the catalog doesn't have yet, or a policy update that lost an allow. Fix it in "
            "the catalog (docs/network-policies.md). `hubble observe --type policy-verdict --verdict DROPPED "
            "--last 1000` in the agent on the source pod's node (egress) or the destination's (ingress) "
            "shows the port" + (" (no hubble-relay on labk3s)" if lab else "") + ". Steady background drops (scanners, a client that never had access) don't fire "
            "this. Warning, not critical: it breaks one relation, not the cluster.",
            rng=86400, category="network-policy",
            comment="Above 0.05/s and either new for the pair (no drops in the day before) or 5x\n"
                    "its daily rate.",
        ),
    ]


def emit(cl, header, prefix):
    return (header + group(f"{prefix}-cilium", health(cl), "2m") + "\n---\n"
            + group(f"{prefix}-cilium-policy", policy(cl), "5m") + "\n")


out = sys.argv[1] if len(sys.argv) > 1 else "apps/grafana-operator/cluster/specht-labs"
with open(out + "/grafanaalertrules-cilium.yaml", "w") as f:
    f.write(emit(SL, HEADER_SL, "specht-labs"))
with open(out + "/grafanaalertrules-cilium-labk3s.yaml", "w") as f:
    f.write(emit(LAB, HEADER_LAB, "labk3s"))
