# Query a tenant from your machine

Grafana covers most questions. When you need a system's raw API (a ring page, a query Grafana times out on, a label listing), port-forward its query-frontend and send the tenant in `X-Scope-OrgID`.

```sh
# Mimir (PromQL)
kubectl -n lgtm port-forward svc/mimir-query-frontend 18080:8080 &
curl -s -H 'X-Scope-OrgID: spechtlabs' localhost:18080/prometheus/api/v1/query \
  --data-urlencode 'query=max by (user) (cortex_ingester_active_series{job="lgtm/ingester"})'

# Loki (LogQL)
kubectl -n lgtm port-forward svc/loki-query-frontend 13100:3100 &
curl -s -H 'X-Scope-OrgID: spechtlabs' -G localhost:13100/loki/api/v1/query \
  --data-urlencode 'query=sum by (namespace) (count_over_time({cluster="specht-labs"}[5m]))'

# Tempo (TraceQL search; fetching one huge trace times out, searching it doesn't)
kubectl -n lgtm port-forward svc/tempo-query-frontend 13200:3200 &
curl -s -H 'X-Scope-OrgID: spechtlabs' -G localhost:13200/api/search \
  --data-urlencode 'q={ resource.service.name = "backstage" }' --data-urlencode limit=5
```

Tenants: `spechtlabs`, `homelab`, `hass`, `hass-schiltach`. The stack's own metrics are in `spechtlabs`.

Ring and status pages are on the components themselves: Mimir's on `svc/mimir-distributor` port 8080 (`/ingester/ring`, `/store-gateway/ring`, `/compactor/ring`, `/runtime_config`), Loki's on `svc/loki-distributor` port 3100 (`/ring`), Tempo's on `svc/tempo-distributor` port 3200 (`/live-store/ring`, `/partition-ring`). Redpanda answers through `rpk` in any broker: `kubectl -n redpanda exec redpanda-0 -c redpanda -- rpk cluster health`.
