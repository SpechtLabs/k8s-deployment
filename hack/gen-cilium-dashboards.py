#!/usr/bin/env python3
"""Generate the Cilium dashboards for components/grafana-dashboards/cilium/.

Run: python3 hack/gen-cilium-dashboards.py [repo-root [out-dir]]
  repo-root defaults to ., out-dir to <repo-root>/components/grafana-dashboards/cilium.
The vendored ones are read from the chart in apps/cilium/base/charts/; edit this,
not the JSON.

Both clusters: the datasource variable offers Mimir (spechtlabs) and Mimir
(homelab), the cluster variable follows it (specht-labs, labk3s).
"""
import copy
import json
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
SRC = ROOT + "/apps/cilium/base/charts/cilium-1.20.5/cilium/files"
OUT = sys.argv[2] if len(sys.argv) > 2 else ROOT + "/components/grafana-dashboards/cilium"

DS = {"type": "prometheus", "uid": "${datasource}"}
C = 'cluster="$cluster"'
DOC_URL = "https://github.com/SpechtLabs/k8s-deployment/blob/main/docs/network-policies.md"
BACKSTAGE_URL = "https://backstage.k8s.specht-labs.de/cilium"

# The two Mimir tenants with a Cilium cluster: spechtlabs (cluster specht-labs)
# and homelab (cluster labk3s). The regex matches the datasources' names
# (grafanadatasources.yaml); the value is the uid.
DATASOURCE_VAR = {
    "name": "datasource",
    "label": "Data source",
    "description": "Mimir (spechtlabs) for specht-labs, Mimir (homelab) for labk3s. The cluster list follows the data source.",
    "type": "datasource",
    "query": "prometheus",
    "current": {"text": "Mimir (spechtlabs)", "value": "mimir-spechtlabs"},
    "hide": 0,
    "refresh": 1,
    "regex": "/^Mimir \\((spechtlabs|homelab)\\)$/",
    "options": [],
}

# Clusters with a cilium DaemonSet, from kube-state-metrics: the list doesn't
# depend on Cilium's own metrics arriving, so the kube-state panels still work
# when the agents' metrics don't.
CLUSTER_QUERY = 'label_values(kube_daemonset_status_desired_number_scheduled{namespace="kube-system", daemonset="cilium"}, cluster)'
# Nodes that should run an agent, each counted once (two kube-state-metrics
# instances during a rollout report every node twice, seen on labk3s on
# 2026-11-29), without those tainted node.kubernetes.io/out-of-service (down on
# purpose: clusterpi-worker3 on labk3s).
NODES = (
    'count(max by (node) (kube_node_info{%s}) unless on (node) '
    'max by (node) (kube_node_spec_taint{%s, key="node.kubernetes.io/out-of-service"}))' % (C, C)
)

LAB_NOTE = "labk3s runs Cilium as the CNI only (no Envoy, no L7 or DNS proxy, no hubble-relay)"


def cluster_var():
    return {
        "name": "cluster",
        "label": "Cluster",
        "description": "Clusters with a cilium DaemonSet in the chosen data source: specht-labs in Mimir (spechtlabs), labk3s in Mimir (homelab).",
        "type": "query",
        "datasource": DS,
        "definition": CLUSTER_QUERY,
        "query": {"query": CLUSTER_QUERY, "refId": "cluster"},
        "refresh": 2,
        "includeAll": False,
        "multi": False,
        "current": {"text": "specht-labs", "value": "specht-labs"},
        "options": [],
        "sort": 1,
        "hide": 0,
    }


def ns_var(name, label, query):
    return {
        "name": name,
        "label": label,
        "type": "query",
        "datasource": DS,
        "definition": query,
        "query": {"query": query, "refId": name},
        "refresh": 2,
        "includeAll": True,
        "multi": True,
        "allValue": ".*",
        "current": {"text": "All", "value": "$__all"},
        "options": [],
        "sort": 1,
        "hide": 0,
    }


CILIUM_LINK = {
    "title": "Cilium",
    "type": "dashboards",
    "tags": ["cilium"],
    "asDropdown": True,
    "includeVars": False,
    "keepTime": True,
    "icon": "external link",
    "targetBlank": False,
    "tooltip": "",
    "url": "",
}

ANNOTATIONS = {
    "list": [
        {
            "builtIn": 1,
            "datasource": {"type": "grafana", "uid": "-- Grafana --"},
            "enable": True,
            "hide": True,
            "iconColor": "rgba(0, 211, 255, 1)",
            "name": "Annotations & Alerts",
            "type": "dashboard",
        }
    ]
}

# ---------------------------------------------------------------------------
# Query rewriting for vendored dashboards
# ---------------------------------------------------------------------------

METRIC_RE = re.compile(r"\b((?:cilium|hubble|kvstore)_[A-Za-z0-9_:]+)(\{([^}]*)\})?")


def inject(expr):
    """Scope every cilium_/hubble_/kvstore_ selector to cluster="$cluster"."""
    expr = expr.replace('cluster=~"$cluster"', C).replace('cluster=~"${cluster}"', C)

    def rep(m):
        name, braces, inner = m.group(1), m.group(2), m.group(3)
        if braces is None:
            return name + "{" + C + "}"
        if "cluster=" in inner:
            return m.group(0)
        inner = inner.strip()
        return name + "{" + C + (", " + inner if inner else "") + "}"

    return METRIC_RE.sub(rep, expr)


def walk_panels(panels):
    for p in panels:
        yield p
        yield from walk_panels(p.get("panels", []))


def fix_datasources(obj):
    """Turn string datasource refs into the ${datasource} object."""
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if k == "datasource":
                if isinstance(v, str) and "datasource" in v:
                    obj[k] = dict(DS)
                elif isinstance(v, dict) and v.get("uid") == "${datasource}":
                    obj[k] = dict(DS)
            else:
                fix_datasources(v)
    elif isinstance(obj, list):
        for v in obj:
            fix_datasources(v)


def shift(panels, dy):
    for p in walk_panels(panels):
        p["gridPos"]["y"] += dy


def max_y(panels):
    return max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in panels)


