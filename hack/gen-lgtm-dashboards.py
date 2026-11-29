#!/usr/bin/env python3
"""Generate the LGTM dashboards in components/grafana-dashboards/lgtm/.

Run: python3 hack/gen-lgtm-dashboards.py [repo-root]
Writes components/grafana-dashboards/lgtm/<system>/*.json, its kustomization
(one ConfigMap per dashboard) and the GrafanaDashboard CRs in
apps/grafana-operator/cluster/specht-labs/grafanadashboards-lgtm.yaml. Edit this,
not the output.

Mimir, Loki and Tempo: their mixin dashboards, downloaded from GitHub at the
version that runs here (SOURCES). Pyroscope: one dashboard built below; its
upstream ones are written for Grafana's microservices deployment and match
almost nothing in a monolith.

What changes in the mixins, and why:
- Recording rules are inlined. The mixins read rules (cluster_job_route:...)
  that a Mimir/Loki ruler would record; neither runs one here. Each simple
  sum(rate(...)) rule becomes the raw query with the panel's own selector.
- All four systems share the lgtm namespace and component names (ingester,
  querier, ...). Jobs carry a system prefix (lgtm/loki-ingester, lgtm/tempo-
  querier; Mimir keeps lgtm/<component>), set by the ServiceMonitors, and the
  Loki and Tempo dashboards' job matchers get the same prefix. Selectors on
  container (cAdvisor, kube-state-metrics, logs) get pod=~"<system>-.*".
- Panels on Grafana's internal components (cortex-gw, kube-diff-logger) and
  components that don't run here are dropped.
- Defaults that work without picking anything: Mimir (spechtlabs), Loki
  (spechtlabs), cluster specht-labs, namespace lgtm, classic histograms (the
  scrapes carry no native histograms).
"""
import json
import os
import re
import sys
import urllib.request

import yaml

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
OUT = f"{ROOT}/components/grafana-dashboards/lgtm"
CRS = f"{ROOT}/apps/grafana-operator/cluster/specht-labs/grafanadashboards-lgtm.yaml"
RAW = "https://raw.githubusercontent.com"

SOURCES = {
    "mimir": {
        # The chart's mixins/dashboards is a symlink to this directory.
        "repo": "grafana/mimir",
        "ref": "mimir-distributed-6.2.2",
        "dir": "operations/mimir-mixin-compiled/dashboards",
        "rules": "operations/mimir-mixin-compiled/rules.yaml",
        "job_prefix": "",
        # No Alertmanager, ruler or rollout-operator. Scaling reads multi-step
        # recording rules (required_replicas) that can't be inlined.
        "files": [
            "mimir-overview", "mimir-overview-resources", "mimir-overview-networking",
            "mimir-writes", "mimir-writes-resources", "mimir-writes-networking",
            "mimir-reads", "mimir-reads-resources", "mimir-reads-networking",
            "mimir-queries", "mimir-slow-queries", "mimir-object-store",
            "mimir-compactor", "mimir-compactor-resources", "mimir-tenants",
            "mimir-top-tenants", "mimir-rollout-progress",
            "mimir-config", "mimir-overrides",
        ],
        # Classic architecture: no Kafka ingest storage, so no Kafka panels.
        "drop_title": r"(?i)kafka",
    },
    "loki": {
        "repo": "grafana/loki",
        "ref": "v3.6.11",
        "dir": "production/loki-mixin-compiled/dashboards",
        "rules": "production/loki-mixin-compiled/rules.yaml",
        "job_prefix": "loki-",
        # Not here: bloom components, the ruler (Recording Rules), retention and
        # deletion (neither is configured), the Thanos object store client
        # (use_thanos_objstore: false; S3 shows in Operational).
        "files": [
            "loki-operational", "loki-reads", "loki-writes", "loki-reads-resources",
            "loki-writes-resources", "loki-chunks", "loki-logs",
        ],
        # Querier and index-gateway run on emptyDir: no PVC to chart.
        "drop": r'persistentvolumeclaim=~"\.\*(querier|index-gateway)',
    },
    "tempo": {
        "repo": "grafana/tempo",
        "ref": "v3.1.1",
        "dir": "operations/tempo-mixin-compiled/dashboards",
        "rules": None,
        "job_prefix": "tempo-",
        # No memcached. Service graph is left out: it charts the span metrics
        # Grafana's own app (Application Observability) already shows. Also
        # gone: redaction jobs (not used), the
        # metrics-generator's push path (it reads Kafka in Tempo 3), and
        # serverless/external querier endpoints. Rollout progress is all built
        # on Grafana's internal gateway (cortex-gw) and comes out empty.
        "drop": "|".join([
            r'container=~"memcached"|tempo_memcache_',
            r"REDACTION|redaction_|PushSpans|metrics_generator_pushes|external_endpoint",
        ]),
        "files": [
            "tempo-operational", "tempo-reads", "tempo-writes", "tempo-resources",
            "tempo-tenants", "tempo-block-builder",
            "tempo-livestore", "tempo-backendwork",
        ],
    },
    # Redpanda, the Kafka-compatible broker of Tempo's write path. Its own
    # self-hosted dashboard, scoped to job="redpanda" (it selects by instance
    # only), pinned to a commit of redpanda-data/observability.
    "redpanda": {
        "repo": "redpanda-data/observability",
        "ref": "a893cc87dc4f0d4e2a0231912542d724c7314d93",
        "dir": "grafana-dashboards",
        "rules": None,
        "job_prefix": "",
        "files": ["Redpanda-Default-Dashboard"],
        "rename": {"Redpanda-Default-Dashboard": "redpanda-overview"},
    },
}

