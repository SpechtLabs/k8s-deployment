#!/usr/bin/env python3
"""Vendor the Mimir mixin dashboards into components/grafana-dashboards/mimir/.

Run: python3 hack/gen-mimir-dashboards.py [repo-root [out-dir]]
  repo-root defaults to ., out-dir to <repo-root>/components/grafana-dashboards/mimir.
The dashboards come from the mimir-distributed chart in apps/mimir/base/charts/
(mixins/dashboards/, built for the Mimir version the chart runs). Edit this, not
the JSON; after a chart bump, point CHART at the new version and run it again.

Changes to the upstream JSON:
- Only the components Mimir runs here: no Alertmanager, ruler, remote ruler or
  rollout-operator dashboards.
- Defaults that work without picking anything: datasource Mimir (spechtlabs),
  which holds Mimir's own metrics (the homelab tenant has none), cluster
  specht-labs, namespace lgtm, classic latency histograms (Mimir's scrape has no
  native histograms).
- Slow queries: the Loki datasource defaults to Loki (spechtlabs), and the log
  selector matches on container (our streams have no name label).
uids and titles stay upstream's, so the dashboards' cross-links keep working.
"""
import json
import os
import re
import sys

ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
CHART = "mimir-distributed-6.2.2"
SRC = f"{ROOT}/apps/mimir/base/charts/{CHART}/mimir-distributed/mixins/dashboards"
OUT = sys.argv[2] if len(sys.argv) > 2 else ROOT + "/components/grafana-dashboards/mimir"

DASHBOARDS = [
    "mimir-overview",
    "mimir-overview-resources",
    "mimir-overview-networking",
    "mimir-writes",
    "mimir-writes-resources",
    "mimir-writes-networking",
    "mimir-reads",
    "mimir-reads-resources",
    "mimir-reads-networking",
    "mimir-queries",
    "mimir-slow-queries",
    "mimir-object-store",
    "mimir-compactor",
    "mimir-compactor-resources",
    "mimir-tenants",
    "mimir-top-tenants",
    "mimir-scaling",
    "mimir-rollout-progress",
    "mimir-config",
    "mimir-overrides",
]

DEFAULTS = {
    "datasource": ("Mimir (spechtlabs)", "mimir-spechtlabs", r"/^Mimir \(spechtlabs\)$/"),
    "loki_datasource": ("Loki (spechtlabs)", "loki-spechtlabs", r"/^Loki \(spechtlabs\)$/"),
}
VALUES = {
    "cluster": ("specht-labs", "specht-labs"),
    "namespace": ("lgtm", "lgtm"),
    "latency_metrics": ("classic", "1"),
}


def adapt(d):
    for v in d.get("templating", {}).get("list", []):
        name = v.get("name")
        if name in DEFAULTS:
            text, value, regex = DEFAULTS[name]
            v["current"] = {"selected": True, "text": text, "value": value}
            v["regex"] = regex
        elif name in VALUES:
            text, value = VALUES[name]
            v["current"] = {"selected": True, "text": text, "value": value}
            for o in v.get("options", []):
                o["selected"] = o.get("value") == value
    return d


def main():
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(".json"):
            os.remove(os.path.join(OUT, f))
    for name in DASHBOARDS:
        with open(f"{SRC}/{name}.json") as fh:
            s = fh.read()
        # Loki streams here carry container, not name (slow queries).
        s = s.replace(r'name=~\"$component.*\"', r'container=~\"$component.*\"')
        d = adapt(json.loads(s))
        with open(f"{OUT}/{name}.json", "w") as fh:
            json.dump(d, fh, indent=2, sort_keys=False)
            fh.write("\n")
    left = [n for n in DASHBOARDS if re.search(r'name=~\\"\$component', open(f"{OUT}/{n}.json").read())]
    if left:
        sys.exit(f"Loki name=~ selectors left in {left}")
    print(f"wrote {len(DASHBOARDS)} dashboards to {OUT}")


if __name__ == "__main__":
    main()