def load_upstream(rel):
    with open(SRC + "/" + rel) as f:
        s = f.read()
    s = s.replace("${DS_PROMETHEUS}", "${datasource}").replace("$DS_PROMETHEUS", "${datasource}")
    return json.loads(s)


def adapt(d, uid, title, tags, extra_vars=(), drop_vars=("DS_PROMETHEUS", "cluster")):
    for k in ("__inputs", "__requires", "__elements", "gnetId", "style", "iteration"):
        d.pop(k, None)
    d["id"] = None
    d["uid"] = uid
    d["title"] = title
    d["tags"] = tags
    d["editable"] = True
    d["links"] = [CILIUM_LINK]
    d["annotations"] = copy.deepcopy(ANNOTATIONS)
    fix_datasources(d)
    for p in walk_panels(d["panels"]):
        for t in p.get("targets", []):
            if "expr" in t:
                t["expr"] = inject(t["expr"])
            t.setdefault("datasource", dict(DS))
    kept = []
    for v in d.get("templating", {}).get("list", []):
        if v["name"] in drop_vars:
            continue
        if v["name"] in ("source_namespace", "destination_namespace"):
            label = v["name"]
            q = 'label_values({cluster="$cluster", __name__=~"hubble_.+"}, %s)' % label
            v["definition"] = q
            v["query"] = {"query": q, "refId": label}
            v["refresh"] = 2
            v["current"] = {"text": "All", "value": "$__all"}
        else:
            if isinstance(v.get("query"), dict):
                v["query"]["query"] = inject(v["query"]["query"])
            elif isinstance(v.get("query"), str) and v.get("type") == "query":
                v["query"] = inject(v["query"])
            if "definition" in v:
                v["definition"] = inject(v["definition"])
        kept.append(v)
    d["templating"] = {"list": [dict(DATASOURCE_VAR), cluster_var(), *extra_vars, *kept]}
    return d


# ---------------------------------------------------------------------------
# Panel builders for the hand-written panels
# ---------------------------------------------------------------------------


def gp(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


def tgt(expr, legend="", ref="A", instant=False, fmt=None):
    t = {"refId": ref, "datasource": dict(DS), "expr": expr, "legendFormat": legend}
    if instant:
        t["instant"] = True
        t["range"] = False
    if fmt:
        t["format"] = fmt
    return t


def targets(*pairs):
    out = []
    for i, p in enumerate(pairs):
        expr, legend = p[0], p[1]
        out.append(tgt(expr, legend, ref=chr(ord("A") + i), instant=(len(p) > 2 and p[2])))
    return out


def row(title, y, collapsed=False, panels=None):
    r = {"type": "row", "title": title, "collapsed": collapsed, "gridPos": gp(0, y, 24, 1), "panels": panels or []}
    return r


def text(title, content, pos):
    return {
        "type": "text",
        "title": title,
        "gridPos": pos,
        "options": {"mode": "markdown", "content": content},
    }


def color_override(name, color):
    return {
        "matcher": {"id": "byName", "options": name},
        "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": color}}],
    }


def ts(title, tg, pos, unit="short", desc="", stack=False, overrides=None, legend_table=False, decimals=None):
    custom = {
        "drawStyle": "line",
        "lineWidth": 1,
        "fillOpacity": 20 if stack else 10,
        "showPoints": "never",
        "spanNulls": False,
    }
    if stack:
        custom["stacking"] = {"mode": "normal", "group": "A"}
    defaults = {"unit": unit, "custom": custom, "min": 0}
    if decimals is not None:
        defaults["decimals"] = decimals
    p = {
        "type": "timeseries",
        "title": title,
        "description": desc,
        "datasource": dict(DS),
        "gridPos": pos,
        "targets": tg,
        "fieldConfig": {"defaults": defaults, "overrides": overrides or []},
        "options": {
            "legend": {
                "displayMode": "table" if legend_table else "list",
                "placement": "right" if legend_table else "bottom",
                "calcs": ["max", "mean"] if legend_table else [],
                "showLegend": True,
            },
            "tooltip": {"mode": "multi", "sort": "desc"},
        },
    }
    return p


def stat(title, tg, pos, unit="short", desc="", steps=None, decimals=0, color_mode="background", text_mode="auto"):
    steps = steps or [{"color": "green", "value": None}]
    return {
        "type": "stat",
        "title": title,
        "description": desc,
        "datasource": dict(DS),
        "gridPos": pos,
        "targets": tg,
        "fieldConfig": {
            "defaults": {
                "unit": unit,
                "decimals": decimals,
                "thresholds": {"mode": "absolute", "steps": steps},
                "color": {"mode": "thresholds"},
                "noValue": "0",
            },
            "overrides": [],
        },
        "options": {
            "colorMode": color_mode,
            "graphMode": "none",
            "justifyMode": "auto",
            "textMode": text_mode,
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
        },
    }


def table(title, expr, pos, desc="", rename=None, value_name="Count", unit="short"):
    rename = dict(rename or {})
    rename["Value"] = value_name
    return {
        "type": "table",
        "title": title,
        "description": desc,
        "datasource": dict(DS),
        "gridPos": pos,
        "targets": [tgt(expr, "", instant=True, fmt="table")],
        "fieldConfig": {
            "defaults": {"unit": unit, "decimals": 0, "custom": {"align": "auto", "filterable": True}},
            "overrides": [
                {
                    "matcher": {"id": "byName", "options": value_name},
                    "properties": [
                        {"id": "custom.cellOptions", "value": {"type": "gauge", "mode": "basic"}},
                        {"id": "color", "value": {"mode": "continuous-YlRd"}},
                    ],
                }
            ],
        },
        "options": {"showHeader": True, "cellHeight": "sm", "footer": {"show": False}},
        "transformations": [
            {"id": "sortBy", "options": {"sort": [{"field": "Value", "desc": True}]}},
            {"id": "organize", "options": {"excludeByName": {"Time": True}, "renameByName": rename}},
        ],
    }


def finalize(d):
    nid = 1
    for p in walk_panels(d["panels"]):
        p["id"] = nid
        nid += 1
    return d


def write(name, d):
    with open(OUT + "/" + name, "w") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)
        f.write("\n")