UIDS = {"redpanda-overview": "redpanda-overview"}

TITLES = {  # upstream titles that don't name the system
    "tempo-operational": "Tempo / Operational",
    "tempo-rollout-progress": "Tempo / Rollout progress",
    "redpanda-overview": "Redpanda / Overview",
    "tempo-backendwork": "Tempo / Backend work",
    "tempo-livestore": "Tempo / Live-store",
}

# kubernetes-mixin rules the Loki dashboards read; nothing records them here.
K8S_RULES = {
    "node_namespace_pod_container:container_cpu_usage_seconds_total:sum_irate":
        'sum by (cluster, namespace, pod, container) (irate(container_cpu_usage_seconds_total{job=~".*cadvisor", image!=""}[5m]))',
}

# Queries on what doesn't run here: Grafana's internal components, Mimir's
# ruler/Alertmanager/Kafka ingest storage/KEDA, Loki's bloom filters, the cloud
# index and object stores Loki never used here, Tempo 3's components, and two
# metrics this cluster doesn't collect (the kubelet's log filesystem, node disk
# joined to cAdvisor by instance). Matched on the upstream query, before the
# rewrites below.
DROP = re.compile("|".join([
    r"cortex-gw|kube-diff-logger|eventhandler|promtail_|tempo_vulture_|envoy_",
    r'\$namespace\)?/\(*(ruler|alertmanager)|container=~?"(ruler|alertmanager)"|pod=~"\(\.\*mimir-\)\?(ruler|alertmanager)',
    r"cortex_ingest_storage_|cortex_alertmanager_|cortex_prometheus_rule_group|keda_|horizontalpodautoscaler",
    # Mimir's HA tracker: no HA Prometheus pairs send here.
    r"distributor-hatracker|cortex_distributor_deduped_samples",
    r"bloom|loki_(bigtable|gcs|dynamo|azure_blob|consul|swift|cassandra)_|loki_boltdb_shipper_request",
    r"partition-reader",
    r"kubelet_container_log_filesystem_used_bytes|node_disk_(written|read)_bytes_total",
]))
DROP_TITLE = re.compile(r"(?i)\bruler\b|alertmanager|autoscal|vulture|bad words|envoy|ephemeral storage")

DATASOURCES = {  # datasource variable type -> (text, uid, regex)
    "prometheus": ("Mimir (spechtlabs)", "mimir-spechtlabs", r"/^Mimir \(spechtlabs\)$/"),
    "loki": ("Loki (spechtlabs)", "loki-spechtlabs", r"/^Loki \(spechtlabs\)$/"),
    "tempo": ("Tempo (spechtlabs)", "tempo-spechtlabs", r"/^Tempo \(spechtlabs\)$/"),
}
VALUES = {"cluster": "specht-labs", "namespace": "lgtm"}


def fetch(repo, ref, path):
    with urllib.request.urlopen(f"{RAW}/{repo}/{ref}/{path}", timeout=60) as r:
        return r.read().decode()


# --- recording rules --------------------------------------------------------

