# Change a limit

Per-tenant limits live in the system's `helm-values.yaml`, each with a comment saying what it was before, why it changed and what it costs. Keep that history: add a dated line instead of rewriting the comment.

## Mimir's series limit

`runtimeConfig.overrides.<tenant>.max_global_series_per_user` in `apps/mimir/base/helm-values.yaml`. Mimir reloads the runtime config live: no pod restarts.

The limit is about memory. Each ingester holds every series (replication factor 3 on three ingesters), at about 3.9KB per series on 2026-11-29: 600k series need roughly 2.3Gi of the ingesters' 4Gi limit. Above that, raise `ingester.resources.limits.memory` first, and roll the ingesters ([Roll out a change to a stateful component](roll-out-a-stateful-change.md)).

Check the effect after Argo CD syncs:

```promql
cortex_limits_overrides{limit_name="max_global_series_per_user"}
```

## Tempo's live traces and trace size

`overrides.defaults.ingestion.max_traces_per_user` and `overrides.defaults.global.max_bytes_per_trace` in `apps/tempo/base/helm-values.yaml`. Before raising the trace size, check whether one trace never ends ([lgtm-tempo-discarding-spans](respond-to-an-lgtm-alert.md#lgtm-tempo-discarding-spans)): raising the limit only delays that.

## Loki's limits

`loki.limits_config` in `apps/loki/base/helm-values.yaml` (`ingestion_rate_mb`, `per_stream_rate_limit`, `max_global_streams_per_user`, ...). A change rewrites Loki's config, and the config checksum restarts every Loki pod, **all three ingester zones at once**. Pushes fail for the minute or two they replay their WALs; Alloy retries, so on 2026-11-29 nothing was lost, but do it when a short gap in logs doesn't matter.