RED_AT_1 = [{"color": "green", "value": None}, {"color": "red", "value": 1}]
YELLOW_AT_1 = [{"color": "green", "value": None}, {"color": "orange", "value": 1}]
BLUE = [{"color": "blue", "value": None}]

# ---------------------------------------------------------------------------
# 1. Cilium / Network policy (hand-written)
# ---------------------------------------------------------------------------


def network_policy():
    PV = 'hubble_policy_verdicts_total{%s, source_namespace=~"$source_namespace", destination_namespace=~"$destination_namespace"' % C
    HD = 'hubble_drop_total{%s, source=~"$source_namespace", destination=~"$destination_namespace"' % C
    FW = 'hubble_flows_to_world_total{%s, source_namespace=~"$source_namespace"' % C
    DQ = 'hubble_dns_queries_total{%s, source=~"$source_namespace"' % C
    DR = 'hubble_dns_responses_total{%s' % C
    AG = 'k8s_app="cilium"'

    panels = []
    y = 0
    panels.append(
        text(
            "Rolling out the default deny",
            "\n".join(
                [
                    "The default deny is rendered by Backstage from the catalog and rolled out with "
                    "Cilium's `policyAuditMode` first. In audit mode Cilium forwards what a policy would drop and "
                    "reports it with verdict **AUDIT**: every AUDIT verdict here is a connection the default deny "
                    "drops once audit mode is off. Pick the cluster with the data source and cluster variables.",
                    "",
                    "- **Verdicts by action**: `audit` must reach zero before audit mode goes off; `dropped` stays at zero while it is on.",
                    "- **Top workload pairs (audit)**: each row is a missing relation, port or destination. Fix it in the catalog; Backstage updates the policy pull request.",
                    "- **Traffic to the world** and **DNS**: what workloads reach outside the cluster, to check the `toFQDNs` rules.",
                    "- **labk3s** runs Cilium as the CNI only, without the L7 and DNS proxy: no DNS panels, no `toFQDNs`, and flows to the world carry IPs, never names. The verdict, drop and policy-health panels work the same there.",
                    "- **Policy health**: change failures, failed regenerations or endpoints not `ready` mean the policy did not land on a node.",
                    "- CronJobs, backups and certificate renewals run rarely: look at several days, not the last hour.",
                    "",
                    "Runbook: [docs/network-policies.md](%s). Rendered policy and flows: [Backstage /cilium](%s)." % (DOC_URL, BACKSTAGE_URL),
                ]
            ),
            gp(0, y, 24, 7),
        )
    )
    y += 7

    # Rollout status stats
    panels.append(row("Rollout status (dashboard time range)", y))
    y += 1
    panels += [
        stat(
            "AUDIT verdicts",
            targets(('sum(increase(%s, action="audit"}[$__range]))' % PV, "", True)),
            gp(0, y, 4, 4),
            desc="Connections a policy would have dropped, forwarded because of audit mode. Zero before audit mode goes off.",
            steps=YELLOW_AT_1,
        ),
        stat(
            "Dropped verdicts",
            targets(('sum(increase(%s, action="dropped"}[$__range]))' % PV, "", True)),
            gp(4, y, 4, 4),
            desc="Connections a policy dropped (Hubble policy verdicts).",
            steps=RED_AT_1,
        ),
        stat(
            "Policy-denied packets (agent)",
            targets(('sum(increase(cilium_drop_count_total{%s, %s, reason="Policy denied"}[$__range]))' % (C, AG), "", True)),
            gp(8, y, 4, 4),
            desc="Packets the datapath dropped with reason \"Policy denied\", all agents. Counts packets, not connections.",
            steps=RED_AT_1,
        ),
        stat(
            "Endpoints in audit mode",
            targets(('sum(cilium_policy_endpoint_enforcement_status{%s, %s, enforcement=~"audit-.*"})' % (C, AG), "")),
            gp(12, y, 4, 4),
            desc="Endpoints whose policy is enforced in audit mode (enforcement audit-ingress, audit-egress, audit-both).",
            steps=BLUE,
        ),
        stat(
            "Endpoints enforcing",
            targets(('sum(cilium_policy_endpoint_enforcement_status{%s, %s, enforcement=~"ingress|egress|both"})' % (C, AG), "")),
            gp(16, y, 4, 4),
            desc="Endpoints with policy enforced for real (enforcement ingress, egress, both). kube-system stays outside the default deny.",
            steps=BLUE,
        ),
        stat(
            "Policy change failures",
            targets(('sum(increase(cilium_policy_change_total{%s, %s, outcome!="success"}[$__range]))' % (C, AG), "", True)),
            gp(20, y, 4, 4),
            desc="Policy add/update/delete operations the agents failed to apply (cilium_policy_change_total, outcome fail).",
            steps=RED_AT_1,
        ),
    ]
    y += 4

    # Policy verdicts
    panels.append(row("Policy verdicts (Hubble)", y))
    y += 1
    panels += [
        ts(
            "Policy verdicts by action",
            targets(('sum by (action) (rate(%s}[$__rate_interval]))' % PV, "{{action}}")),
            gp(0, y, 12, 8),
            unit="ops",
            desc="hubble_policy_verdicts_total by action. forwarded = allowed by a rule, dropped = denied, audit = would be denied (audit mode). Sparse until a policy selects pods.",
            stack=True,
            overrides=[
                color_override("forwarded", "green"),
                color_override("dropped", "red"),
                color_override("audit", "orange"),
                color_override("redirected", "blue"),
            ],
        ),
        ts(
            "Dropped and AUDIT verdicts by direction and match",
            targets(('sum by (action, direction, match) (rate(%s, action=~"dropped|audit"}[$__rate_interval]))' % PV, "{{action}} {{direction}} ({{match}})")),
            gp(12, y, 12, 8),
            unit="ops",
            desc="match tells which part of the policy decided: none = no rule allowed it (default deny), l3-only / l3-l4 / l4-only = an explicit rule, l7/dns = the DNS proxy (specht-labs only).",
        ),
    ]
    y += 8
    panels.append(
        ts(
            "AUDIT verdicts over time, top 10 workload pairs",
            targets(
                (
                    'topk(10, sum by (source_namespace, source, destination_namespace, destination, direction) (rate(%s, action="audit"}[$__rate_interval])))' % PV,
                    "{{source_namespace}}/{{source}} -> {{destination_namespace}}/{{destination}} ({{direction}})",
                )
            ),
            gp(0, y, 24, 8),
            unit="ops",
            desc="When the would-be drops happen. Rare spikes are CronJobs or renewals: keep the time range wide.",
            legend_table=True,
        )
    )
    y += 8

    pair_rename = {
        "source_namespace": "Source namespace",
        "source": "Source",
        "destination_namespace": "Destination namespace",
        "destination": "Destination",
        "direction": "Direction",
        "match": "Match",
    }
    panels.append(row("Top workload pairs (dashboard time range)", y))
    y += 1
    panels += [
        table(
            "Top pairs by AUDIT verdicts (would be dropped)",
            'topk(50, sum by (source_namespace, source, destination_namespace, destination, direction, match) (increase(%s, action="audit"}[$__range]))) > 0' % PV,
            gp(0, y, 12, 11),
            desc="Workload pairs the default deny would cut off. source/destination are workload names, or the reserved identity (reserved:world, reserved:host, reserved:kube-apiserver, ...) when there is no pod. Each row needs a catalog relation, port or destination.",
            rename=pair_rename,
            value_name="Verdicts",
        ),
        table(
            "Top pairs by dropped verdicts",
            'topk(50, sum by (source_namespace, source, destination_namespace, destination, direction, match) (increase(%s, action="dropped"}[$__range]))) > 0' % PV,
            gp(12, y, 12, 11),
            desc="Workload pairs a policy dropped. After audit mode is off this is what the catalog does not allow.",
            rename=pair_rename,
            value_name="Verdicts",
        ),
    ]
    y += 11

    # Drops
    panels.append(row("Drops", y))
    y += 1
    panels += [
        ts(
            "Hubble drops by reason",
            targets(('sum by (reason) (rate(%s}[$__rate_interval]))' % HD, "{{reason}}")),
            gp(0, y, 12, 8),
            unit="pps",
            desc="hubble_drop_total by reason. POLICY_DENIED is the policy; other reasons are datapath drops.",
            stack=True,
        ),
        ts(
            "Hubble drops by namespace pair, top 15",
            targets(
                (
                    'topk(15, sum by (source, destination, reason) (rate(%s}[$__rate_interval])))' % HD,
                    "{{source}} -> {{destination}}: {{reason}}",
                )
            ),
            gp(12, y, 12, 8),
            unit="pps",
            desc="source and destination are namespaces (drop metric with sourceContext/destinationContext=namespace). Empty means not a pod (world, host, remote node).",
            legend_table=True,
        ),
    ]
    y += 8
    panels += [
        ts(
            "Agent drops by reason and direction",
            targets(('sum by (reason, direction) (rate(cilium_drop_count_total{%s, %s}[$__rate_interval]))' % (C, AG), "{{reason}} ({{direction}})")),
            gp(0, y, 12, 8),
            unit="pps",
            desc="cilium_drop_count_total from the agents, all drops including ones Hubble does not report as flows. \"Policy denied\" is the policy.",
            stack=True,
        ),
        ts(
            "Agent policy-denied drops by node",
            targets(('sum by (node, direction) (rate(cilium_drop_count_total{%s, %s, reason="Policy denied"}[$__rate_interval]))' % (C, AG), "{{node}} {{direction}}")),
            gp(12, y, 12, 8),
            unit="pps",
            desc="Policy-denied drops per node. One node standing out points at a policy that did not apply the same way everywhere.",
        ),
    ]
    y += 8

    # Flows to world
    fw_desc = (
        "hubble_flows_to_world_total: non-reply flows to reserved:world, all drops included (any-drop). "
        "The destination column needs destinationContext=dns|ip on the flows-to-world metric, and DNS names "
        "only exist once the DNS proxy runs, i.e. once the default deny's DNS rule is deployed. Until then the "
        "destination is the IP. labk3s has no DNS proxy (l7Proxy off), so there it is always the IP."
    )
    panels.append(row("Traffic to the world (toFQDNs on specht-labs; IPs only on labk3s)", y))
    y += 1
    panels.append(
        table(
            "Flows to the world by source workload and destination",
            'topk(100, sum by (source_namespace, source_workload, destination, port, protocol, verdict) (increase(%s}[$__range]))) > 0' % FW,
            gp(0, y, 24, 11),
            desc=fw_desc,
            rename={
                "source_namespace": "Source namespace",
                "source_workload": "Source workload",
                "destination": "Destination",
                "port": "Port",
                "protocol": "Protocol",
                "verdict": "Verdict",
            },
            value_name="Flows",
        )
    )
    y += 11
    panels += [
        ts(
            "Flows to the world by verdict",
            targets(('sum by (verdict) (rate(%s}[$__rate_interval]))' % FW, "{{verdict}}")),
            gp(0, y, 12, 8),
            unit="ops",
            desc=fw_desc,
            stack=True,
            overrides=[
                color_override("FORWARDED", "green"),
                color_override("DROPPED", "red"),
                color_override("AUDIT", "orange"),
            ],
        ),
        ts(
            "Dropped or AUDIT flows to the world by workload",
            targets(
                (
                    'sum by (source_namespace, source_workload, destination, port) (rate(%s, verdict=~"DROPPED|AUDIT"}[$__rate_interval]))' % FW,
                    "{{source_namespace}}/{{source_workload}} -> {{destination}}:{{port}}",
                )
            ),
            gp(12, y, 12, 8),
            unit="ops",
            desc="Egress a toFQDNs or toCIDR rule is missing for. " + fw_desc,
            legend_table=True,
        ),
    ]
    y += 8

    # DNS
    dns_desc = (
        "Hubble DNS metrics come from the DNS proxy: empty until the default deny's DNS rule is deployed, "
        "and always empty on labk3s, which runs no L7 or DNS proxy (l7Proxy off)."
    )
    panels.append(row("DNS (DNS proxy: specht-labs only)", y))
    y += 1
    panels += [
        ts(
            "DNS queries by client namespace",
            targets(('sum by (source) (rate(%s}[$__rate_interval]))' % DQ, "{{source}}")),
            gp(0, y, 8, 8),
            unit="reqps",
            desc=dns_desc + " source is the namespace of the pod that asked.",
            stack=True,
        ),
        ts(
            "DNS responses by rcode",
            targets(('sum by (rcode) (rate(%s}[$__rate_interval]))' % DR, "{{rcode}}")),
            gp(8, y, 8, 8),
            unit="reqps",
            desc=dns_desc,
            stack=True,
            overrides=[color_override("No Error", "green"), color_override("Non-Existent Domain", "orange")],
        ),
        ts(
            "DNS errors by rcode and namespace",
            targets(
                ('sum by (source, rcode) (rate(%s, rcode!="No Error"}[$__rate_interval]))' % DR, "responses {{source}}: {{rcode}}"),
                ('sum by (source, rcode) (rate(%s, rcode="Policy denied"}[$__rate_interval]))' % DQ, "denied queries {{source}}"),
            ),
            gp(16, y, 8, 8),
            unit="reqps",
            desc=dns_desc
            + " Denied queries: source is the asking namespace (rcode \"Policy denied\", the query did not match a DNS rule). "
            "Responses: Hubble labels a response with the namespace of the endpoint that sent it (the DNS server, kube-system), "
            "so the asking namespace needs destinationContext=namespace on the dns metric.",
        ),
    ]
    y += 8
    panels.append(
        table(
            "Top queried names by namespace",
            'topk(100, sum by (source, query, rcode) (increase(%s}[$__range]))) > 0' % DQ,
            gp(0, y, 24, 10),
            desc=dns_desc + " The names each namespace resolves: the candidates for toFQDNs rules. rcode is empty for a query that was allowed, \"Policy denied\" for one the DNS rule refused.",
            rename={"source": "Namespace", "query": "Query", "rcode": "Rcode"},
            value_name="Queries",
        )
    )
    y += 10

    # Policy health
    panels.append(row("Policy health (agents)", y))
    y += 1
    panels += [
        ts(
            "Policies loaded per agent",
            targets(
                ('min(cilium_policy{%s, %s})' % (C, AG), "min"),
                ('max(cilium_policy{%s, %s})' % (C, AG), "max"),
            ),
            gp(0, y, 8, 7),
            desc="cilium_policy: policies each agent has loaded. min and max differ while a change propagates, and should not stay apart.",
            decimals=0,
        ),
        ts(
            "Policy changes by outcome",
            targets(('sum by (operation, outcome, source) (increase(cilium_policy_change_total{%s, %s}[$__rate_interval]))' % (C, AG), "{{operation}} {{outcome}} ({{source}})")),
            gp(8, y, 8, 7),
            desc="cilium_policy_change_total, summed over agents. outcome fail is a policy that did not import.",
            overrides=[
                {
                    "matcher": {"id": "byRegexp", "options": ".* fail.*"},
                    "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "red"}}],
                }
            ],
        ),
        ts(
            "Policy implementation delay",
            targets(
                ('histogram_quantile(0.99, sum by (le) (rate(cilium_policy_implementation_delay_bucket{%s, %s}[$__rate_interval])))' % (C, AG), "p99"),
                ('histogram_quantile(0.50, sum by (le) (rate(cilium_policy_implementation_delay_bucket{%s, %s}[$__rate_interval])))' % (C, AG), "p50"),
            ),
            gp(16, y, 8, 7),
            unit="s",
            desc="Time from a policy change to it being in the datapath.",
        ),
    ]
    y += 7
    panels += [
        ts(
            "Endpoint regenerations by outcome",
            targets(('sum by (outcome, reason) (increase(cilium_endpoint_regenerations_total{%s, %s}[$__rate_interval]))' % (C, AG), "{{outcome}} ({{reason}})")),
            gp(0, y, 8, 7),
            desc="cilium_endpoint_regenerations_total. A policy change regenerates the endpoints it selects; outcome fail means an endpoint did not get the policy.",
            overrides=[
                {
                    "matcher": {"id": "byRegexp", "options": "fail.*"},
                    "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "red"}}],
                }
            ],
        ),
        ts(
            "Endpoint regeneration time",
            targets(
                ('histogram_quantile(0.99, sum by (le) (rate(cilium_endpoint_regeneration_time_stats_seconds_bucket{%s, %s, scope="total"}[$__rate_interval])))' % (C, AG), "p99"),
                ('histogram_quantile(0.50, sum by (le) (rate(cilium_endpoint_regeneration_time_stats_seconds_bucket{%s, %s, scope="total"}[$__rate_interval])))' % (C, AG), "p50"),
            ),
            gp(8, y, 8, 7),
            unit="s",
            desc="cilium_endpoint_regeneration_time_stats_seconds, scope total.",
        ),
        ts(
            "Endpoints by state",
            targets(('sum by (endpoint_state) (cilium_endpoint_state{%s, %s})' % (C, AG), "{{endpoint_state}}")),
            gp(16, y, 8, 7),
            desc="cilium_endpoint_state. Anything but ready for long is an endpoint stuck regenerating or waiting for an identity.",
            stack=True,
            decimals=0,
            overrides=[color_override("ready", "green")],
        ),
    ]
    y += 7
    panels += [
        ts(
            "Endpoints by policy enforcement",
            targets(('sum by (enforcement) (cilium_policy_endpoint_enforcement_status{%s, %s})' % (C, AG), "{{enforcement}}")),
            gp(0, y, 8, 7),
            desc="cilium_policy_endpoint_enforcement_status. audit-* while audit mode is on, ingress/egress/both after; none is an endpoint no policy selects (kube-system).",
            stack=True,
            decimals=0,
        ),
        ts(
            "L7 and DNS proxy verdicts",
            targets(('sum by (proxy_type, rule) (rate(cilium_policy_l7_total{%s, %s}[$__rate_interval]))' % (C, AG), "{{proxy_type}} {{rule}}")),
            gp(8, y, 8, 7),
            unit="reqps",
            desc="cilium_policy_l7_total. proxy_type fqdn is the DNS proxy: rule denied is a DNS query no DNS rule allows. specht-labs only: " + LAB_NOTE + ".",
        ),
        ts(
            "ToFQDN selectors",
            targets(('max(cilium_fqdn_selectors{%s, %s})' % (C, AG), "selectors")),
            gp(16, y, 8, 7),
            desc="cilium_fqdn_selectors: toFQDNs selectors the agents have registered. Zero on labk3s: without the DNS proxy, toFQDNs can't learn addresses there.",
            decimals=0,
        ),
    ]

    d = {
        "uid": "cilium-network-policy",
        "title": "Cilium / Network policy",
        "description": "Network policy rollout and steady state on specht-labs and labk3s: Hubble policy verdicts, drops, egress to the world, DNS (specht-labs only), and the agents' policy health.",
        "tags": ["cilium", "hubble", "network-policy", "kubernetes"],
        "editable": True,
        "schemaVersion": 39,
        "version": 1,
        "timezone": "browser",
        "graphTooltip": 1,
        "time": {"from": "now-24h", "to": "now"},
        "refresh": "1m",
        "links": [
            {"title": "Runbook: docs/network-policies.md", "type": "link", "icon": "doc", "url": DOC_URL, "targetBlank": True},
            {"title": "Backstage /cilium", "type": "link", "icon": "external link", "url": BACKSTAGE_URL, "targetBlank": True},
            CILIUM_LINK,
        ],
        "annotations": copy.deepcopy(ANNOTATIONS),
        "templating": {
            "list": [
                dict(DATASOURCE_VAR),
                cluster_var(),
                ns_var(
                    "source_namespace",
                    "Source namespace",
                    'label_values(hubble_policy_verdicts_total{cluster="$cluster"}, source_namespace)',
                ),
                ns_var(
                    "destination_namespace",
                    "Destination namespace",
                    'label_values(hubble_policy_verdicts_total{cluster="$cluster"}, destination_namespace)',
                ),
            ]
        },
        "panels": panels,
    }
    return finalize(d)


