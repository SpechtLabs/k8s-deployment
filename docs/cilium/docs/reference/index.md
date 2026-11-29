# Reference

- [Cilium on specht-labs](deployment.md): chart, values, workloads, ports, nodes, the catalog entry.
- [Catalog annotations](annotations.md): `cilium-ports`, `-allow`, `-dst`, `-selector`, `-namespaces`, `-metrics-ports`, the peer and port syntax, and where each is set.
- [The policy entity (kind Cilium)](policy-entity.md): `cilium:specht-labs`, every field, what it renders.
- [Rule entities](rules.md): the fields, and the rules in use on both clusters.
- [Endpoints and their flows](endpoints-and-flows.md): every endpoint of `cilium:specht-labs` and `cilium:labk3s`, generated from the catalog.
- [Policy pipeline files](policy-pipeline.md): the files, the plugins, the timing, Backstage's API, publishing.
- [Dashboards](dashboards.md): the five Cilium and Hubble dashboards.
- [Alerts and SLOs](alerts-and-slos.md): the 19 rules, the 3 SLOs, routing.
- [Metrics and labels](metrics.md): where the metrics come from, what the alerts use, the Hubble contexts, the series budget.
