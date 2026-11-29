# Update the dashboards or alerts

Both are generated; edit the scripts, run them, commit what they write.

```sh
python3 hack/gen-lgtm-dashboards.py     # components/grafana-dashboards/lgtm/, grafanadashboards-lgtm.yaml
python3 hack/gen-lgtm-alert-rules.py    # grafanaalertrules-lgtm.yaml, docs/observability/docs/reference/alerts-and-slos.md
```

The dashboard script needs network access (it downloads the mixins from GitHub) and PyYAML.

## After a chart or version bump

Point `SOURCES` in `hack/gen-lgtm-dashboards.py` at the new tag (`ref`: `mimir-distributed-<chart version>` for Mimir, `v<version>` for Loki and Tempo, a commit of redpanda-data/observability for Redpanda) and regenerate. Then check that every panel query still works, because new mixin versions bring new recording rules and new metric names. The generator prints any recording rule it couldn't inline. To run all panel queries against Mimir, port-forward the query-frontend ([Query a tenant](query-a-tenant.md)) and evaluate each `expr` with the variables filled in; on 2026-11-29 that found the panels to drop and the rewrites the script now does.

## Adding a rule

Add an `add(...)` call in the right section of `hack/gen-lgtm-alert-rules.py`, then a section in [Respond to an LGTM alert](respond-to-an-lgtm-alert.md) whose heading id is the uid. The generator writes the reference table; the runbook section is yours. Before committing, run the query once against Mimir to see that it parses and what it returns today, so the rule doesn't fire the moment it lands.

## Seeing the change

Argo CD syncs the grafana-operator app; the operator re-reads dashboard ConfigMaps on its 10-minute resync, so a dashboard can take that long to change in Grafana. Rule groups apply right away; `kubectl -n grafana-operator get grafanaalertrulegroups specht-labs-lgtm` shows `ApplySuccessful` or the error Grafana returned.