# ---------------------------------------------------------------------------
# 2. Cilium / Agent & operator (upstream agent + operator dashboards)
# ---------------------------------------------------------------------------


# Upstream agent-dashboard panels that need the L7 or DNS proxy.
L7_PANELS = {"L7 forwarded request", "DNS proxy request latency", "Policy Denies: L7", "Proxy Redirects"}

MIXED = {"type": "datasource", "uid": "-- Mixed --"}
CLUSTERS = (("mimir-spechtlabs", "specht-labs"), ("mimir-homelab", "labk3s"))
# The datapath SLO's (and the non-policy drop rule's) idea of a drop that isn't a failure.
NOT_FAILURE = ("Policy denied|Policy denied by denylist|Unsupported L3 protocol|Unsupported L2 protocol|"
               "Stale or unroutable IP|Is a ClusterIP|Service backend not found")


def both(title, expr, pos, unit="short", desc="", decimals=None):
    """A timeseries over both clusters: one query per Mimir tenant (Mixed data source)."""
    p = ts(title, [], pos, unit=unit, desc=desc, decimals=decimals)
    p["datasource"] = dict(MIXED)
    p["targets"] = [
        {
            "refId": chr(ord("A") + i),
            "datasource": {"type": "prometheus", "uid": uid},
            "expr": expr.replace("%s", 'cluster="%s"' % cluster),
            "legendFormat": cluster,
        }
        for i, (uid, cluster) in enumerate(CLUSTERS)
    ]
    return p


