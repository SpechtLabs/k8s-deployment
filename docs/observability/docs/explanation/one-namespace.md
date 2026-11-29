# Four systems in one namespace

Mimir, Loki, Tempo and Pyroscope come from the same family of code (Grafana's dskit) and their charts name things alike: each has an `ingester`, a `querier`, a `distributor`, zone StatefulSets called `ingester-zone-a`, pods labelled `rollout-group: ingester` and `name: ingester-zone-a`. On specht-labs all four share the `lgtm` namespace. That's cheap and simple until something selects by those names, and several things do.

**The rollout-operator.** It finds the StatefulSets to roll by `rollout-group` and `name`. With three systems' ingesters matching the same labels, it treated Loki's, Mimir's and Tempo's zone-a pods as one StatefulSet's and kept evicting them to each other's revisions (2026-11-18). It's off, and the ingesters and store-gateways use OnDelete instead ([Roll out a change to a stateful component](../how-to/roll-out-a-stateful-change.md)).

**Scrape jobs.** Grafana's mixins identify a component by `job="<namespace>/<component>"`. Mimir's and Tempo's charts both produce exactly that, so `lgtm/ingester` meant two different systems' ingesters until 2026-11-29. Now Mimir keeps the plain form and the others carry a prefix: `lgtm/loki-ingester-zone-a`, `lgtm/tempo-ingester`, `lgtm/pyroscope` ([Scrape jobs and labels](../reference/jobs-and-labels.md)).

**Container names.** The mixins' resources panels select cAdvisor and kube-state-metrics series by `container="ingester"`. In `lgtm` that matches four systems' pods, so the generated dashboards add `pod=~"<system>-.*"` to every such selector ([Dashboards](../reference/dashboards.md)).

Splitting into four namespaces would make all three workarounds unnecessary. It means moving every StatefulSet with its volumes, the routes, the Cilium policy entries and the data sources, so it hasn't been worth it yet; anything new that selects by component name needs the same care until it is.
