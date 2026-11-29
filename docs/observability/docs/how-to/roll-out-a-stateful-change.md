# Roll out a change to a stateful component

Mimir's ingesters and store-gateways and Tempo's ingesters use `updateStrategy: OnDelete`. Argo CD applies the new StatefulSet and reports *Synced*, but the pods keep running the old revision until you delete them. Do that one zone at a time, waiting for each to be ready, so two zones always hold the data:

```sh
for z in a b c; do
  kubectl -n lgtm delete pod mimir-ingester-zone-$z-0
  sleep 10
  kubectl -n lgtm wait --for=condition=Ready pod/mimir-ingester-zone-$z-0 --timeout=15m
done
```

The same for `mimir-store-gateway-zone-$z-0` and `tempo-ingester-zone-$z-0`. An ingester replays its WAL before it's ready; a few minutes is normal.

To see which pods still run an old revision:

```sh
kubectl -n lgtm get sts -o custom-columns='NAME:.metadata.name,CURRENT:.status.currentRevision,UPDATE:.status.updateRevision' | awk '$2 != $3'
```

A config-only change (a new value in the Mimir or Tempo config ConfigMap) changes the pods' checksum annotation too, so it also waits for this. Mimir's runtime config (`runtimeConfig`, the per-tenant limits) doesn't: it's reloaded live.

Loki is the opposite: its ingester zones use RollingUpdate and each zone is its own StatefulSet, so any change to Loki's config restarts all three at once.

Why OnDelete: the rollout-operator, which would roll zones safely, has to stay off in the shared namespace ([Four systems in one namespace](../explanation/one-namespace.md)).