def both_clusters_row(y):
    """Collapsed row comparing specht-labs and labk3s, independent of the variables."""
    KS = '%s, namespace="kube-system", daemonset="cilium"'
    return row(
        "Both clusters (specht-labs and labk3s side by side; ignores the variables)",
        y,
        collapsed=True,
        panels=[
            both(
                "Agents not ready",
                "max(kube_daemonset_status_desired_number_scheduled{%s}) - max(kube_daemonset_status_number_ready{%s})"
                .replace("%s", KS),
                gp(0, y + 1, 6, 7),
                desc="cilium DaemonSet: desired minus ready pods, per cluster (kube-state-metrics); one agent per node, so desired is the node count.",
                decimals=0,
            ),
            both(
                "Drops that count against the datapath SLO",
                'sum(rate(cilium_drop_count_total{%%s, reason!~"%s"}[$__rate_interval]))' % NOT_FAILURE,
                gp(6, y + 1, 6, 7),
                unit="pps",
                desc="cilium_drop_count_total without policy drops and background noise: the bad events of the ciliumdatapath / ciliumdatapathlab SLOs.",
            ),
            both(
                "Endpoint regeneration failures",
                'sum(increase(cilium_endpoint_regenerations_total{%s, outcome="fail"}[$__rate_interval]))',
                gp(12, y + 1, 6, 7),
                desc="Failed endpoint regenerations, all agents: the bad events of the ciliumepregen / ciliumepregenlab SLOs.",
            ),
            both(
                "Policy-denied packets",
                'sum(rate(cilium_drop_count_total{%s, reason="Policy denied"}[$__rate_interval]))',
                gp(18, y + 1, 6, 7),
                unit="pps",
                desc="Packets the enforced network policy dropped, per cluster. Zero while a cluster has no policy or runs it in audit mode.",
            ),
        ],
    )