RULE_FORMS = [
    re.compile(r"^sum\s*\(\s*(?P<fn>i?rate)\s*\(\s*(?P<m>[a-zA-Z_:][\w:]*)(?:\{(?P<s>[^}]*)\})?\s*\[\w+\]\s*\)\s*\)\s*by\s*\((?P<by>[^)]*)\)$"),
    re.compile(r"^sum\s+by\s*\((?P<by>[^)]*)\)\s*\(\s*(?P<fn>i?rate)\s*\(\s*(?P<m>[a-zA-Z_:][\w:]*)(?:\{(?P<s>[^}]*)\})?\s*\[\w+\]\s*\)\s*\)$"),
]


def load_rules(text):
    rules = {}
    for g in yaml.safe_load(text).get("groups", []):
        for r in g.get("rules", []):
            if "record" not in r:
                continue
            expr = " ".join(r["expr"].split())
            for form in RULE_FORMS:
                m = form.match(expr)
                if m:
                    rules[r["record"]] = m.groupdict()
                    break
    return rules


def inline_rules(expr, rules):
    for name, r in rules.items():
        pat = re.compile(r"(?<![\w:])" + re.escape(name) + r"(?![\w:])(\{[^{}]*\})?(\s+offset\s+\w+)?")

        def repl(m, r=r):
            sel = [x for x in (r["s"] or "", (m.group(1) or "{}")[1:-1]) if x.strip()]
            # An offset on the recorded series moves inside rate().
            off = m.group(2) or ""
            return f'sum by ({r["by"]}) ({r["fn"]}({r["m"]}{{{", ".join(sel)}}}[$__rate_interval]{off}))'

        expr = pat.sub(repl, expr)
    return expr


# --- per-expression rewrites -------------------------------------------------

def rewrite(expr, system, rules, prefix):
    expr = inline_rules(expr, rules)
    if prefix:
        expr = re.sub(r'(job=~?"\(?\$namespace\)?/)', r"\g<1>" + prefix, expr)
        expr = expr.replace('job=~".*/', f'job=~".*/{prefix}')
        # Pods and volumes named after the component (tempo-ingester-zone-a-0,
        # data-tempo-ingester-zone-a-0), not just the component.
        expr = expr.replace('pod=~"$component', f'pod=~"{prefix}$component')
        expr = expr.replace('persistentvolumeclaim=~"$component', f'persistentvolumeclaim=~".*{prefix}$component')
    # Tempo's live-store dashboard reads a Grafana-internal rule: CPU used over
    # CPU requested, per container.
    expr = re.sub(
        r"container:cpu_utilisation:ratio\{([^{}]*)\}",
        r'(sum by (cluster, namespace, pod, container) (rate(container_cpu_usage_seconds_total{\1}[$__rate_interval]))'
        r' / max by (cluster, namespace, pod, container) (kube_pod_container_resource_requests{\1, resource="cpu"}))',
        expr)
    if system == "tempo":
        # Our live-stores aren't zone-aware: pods tempo-live-store-N, consumer
        # group tempo-live-store.
        expr = expr.replace("live-store-zone", "live-store")
        expr = expr.replace("live-store-.*", "live-store.*")
        expr = expr.replace('group=~"live-store.*"', 'group=~".*live-store.*"')
        # Tempo 2's compactor panels: in Tempo 3 the backend-worker compacts,
        # applies retention and polls the blocklist, with the same metrics.
        expr = expr.replace("/tempo-compactor", "/tempo-backend-worker")
        expr = expr.replace('container=~"compactor"', 'container=~"backend-worker"')
    if system == "redpanda":
        # Scope every Redpanda series to the broker scrape (the dashboard
        # selects by instance only; some panels name a bare metric). Metric
        # names only: not label names (redpanda_request="produce") nor the
        # label lists of by (...), on (...) and friends.
        lists = []

        def hide(m):
            lists.append(m.group(0))
            return f"\x00{len(lists) - 1}\x00"
        expr = re.sub(r"\b(by|without|on|ignoring|group_left|group_right)\s*\([^()]*\)", hide, expr)

        def scope(m):
            inner = (m.group(2) or "{}")[1:-1].strip()
            return m.group(1) + "{" + ", ".join(x for x in ('job="redpanda"', inner) if x) + "}"
        expr = re.sub(r"(?<![\w{,])\b(redpanda_[a-z0-9_]+)(?!\s*(?:=|!=|=~|!~))(\{[^{}]*\})?", scope, expr)
        expr = re.sub(r"\x00(\d+)\x00", lambda m: lists[int(m.group(1))], expr)
        expr = expr.replace("label_values(instance)", 'label_values(redpanda_application_uptime_seconds_total{job="redpanda"}, instance)')
        expr = expr.replace("label_values(shard)", 'label_values(redpanda_application_uptime_seconds_total{job="redpanda"}, shard)')
    # Tempo 2.9 names its memberlist health gauge like this.
    expr = expr.replace("gauge_memberlist_health_score", "tempo_memberlist_client_cluster_node_health_score")
    # Mimir's slow-queries panel selects logs by a name label; streams here
    # carry container.
    expr = expr.replace('name=~"$component.*"', 'container=~"$component.*"')

    def pods(m):
        inner = m.group(1)
        if re.search(r'(?<![!\w])container=~?"', inner) and not re.search(r'(?<!\w)pod=~?"', inner):
            inner = inner.rstrip() + f', pod=~"{system}-.*"'
        return "{" + inner + "}"

    return re.sub(r"\{([^{}]*)\}", pods, expr)


