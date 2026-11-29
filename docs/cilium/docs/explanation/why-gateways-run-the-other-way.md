# Why gateways run the other way

Everywhere else in the catalog, `A dependsOn B` becomes a flow from A to B. Backstage depends on its database, so Backstage reaches the database. For a Gateway it's the reverse: `component:argocd` depends on `resource:tailnet-gateway`, and the rendered flow goes from the Gateway's Envoy pods to Argo CD on port 8080.

The reason is what the dependency means. An app that lists a Gateway in `dependsOn` is saying "I'm exposed through this": if the Gateway goes, so does my URL. That's a real dependency, the one Backstage's dependency graph should show. On the network, though, the app never opens a connection to the Gateway. The Gateway's Envoy accepts the client's connection and opens its own to the app. Rendering the relation literally would allow the app to reach Envoy, which it never does, and leave the connection that matters dropped.

So the renderer treats a Resource with `spec.type: gateway` specially. For every endpoint that depends on it, the flow runs from the Gateway's pods to the endpoint, on the endpoint's `cilium-ports` (the backend port its HTTPRoute or TCPRoute points at). The catalog stays the way people read it, "Argo CD depends on the tailnet Gateway", and the policy allows what actually happens.

The Gateway's own `dependsOn` entries give no flows at all. `resource:shared-gateway` depends on `component:envoy-gateway`, `component:hcloud-ccm` (which created its load balancer), `resource:letsencrypt-prod` and the cluster: those are what it's made of, not what it talks to. Envoy's traffic to the apps comes from the reversed flows, and its own inbound traffic from `cilium-allow`:

- `resource:shared-gateway`: `entity:world` (the public internet, through the Hetzner load balancer) and `entity:remote-node` (load-balancer traffic that lands on a node without an Envoy pod and gets forwarded from that node), on 10080, 10443 and 10022, the Gateway's listener ports plus 10000;
- `resource:tailnet-gateway`: `component:tailscale`, the tailnet-ingress ProxyGroup, on 10080 and 10443.

Today's exposed apps: through the public Gateway, `bogen-web`, `gibson` (SSH on 2222), `static-pages` and `tunnel-hornberg`; through the tailnet Gateway, Argo CD, Backstage, Loki, Mimir, Tempo and Pyroscope ([the generated list](../reference/endpoints-and-flows.md#resourceshared-gateway)).
