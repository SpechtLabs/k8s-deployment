# Caches

Mimir and Loki have memcached caches since 2026-11-29; Tempo and Pyroscope have none. Each cache is a single-replica StatefulSet with a memcached exporter sidecar (`:9150`), deployed by the system's chart. Losing a cache pod costs no data, since the system falls back to object storage, though queries slow down until it's back and warm.

| Cache | Used by | Memory (memcached `-m`) | Pod request = limit |
|---|---|---|---|
| mimir-results-cache | query-frontend: query results | 128MB | 154Mi |
| mimir-chunks-cache | store-gateways: chunk bytes | 512MB | 614Mi |
| mimir-index-cache | store-gateways: postings, series | 256MB | 307Mi |
| mimir-metadata-cache | bucket listings, block metadata | 64MB | 77Mi |
| loki-results-cache | query-frontend: results, instant metric queries included | 128MB | 154Mi |
| loki-chunks-cache | queriers: chunk bytes | 256MB | 307Mi |

The chart sizes each pod at memcached's memory plus 20%. CPU requests are set to 25m in the values; the charts' default is 500m per cache.

## Why these and not more

Before the caches, every query over data older than the ingesters' window read index and chunks from Hetzner Object Storage. For Mimir that broke on 2026-11-29 at 03:00. The Grafana SLO plugin runs 28-day `sum_over_time` queries for every SLO at the top of each hour; they waited on object storage, kept all 32 querier workers busy, and 15–30% of queries sat 30s in the queue until the query-frontend cancelled them. Within minutes of the caches coming up, results hit about 90%, chunks about 98%, and queueing dropped to zero.

Loki serves about 740 instant queries a day, mostly Grafana's log alert rules, plus about 170 range queries from Explore and dashboards, whose p90 was 9s. `query_range.cache_instant_metric_results` is on, so instant metric queries use the results cache too, though anything newer than 10 minutes (`max_cache_freshness_per_query`) isn't cached and most rule queries cover exactly that.

Tempo answered about 200 trace queries and searches a day and Pyroscope none, so caches wouldn't pay for their pods. Revisit when that changes: Tempo's chart has `memcached` sections for bloom filters and parquet footers. Its values set `cache.caches: []`, because the chart writes a memcached cache config even with memcached off, and every Tempo component then logged failed lookups. The first by-ID lookup of an old trace after a restart can take over 10s without caches (it timed out once on 2026-11-29); the next takes 2–4s.

## Watching them

The hit counters live on each exporter (`memcached_commands_total{command="get", status="hit|miss"}`), scraped as `lgtm/<cache>` (Mimir) and `lgtm/loki-memcached-<cache>` (Loki). The Mimir dashboards show the store-gateway cache panels on [Mimir / Reads](https://spechtlabs.grafana.net/d/e327503188913dc38ad571c647eef643). Evictions are normal once a chunks cache is full: it's LRU, and the chunks of the last days are what matter. A low hit rate on a cache that isn't full means lookups for keys never seen before, which is the case for the Mimir index cache in its first days.