def walk_targets(panel, fn):
    for t in panel.get("targets", []) or []:
        for k in ("expr", "query"):
            if isinstance(t.get(k), str):
                t[k] = fn(t[k])


def prune(panels, extra=None, extra_title=None):
    """Drop targets on components that don't run here; drop panels left empty."""
    def dropped(p):
        t = p.get("title") or ""
        return DROP_TITLE.search(t) or (extra_title and re.search(extra_title, t))

    out = []
    for p in panels:
        if p.get("type") == "row":
            if dropped(p):
                continue
            if "panels" in p:
                p["panels"] = prune(p["panels"], extra, extra_title)
            out.append(p)
            continue
        if dropped(p):
            continue
        ts = p.get("targets")
        if ts:
            q = lambda t: " ".join(str(t.get(k, "")) for k in ("expr", "query"))
            keep = [t for t in ts if not DROP.search(q(t)) and not (extra and re.search(extra, q(t)))]
            if not keep:
                continue
            p["targets"] = keep
        out.append(p)
    # Rows left with nothing under them.
    final = []
    for i, p in enumerate(out):
        if p.get("type") == "row" and not p.get("panels"):
            nxt = out[i + 1] if i + 1 < len(out) else None
            if nxt is None or nxt.get("type") == "row":
                continue
        final.append(p)
    return final


def all_panels(panels):
    for p in panels:
        yield p
        yield from all_panels(p.get("panels", []) or [])


def no_ruler(expr):
    """Instant queries/s adds the ruler's evaluations: with no ruler the sum is
    empty, and so is the panel. Runs before prune, which drops ruler queries."""
    return re.sub(r"\s*\+\s*sum\(rate\(cortex_prometheus_rule_evaluations_total\{[^}]*\}\[\$__rate_interval\]\)\)", "", expr)


def adapt(d, system, stem, rules, prefix, extra=None, extra_title=None):
    legacy = [x for r in (d.get("rows") or []) for x in r.get("panels", [])]
    for p in all_panels(d.get("panels", []) + legacy):
        walk_targets(p, no_ruler)
    if "panels" in d:
        d["panels"] = prune(d["panels"], extra, extra_title)
    # Older mixins (Mimir's, Loki's) use the legacy rows[].panels[] layout. A
    # row left with only its explanatory text panel goes too.
    if d.get("rows"):
        for r in d["rows"]:
            title = r.get("title") or ""
            gone = DROP_TITLE.search(title) or (extra_title and re.search(extra_title, title))
            r["panels"] = [] if gone else prune(r.get("panels", []), extra, extra_title)
        d["rows"] = [r for r in d["rows"] if any(p.get("type") != "text" for p in r["panels"])]
    legacy = [x for r in (d.get("rows") or []) for x in r["panels"]]
    for p in all_panels(d.get("panels", []) + legacy):
        walk_targets(p, lambda e: rewrite(e, system, rules, prefix))
    for v in d.get("templating", {}).get("list", []):
        if system == "redpanda" and v.get("name") in ("node", "node_shard"):
            # No default upstream: start on every broker / shard.
            v["includeAll"] = True
            v["current"] = {"selected": True, "text": "All", "value": "$__all"}
        if v.get("type") == "datasource" and v.get("query") in DATASOURCES:
            text, uid, regex = DATASOURCES[v["query"]]
            v["current"] = {"selected": True, "text": text, "value": uid}
            v["regex"] = regex
        elif v.get("name") in VALUES:
            val = VALUES[v["name"]]
            v["current"] = {"selected": True, "text": val, "value": val}
        elif v.get("options") and any("classic" in str(o.get("text", "")) for o in v["options"]):
            o = next(o for o in v["options"] if "classic" in str(o.get("text", "")))
            v["current"] = {"selected": True, "text": o["text"], "value": o["value"]}
            for x in v["options"]:
                x["selected"] = x is o
        if isinstance(v.get("query"), str) and v.get("type") == "query":
            v["query"] = rewrite(v["query"], system, rules, prefix)
        elif isinstance(v.get("query"), dict) and isinstance(v["query"].get("query"), str):
            v["query"]["query"] = rewrite(v["query"]["query"], system, rules, prefix)
        if isinstance(v.get("definition"), str):
            v["definition"] = rewrite(v["definition"], system, rules, prefix)
    d["uid"] = UIDS.get(stem) or d.get("uid") or f"{stem}"[:40]
    # Loki's mixin uses bare words (reads, logs, operational): uids are unique
    # across the Grafana stack, and nothing links to these by uid.
    if system == "loki" and not d["uid"].startswith("loki-"):
        d["uid"] = f"loki-{d['uid']}"
    d["title"] = TITLES.get(stem, d["title"])
    d["tags"] = sorted(set(d.get("tags") or []) | {system})
    d.pop("id", None)
    left = sorted(set(re.findall(r"\b[a-z_]+:[a-z_0-9]+:[a-z_0-9:]+\b", json.dumps(d))) - {"cortex_ingester_queried_series:sum_rate"})
    left = [x for x in left if not x.startswith(("http", "grafana"))]
    return d, left