def agent_operator():
    d = adapt(
        load_upstream("cilium-agent/dashboards/cilium-dashboard.json"),
        "cilium-agent-operator",
        "Cilium / Agent & operator",
        ["cilium", "kubernetes"],
    )
    d["description"] = (
        "Upstream Cilium agent and operator dashboards (chart 1.20.5), scoped to one cluster (specht-labs or labk3s), "
        "with a health row on top and a collapsed row comparing both clusters at the bottom."
    )
    d["timezone"] = "browser"
    d["time"] = {"from": "now-6h", "to": "now"}
    d["refresh"] = "1m"
    up = d["panels"]

    AG = 'k8s_app="cilium"'
    health = [row("Health", 0)]
    health += [
        stat(
            "Agents up / nodes",
            targets(
                ('sum(up{%s, %s})' % (C, AG), "agents"),
                (NODES, "nodes"),
            ),
            gp(0, 1, 4, 4),
            desc="Scraped cilium-agent pods that are up, against the nodes kube-state-metrics knows (without out-of-service nodes).",
            steps=BLUE,
            text_mode="value_and_name",
        ),
        stat(
            "Agents missing",
            targets(('%s - (sum(up{%s, %s}) or vector(0))' % (NODES, C, AG), "")),
            gp(4, 1, 3, 4),
            desc="Nodes without a cilium-agent that is up (out-of-service nodes, taint node.kubernetes.io/out-of-service, left out).",
            steps=RED_AT_1,
        ),
        stat(
            "Unreachable nodes",
            targets(('max(cilium_unreachable_nodes{%s, %s})' % (C, AG), "")),
            gp(7, 1, 3, 4),
            desc="Worst agent's count of nodes it cannot reach (cilium-health).",
            steps=RED_AT_1,
        ),
        stat(
            "Unreachable health endpoints",
            targets(('max(cilium_unreachable_health_endpoints{%s, %s})' % (C, AG), "")),
            gp(10, 1, 3, 4),
            desc="Worst agent's count of health endpoints it cannot reach.",
            steps=RED_AT_1,
        ),
        stat(
            "Endpoints not ready",
            targets(('sum(cilium_endpoint_state{%s, %s, endpoint_state!="ready"})' % (C, AG), "")),
            gp(13, 1, 3, 4),
            desc="Endpoints in any state but ready, all agents. Brief spikes during rollouts are normal.",
            steps=YELLOW_AT_1,
        ),
        stat(
            "BPF map pressure (max)",
            targets(('max(cilium_bpf_map_pressure{%s, %s})' % (C, AG), "")),
            gp(16, 1, 3, 4),
            unit="percentunit",
            decimals=1,
            desc="Fullest BPF map on any node. 100% means the map is full and new entries fail. Policy maps only report above 10%.",
            steps=[{"color": "green", "value": None}, {"color": "orange", "value": 0.8}, {"color": "red", "value": 0.9}],
        ),
        stat(
            "Failing controllers",
            targets(('sum(cilium_controllers_failing{%s, %s})' % (C, AG), "")),
            gp(19, 1, 2, 4),
            desc="Agent controllers whose last run failed, all agents.",
            steps=RED_AT_1,
        ),
        stat(
            "Operator up",
            targets(('sum(up{%s, io_cilium_app="operator"})' % C, "")),
            gp(21, 1, 3, 4),
            desc="Scraped cilium-operator replicas that are up: 2 on specht-labs, 1 on labk3s.",
            steps=[{"color": "red", "value": None}, {"color": "green", "value": 1}],
        ),
    ]
    shift(up, 5)
    panels = health + up

    # Operator row: compact panels plus the upstream operator dashboard.
    op = load_upstream("cilium-operator/dashboards/cilium-operator-dashboard.json")
    op = adapt(op, "x", "x", [])
    op_panels = op["panels"]
    B = max_y(panels)
    OP = 'io_cilium_app="operator"'
    op_rows = [row("Operator", B)]
    op_rows += [
        stat(
            "Unmanaged pods",
            targets(('max(cilium_operator_unmanaged_pods{%s, %s})' % (C, OP), "")),
            gp(0, B + 1, 4, 4),
            desc="Pods no Cilium endpoint manages (started before Cilium, or hostNetwork mismatch). They are outside network policy.",
            steps=YELLOW_AT_1,
        ),
        stat(
            "Identities (alive)",
            targets(('sum(cilium_operator_identity_gc_entries{%s, %s, status="alive"})' % (C, OP), "")),
            gp(4, B + 1, 4, 4),
            desc="Security identities alive at the end of the last identity GC run.",
            steps=BLUE,
        ),
        ts(
            "Operator errors and warnings",
            targets(('sum by (level, subsystem) (rate(cilium_operator_errors_warnings_total{%s, %s}[$__rate_interval]))' % (C, OP), "{{level}} {{subsystem}}")),
            gp(8, B + 1, 16, 4),
            unit="ops",
        ),
    ]
    # upstream operator: CPU and memory (y 0..5), then the IPAM row (y 5..).
    first = [p for p in op_panels if p["gridPos"]["y"] < 5]
    rest = [p for p in op_panels if p["gridPos"]["y"] >= 5]
    shift(first, B + 5)
    op_rows += first
    Y = B + 10
    op_rows += [
        ts(
            "Operator kube-apiserver calls",
            targets(('sum by (method, return_code) (rate(cilium_operator_k8s_client_api_calls_total{%s, %s}[$__rate_interval]))' % (C, OP), "{{method}} {{return_code}}")),
            gp(0, Y, 8, 7),
            unit="reqps",
        ),
        ts(
            "Identity GC entries",
            targets(('sum by (status, identity_type) (cilium_operator_identity_gc_entries{%s, %s})' % (C, OP), "{{status}} {{identity_type}}")),
            gp(8, Y, 8, 7),
            desc="Alive and deleted identities at the end of each GC run.",
            decimals=0,
        ),
        ts(
            "Identity GC runs",
            targets(('sum by (outcome, identity_type) (cilium_operator_identity_gc_runs{%s, %s})' % (C, OP), "{{outcome}} {{identity_type}}")),
            gp(16, Y, 8, 7),
            desc="Identity GC runs by outcome (a gauge counting runs since the operator started).",
            decimals=0,
        ),
    ]
    Y += 7
    ipam_row = [p for p in rest if p["type"] == "row"][0]
    ipam_children = [p for p in rest if p["type"] != "row"]
    dy = Y - ipam_row["gridPos"]["y"]
    shift(ipam_children, dy)
    ipam_row["gridPos"]["y"] = Y
    ipam_row["title"] = "Operator IPAM (upstream, cloud IPAM modes only: empty with ipam kubernetes)"
    ipam_row["collapsed"] = True
    ipam_row["panels"] = ipam_children
    op_rows.append(ipam_row)
    Y += 1

    EV = 'k8s_app="cilium-envoy"'
    envoy = row(
        "cilium-envoy (specht-labs only: labk3s runs no Envoy)",
        Y,
        collapsed=True,
        panels=[
            ts(
                "cilium-envoy up by node",
                targets(('sum by (node) (up{%s, %s})' % (C, EV), "{{node}}")),
                gp(0, Y + 1, 8, 7),
                decimals=0,
            ),
            ts(
                "Envoy memory allocated",
                targets(('max by (pod) (envoy_server_memory_allocated{%s, %s})' % (C, EV), "{{pod}}")),
                gp(8, Y + 1, 8, 7),
                unit="bytes",
            ),
            ts(
                "Envoy active downstream connections",
                targets(('sum by (pod) (envoy_listener_downstream_cx_active{%s, %s})' % (C, EV), "{{pod}}")),
                gp(16, Y + 1, 8, 7),
            ),
        ],
    )
    for p in walk_panels(panels):
        if p.get("title") in L7_PANELS:
            prev = (p.get("description") or "").strip()
            if prev and not prev.endswith("."):
                prev += "."
            p["description"] = (prev + " " if prev else "") + "Empty on labk3s: " + LAB_NOTE + "."
    both = both_clusters_row(Y + 1)
    d["panels"] = panels + op_rows + [envoy, both]
    return finalize(d)


