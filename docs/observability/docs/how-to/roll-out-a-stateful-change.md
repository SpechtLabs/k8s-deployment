# Roll out a change to a stateful component

The zone-aware StatefulSets in `lgtm` use `updateStrategy: OnDelete`: Mimir's and Loki's ingesters (`<system>-ingester-zone-{a,b,c}`) and Mimir's store-gateways. Tempo 3 has no zone StatefulSets: its block-builders and live-stores are ordinary StatefulSets with RollingUpdate, one pod at a time, and losing one costs no data (the Kafka topic holds it). Argo CD applies the new StatefulSet and reports *Synced*; then the rollout-operator (`deploy/mimir-rollout-operator`, from Mimir's chart) deletes one zone's pod, waits until it's ready, and moves to the next zone. Normally there's nothing to do.

How it decides, from its source (v0.38.1):

- StatefulSets carrying the same `rollout-group` label form a group. `ingester` holds the six ingester StatefulSets of Mimir and Loki, `store-gateway` Mimir's three.
- In a group it touches one StatefulSet at a time, and only while every pod of the group is ready. A Loki zone that won't start therefore also holds back Mimir's.
- It deletes at most `rollout-max-unavailable` pods of a StatefulSet at once (an annotation set by each chart); each zone has one pod.
- It finds a StatefulSet's pods by the pod label `name` alone, which is why that label is unique per system: [Four systems in one namespace](../explanation/one-namespace.md).

## Watching a rollout

```sh
kubectl -n lgtm logs deploy/mimir-rollout-operator -f
kubectl -n lgtm get sts -o custom-columns='NAME:.metadata.name,CURRENT:.status.currentRevision,UPDATE:.status.updateRevision' | awk '$2 != $3'
```

The second command lists StatefulSets whose pods still run an old revision. An ingester replays its WAL before it's ready; a few minutes per zone is normal, so nine ingester zones take a while.

## When it's stuck

The operator waits for the group to be ready, so a pod that stays not ready stops the rollout. Fix that pod first ([lgtm-workload-degraded](respond-to-an-lgtm-alert.md#lgtm-workload-degraded)). If the operator itself is gone or broken, roll by hand, one zone at a time:

```sh
for z in a b c; do
  kubectl -n lgtm delete pod mimir-ingester-zone-$z-0
  sleep 10
  kubectl -n lgtm wait --for=condition=Ready pod/mimir-ingester-zone-$z-0 --timeout=15m
done
```

The same for `loki-ingester-zone-$z-0` and `mimir-store-gateway-zone-$z-0`. Never delete two zones of one system at once: the ingesters write with a quorum of two out of three.

Mimir's runtime config (`runtimeConfig`, the per-tenant limits) needs no rollout; Mimir reloads it live.