# --- Pyroscope ---------------------------------------------------------------

DS = {"type": "prometheus", "uid": "${datasource}"}
SEL = 'cluster=~"$cluster", namespace=~"$namespace", job=~"$namespace/pyroscope"'
POD = 'cluster=~"$cluster", namespace=~"$namespace", container="pyroscope", pod=~"pyroscope-.*"'
NOT_PROBES = 'route!~"metrics|ready|/grpc.health.v1.Health/Check"'


class Layout:
    def __init__(self):
        self.y, self.x, self.h, self.id, self.panels = 0, 0, 0, 0, []

    def row(self, title):
        self.newline()
        self.id += 1
        self.panels.append({"type": "row", "title": title, "id": self.id, "collapsed": False,
                            "gridPos": {"h": 1, "w": 24, "x": 0, "y": self.y}, "panels": []})
        self.y += 1

    def newline(self):
        if self.x:
            self.y += self.h
            self.x, self.h = 0, 0

    def add(self, panel, w=8, h=8):
        if self.x + w > 24:
            self.newline()
        self.id += 1
        panel.update({"id": self.id, "datasource": DS, "gridPos": {"h": h, "w": w, "x": self.x, "y": self.y}})
        self.panels.append(panel)
        self.x += w
        self.h = max(self.h, h)


def tgt(expr, legend="", ref="A", instant=False):
    t = {"refId": ref, "datasource": DS, "expr": expr, "legendFormat": legend}
    if instant:
        t["instant"] = True
    return t


def ts(title, targets, unit="short", desc="", stack=False):
    return {"type": "timeseries", "title": title, "description": desc, "targets": targets,
            "fieldConfig": {"defaults": {"unit": unit, "custom": {
                "lineWidth": 1, "fillOpacity": 10 if not stack else 30, "showPoints": "never",
                "stacking": {"mode": "normal" if stack else "none"}}},
                # Requests, limits and capacities are reference lines: dashed, unfilled.
                "overrides": [{"matcher": {"id": "byRegexp", "options": "^(request|limit|capacity)$"},
                               "properties": [{"id": "custom.fillOpacity", "value": 0},
                                              {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [10, 10]}},
                                              {"id": "color", "value": {"mode": "fixed", "fixedColor": "red"}}]}]},
            "options": {"legend": {"displayMode": "list", "placement": "bottom"},
                        "tooltip": {"mode": "multi", "sort": "desc"}}}


def stat(title, expr, unit="short", desc="", thresholds=None, mappings=None):
    return {"type": "stat", "title": title, "description": desc, "targets": [tgt(expr, instant=True)],
            "fieldConfig": {"defaults": {"unit": unit, "mappings": mappings or [],
                                         "thresholds": thresholds or {"mode": "absolute", "steps": [{"color": "green", "value": None}]}},
                            "overrides": []},
            "options": {"colorMode": "background", "graphMode": "none", "reduceOptions": {"calcs": ["lastNotNull"]}}}