# ---------------------------------------------------------------------------
# 3. Hubble dashboards (upstream)
# ---------------------------------------------------------------------------

LABEL_NOTE = (
    "Upstream Hubble dashboard, scoped to one cluster (specht-labs or labk3s: same Hubble metrics and contexts). "
    "The flow, tcp and icmp metrics carry no "
    "namespace labels, drop and dns carry `source` (and drop `destination`) as the namespace, and only "
    "`hubble_policy_verdicts_total` and `hubble_flows_to_world_total` carry `source_namespace`/`destination_namespace`. "
    "Leave the namespace variables on All: picking a namespace empties the panels whose metric lacks the label. "
    "DNS panels stay empty until the DNS proxy runs (the default deny's DNS rule), and always on labk3s, "
    "which has no DNS proxy. "
    "Policy verdicts: [Cilium / Network policy](/d/cilium-network-policy)."
)


def hubble_general():
    d = adapt(load_upstream("hubble/dashboards/hubble-dashboard.json"), "cilium-hubble", "Cilium / Hubble", ["cilium", "hubble", "kubernetes"])
    d["description"] = "Upstream Hubble metrics dashboard (chart 1.20.5), scoped to one cluster (specht-labs or labk3s)."
    ps = d["panels"]
    # Collapse the HTTP row: no L7 visibility on either cluster, so it is empty.
    http_i = next(i for i, p in enumerate(ps) if p["type"] == "row" and p["title"] == "HTTP")
    dns_i = next(i for i, p in enumerate(ps) if p["type"] == "row" and p["title"] == "DNS")
    http_row = ps[http_i]
    children = ps[http_i + 1 : dns_i]
    gap = ps[dns_i]["gridPos"]["y"] - http_row["gridPos"]["y"] - 1
    http_row["collapsed"] = True
    http_row["panels"] = children
    http_row["title"] = "HTTP (needs L7 visibility: empty on specht-labs and labk3s)"
    ps[dns_i]["title"] = "DNS (needs the DNS proxy: specht-labs only, once the default deny's DNS rule is in)"
    for p in walk_panels(ps):
        if p.get("title") == "L7 Flow Distribution":
            p["description"] = "L7 flows (DNS, HTTP) need the L7 or DNS proxy: DNS on specht-labs once the default deny's DNS rule is in; always empty on labk3s."
    after = ps[dns_i:]
    shift(after, -gap)
    ps = ps[: http_i + 1] + after
    Y = max_y(ps)
    ps.append(row("Hubble health", Y))
    ps += [
        ts(
            "Lost events",
            targets(('sum by (source) (rate(hubble_lost_events_total{%s}[$__rate_interval]))' % C, "{{source}}")),
            gp(0, Y + 1, 12, 6),
            unit="ops",
            desc="Events Hubble dropped before turning them into flows and metrics. Non-zero means the metrics undercount.",
        ),
        ts(
            "Hubble scrape targets up",
            targets(('sum by (job) (up{%s, namespace="kube-system", job=~"hubble-metrics|hubble-relay-metrics"})' % C, "{{job}}")),
            gp(12, Y + 1, 12, 6),
            desc="Hubble metrics (one per agent) and hubble-relay scrape targets that are up. labk3s has no hubble-relay, so only hubble-metrics there.",
            decimals=0,
        ),
    ]
    d["panels"] = ps
    return finalize(d)


def prepend_note(d, content, h=4):
    shift(d["panels"], h)
    d["panels"].insert(0, text("About this dashboard", content, gp(0, 0, 24, h)))


def hubble_network_ns():
    d = adapt(
        load_upstream("hubble/dashboards/hubble-network-overview-namespace.json"),
        "cilium-hubble-network-ns",
        "Cilium / Hubble / Network overview (namespace)",
        ["cilium", "hubble", "kubernetes"],
    )
    for p in walk_panels(d["panels"]):
        if p.get("title") == "Top 10 destinations":
            for t in p.get("targets", []):
                t["legendFormat"] = "{{destination}}"
    prepend_note(d, LABEL_NOTE)
    return finalize(d)


def hubble_dns_ns():
    d = adapt(
        load_upstream("hubble/dashboards/hubble-dns-namespace.json"),
        "cilium-hubble-dns-ns",
        "Cilium / Hubble / DNS (namespace)",
        ["cilium", "hubble", "kubernetes"],
    )
    d["description"] = "Upstream Hubble DNS dashboard (chart 1.20.5). Needs the DNS proxy: specht-labs only; empty on labk3s."
    prepend_note(
        d,
        "**Every panel here needs Cilium's DNS proxy**: on specht-labs once the default deny's DNS rule is deployed, "
        "never on labk3s (no L7 or DNS proxy there).\n\n" + LABEL_NOTE,
        h=5,
    )
    return finalize(d)


write("cilium-network-policy.json", network_policy())
write("cilium-agent-operator.json", agent_operator())
write("hubble.json", hubble_general())
write("hubble-network-overview-namespace.json", hubble_network_ns())
write("hubble-dns-namespace.json", hubble_dns_ns())