def p99(metric, by, sel):
    return f"histogram_quantile(0.99, sum by (le, {by}) (rate({metric}_bucket{{{sel}}}[$__rate_interval])))"


def pyroscope_dashboard():
    L = Layout()
    red = {"mode": "absolute", "steps": [{"color": "red", "value": None}, {"color": "green", "value": 1}]}
    L.row("Overview")
    L.add(stat("Up", f"sum(up{{{SEL}}})", desc="Scraped Pyroscope pods answering. Monolithic: one binary, one pod.", thresholds=red), w=4, h=4)
    version = stat("Version", f"count by (version) (pyroscope_build_info{{{SEL}}})", desc="Running version.")
    version["targets"][0]["legendFormat"] = "{{version}}"
    version["options"]["textMode"] = "name"
    L.add(version, w=4, h=4)
    L.add(stat("Requests/s", f'sum(rate(pyroscope_request_duration_seconds_count{{{SEL}, {NOT_PROBES}}}[$__rate_interval]))', "reqps", "Every API call except probes and scrapes: pushes from the profilers, queries from Grafana."), w=4, h=4)
    L.add(stat("Errors/s", f'sum(rate(pyroscope_request_duration_seconds_count{{{SEL}, {NOT_PROBES}, status_code=~"5..|error"}}[$__rate_interval])) or vector(0)', "reqps",
               thresholds={"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "red", "value": 0.001}]}), w=4, h=4)
    L.add(stat("Metastore", f'max(pyroscope_metastore_raft_state{{{SEL}, state="Leader"}}) or vector(0)',
               desc="The metastore's raft state (one series per state, 1 for the current one). The single node must lead, or no block metadata is written.",
               mappings=[{"type": "value", "options": {"0": {"text": "not leader"}, "1": {"text": "leader"}}}], thresholds=red), w=4, h=4)
    L.add(stat("Restarts (24h)", f"sum(increase(kube_pod_container_status_restarts_total{{{POD}}}[24h]))",
               thresholds={"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "orange", "value": 1}]}), w=4, h=4)

    L.row("Requests")
    L.add(ts("Requests by route", [tgt(f'sum by (route) (rate(pyroscope_request_duration_seconds_count{{{SEL}, {NOT_PROBES}}}[$__rate_interval]))', "{{route}}")], "reqps", stack=True), w=12)
    L.add(ts("Requests by status", [tgt(f'sum by (status_code) (rate(pyroscope_request_duration_seconds_count{{{SEL}, {NOT_PROBES}}}[$__rate_interval]))', "{{status_code}}")], "reqps", stack=True), w=12)
    L.add(ts("p99 latency by route", [tgt(p99("pyroscope_request_duration_seconds", "route", f"{SEL}, {NOT_PROBES}"), "{{route}}")], "s"), w=12)
    L.add(ts("Rejected pushes by reason", [tgt(f"sum by (reason) (rate(pyroscope_distributor_rejected_requests_total{{{SEL}}}[$__rate_interval]))", "{{reason}}")], "reqps",
             "Pushes the distributor turned away (limits, in-flight bytes)."), w=12)

    L.row("Ingestion (segment writer)")
    L.add(ts("Profiles flushed/s", [tgt(f"sum(rate(pyroscope_segment_writer_head_flushed_block_profiles_sum{{{SEL}}}[$__rate_interval]))", "profiles")], "short",
             "Profiles written out of the in-memory head into segments."))
    L.add(ts("Samples and series flushed/s", [
        tgt(f"sum(rate(pyroscope_segment_writer_head_flushed_block_samples_sum{{{SEL}}}[$__rate_interval]))", "samples", "A"),
        tgt(f"sum(rate(pyroscope_segment_writer_head_flushed_block_series_sum{{{SEL}}}[$__rate_interval]))", "series", "B")], "short"))
    L.add(ts("Bytes flushed/s", [tgt(f"sum(rate(pyroscope_segment_writer_head_flushed_block_size_bytes_sum{{{SEL}}}[$__rate_interval]))", "segments")], "Bps"))
    L.add(ts("Head block duration p99", [tgt(p99("pyroscope_segment_writer_head_block_duration_seconds", "job", SEL), "p99")], "s",
             "How long a head block stays in memory before it's flushed."))
    L.add(ts("Distributor in-flight bytes", [
        tgt(f"max(pyroscope_distributor_inflight_bytes_high_watermark{{{SEL}}})", "high watermark", "A"),
        tgt(f"max(pyroscope_distributor_inflight_bytes_limit{{{SEL}}})", "limit", "B")], "bytes"))

    L.row("Metastore")
    L.add(ts("Compaction queue", [
        tgt(f"sum(pyroscope_metastore_compaction_global_queue_blocks_current{{{SEL}}})", "blocks", "A"),
        tgt(f"sum(pyroscope_metastore_compaction_global_queue_batches_current{{{SEL}}})", "batches", "B")], "short",
        "Blocks waiting for compaction. A queue that only grows means the compactor can't keep up."))
    L.add(ts("Raft apply p99", [tgt(p99("pyroscope_metastore_raft_apply_command_duration_seconds", "job", SEL), "apply"),
                                tgt(p99("pyroscope_metastore_raft_log_store_write_duration_seconds", "job", SEL), "log write", "B")], "s"))
    L.add(ts("Snapshot size", [tgt(f"max(pyroscope_metastore_boltdb_persist_snapshot_size_bytes{{{SEL}}})", "snapshot")], "bytes"))

    L.row("Object storage")
    L.add(ts("Operations by type", [tgt(f"sum by (operation) (rate(objstore_bucket_operations_total{{{SEL}}}[$__rate_interval]))", "{{operation}}")], "ops", stack=True))
    L.add(ts("Failures by type", [tgt(f"sum by (operation) (rate(objstore_bucket_operation_failures_total{{{SEL}}}[$__rate_interval])) > 0", "{{operation}}")], "ops"))
    L.add(ts("p99 duration by type", [tgt(p99("objstore_bucket_operation_duration_seconds", "operation", SEL), "{{operation}}")], "s"))

    L.row("Resources")
    L.add(ts("CPU", [tgt(f"sum by (pod) (rate(container_cpu_usage_seconds_total{{{POD}}}[$__rate_interval]))", "{{pod}}"),
                     tgt(f'max by (pod) (kube_pod_container_resource_requests{{{POD}, resource="cpu"}})', "request", "B")], "cores"))
    L.add(ts("Memory", [tgt(f"max by (pod) (container_memory_working_set_bytes{{{POD}}})", "{{pod}} working set"),
                        tgt(f'max by (pod) (kube_pod_container_resource_limits{{{POD}, resource="memory"}})', "limit", "B"),
                        tgt(f"sum by (pod) (go_memstats_heap_inuse_bytes{{{SEL}}})", "Go heap", "C")], "bytes",
             "The limit is the guardrail: a burst OOM-kills this pod, not the node."))
    L.add(ts("Volume used", [tgt(f'max by (persistentvolumeclaim) (kubelet_volume_stats_used_bytes{{cluster=~"$cluster", namespace=~"$namespace", persistentvolumeclaim=~".*pyroscope.*"}})', "{{persistentvolumeclaim}} used"),
                             tgt(f'max by (persistentvolumeclaim) (kubelet_volume_stats_capacity_bytes{{cluster=~"$cluster", namespace=~"$namespace", persistentvolumeclaim=~".*pyroscope.*"}})', "capacity", "B")], "bytes",
             "The local head and WAL (10Gi PVC)."))

    var = lambda name, q: {"name": name, "type": "query", "datasource": DS, "query": {"query": q, "refId": name},
                           "definition": q, "refresh": 2, "includeAll": False, "multi": False,
                           "current": {"selected": True, "text": VALUES[name], "value": VALUES[name]}}
    text, uid, regex = DATASOURCES["prometheus"]
    return {
        "uid": "pyroscope-overview",
        "title": "Pyroscope / Overview",
        "description": "The monolithic Pyroscope in lgtm on specht-labs: requests, ingestion, metastore, object storage, resources. Written for this repo (hack/gen-lgtm-dashboards.py).",
        "tags": ["pyroscope"],
        "timezone": "utc",
        "schemaVersion": 39,
        "refresh": "1m",
        "time": {"from": "now-6h", "to": "now"},
        "templating": {"list": [
            {"name": "datasource", "type": "datasource", "query": "prometheus", "regex": regex,
             "current": {"selected": True, "text": text, "value": uid}},
            var("cluster", "label_values(pyroscope_build_info, cluster)"),
            var("namespace", 'label_values(pyroscope_build_info{cluster=~"$cluster"}, namespace)'),
        ]},
        "panels": L.panels,
    }


# --- output ------------------------------------------------------------------

def main():
    written = []  # (system, stem)
    for system, src in SOURCES.items():
        rules = dict(K8S_RULES and load_rules(yaml.safe_dump({"groups": [{"name": "k8s", "rules": [
            {"record": k, "expr": v} for k, v in K8S_RULES.items()]}]})))
        if src["rules"]:
            rules.update(load_rules(fetch(src["repo"], src["ref"], src["rules"])))
        os.makedirs(f"{OUT}/{system}", exist_ok=True)
        for f in os.listdir(f"{OUT}/{system}"):
            if f.endswith(".json"):
                os.remove(f"{OUT}/{system}/{f}")
        for upstream in src["files"]:
            stem = src.get("rename", {}).get(upstream, upstream)
            d = json.loads(fetch(src["repo"], src["ref"], f"{src['dir']}/{upstream}.json"))
            d, left = adapt(d, system, stem, rules, src["job_prefix"], src.get("drop"), src.get("drop_title"))
            if left:
                print(f"  {system}/{stem}: recording rules left: {left}")
            write(f"{OUT}/{system}/{stem}.json", d)
            written.append((system, stem))
    # Text panels link to the other dashboards of a mixin; drop the links to
    # dashboards not generated here (Ruler, Alertmanager, Scaling, ...).
    uids = {json.load(open(f"{OUT}/{sy}/{st}.json"))["uid"] for sy, st in written}
    link = re.compile(r'^\s*- <a [^>]*href="\./d/([^/"]+)/[^>]*>[^<]*</a>\s*$')
    for system, stem in written:
        path = f"{OUT}/{system}/{stem}.json"
        d = json.load(open(path))
        legacy = [x for r in (d.get("rows") or []) for x in r.get("panels", [])]
        for p in all_panels(d.get("panels", []) + legacy):
            for holder in (p, p.get("options") or {}):
                if isinstance(holder.get("content"), str):
                    holder["content"] = "\n".join(
                        ln for ln in holder["content"].split("\n")
                        if not (link.match(ln) and link.match(ln).group(1) not in uids))
        write(path, d)

    os.makedirs(f"{OUT}/pyroscope", exist_ok=True)
    write(f"{OUT}/pyroscope/pyroscope-overview.json", pyroscope_dashboard())
    written.append(("pyroscope", "pyroscope-overview"))

    with open(f"{OUT}/kustomization.yaml", "w") as fh:
        fh.write(
            "# Generated by hack/gen-lgtm-dashboards.py: edit that, not this.\n"
            "#\n"
            "# Mimir, Loki, Tempo and Pyroscope dashboards, consumed by the grafana-operator\n"
            "# GrafanaDashboard configMapRef on specht-labs\n"
            "# (apps/grafana-operator/cluster/specht-labs/grafanadashboards-lgtm.yaml).\n"
            "apiVersion: kustomize.config.k8s.io/v1beta1\nkind: Kustomization\n\nconfigMapGenerator:\n")
        for system, stem in written:
            fh.write(f"  - name: {stem}-dashboard\n    options:\n      disableNameSuffixHash: true\n"
                     f"    files:\n      - {system}/{stem}.json\n")
    docs = []
    for system, stem in written:
        docs.append(
            "apiVersion: grafana.integreatly.org/v1beta1\nkind: GrafanaDashboard\n"
            f"metadata:\n  name: {stem}\nspec:\n  instanceSelector:\n    matchLabels:\n"
            f"      dashboards: grafana-cloud\n  folderRef: {system}\n  configMapRef:\n"
            f"    name: {stem}-dashboard\n    key: {stem}.json\n")
    with open(CRS, "w") as fh:
        fh.write(
            "# Generated by hack/gen-lgtm-dashboards.py: edit that, not this.\n"
            "#\n"
            "# The LGTM stack's dashboards (components/grafana-dashboards/lgtm), in\n"
            "# Infrastructure › Observability › Mimir, Loki, Tempo and Pyroscope on the\n"
            "# external Grafana Cloud instance (grafana.yaml). Their metrics come from\n"
            "# each system's ServiceMonitors, in the spechtlabs Mimir tenant.\n---\n")
        fh.write("---\n".join(docs))
    print(f"wrote {len(written)} dashboards to {OUT}")


def write(path, d):
    with open(path, "w") as fh:
        json.dump(d, fh, indent=2)
        fh.write("\n")


if __name__ == "__main__":
    main()
