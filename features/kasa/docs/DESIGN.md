# Feature Kasa: Hardware Telemetry and Power Monitoring

## Context and Objectives

Feature Kasa provides real-time power draw and host inventory telemetry across
the Meta(Agent) compute farm. Embedded directly inside agent/features/kasa/, it
integrates TP-Link Kasa HS300 smart power strips and HardwareRegistry node
assets with the Telegraf, VictoriaMetrics, and Grafana observability stack.

The core logic resides in mxy.agent.hardware.KasaTelemetry, invoked by Telegraf
through the thin zero-CWD entrypoint agent/features/kasa/bin/power_kasa.py.

## Architectural Principles

- **Stateless Collector Model:** KasaTelemetry holds no local SQLite database
  or background daemon state. Each Telegraf inputs.exec invocation polls active
  strips once and streams Influx Line Protocol metrics directly to stdout for
  durable storage in VictoriaMetrics.
- **Fail-Closed Control-Plane Gate:** Only the singleton Control Plane node
  polls Kasa power strips so multi-node clusters never emit duplicate power
  series. KasaTelemetry.isControlPlane() resolves cluster profile.json from
  evacuated state/agent storage (or /hostfs inside Telegraf) and returns False
  whenever profile.json is missing or unreadable.
- **Registry-Driven Mapping:** Physical strip MAC addresses and outlet-to-node
  plug assignments live in METACLAW_CONFIG/data/hardware/power/*.json via
  mxy.agent.hardware.HardwareRegistry rather than mutable strip firmware labels
  or local relational tables.
- **Resilient Unicast Discovery:** Discovery prioritizes Linux ARP table MAC
  lookups and configured static IPs before falling back to UDP broadcast and a
  bounded /24 unicast sweep, bypassing ISP Wi-Fi bridge broadcast isolation.

## Observability and Alerting Contracts

- **Influx Line Protocol Output:** Emits host_metadata,host=UID active=1i for
  purchased compute nodes and kasa_power,device=UID watts,volts,amps per strip
  outlet, mapping unconfigured outlets to device=empty.
- **VictoriaMetrics Storage and Watchdog:** Metrics flow through Telegraf into
  VictoriaMetrics. Alert thresholds live in data/alerts.yaml for vmalert, while
  agent/features/kasa/bin/kasa_alert.sh queries VictoriaMetrics /api/v1/query
  for max(timestamp(kasa_power_watts)) and posts webhook alerts on staleness.
- **Grafana Visualization:** Dashboards in
  assets/visualizers/grafana/dashboards/kasa/dashboard.json aggregate per-node
  wattage with max by (device) and correlate power with GPU thermal telemetry.

## Testing Mandates

- Maintain 1:1 Seatbelt-safe Python unit test parity at
  agent/tests/python/mxy/agent/hardware/TestKasaTelemetry.py.
- Inject synthetic HardwareRegistry roots, ARP tables, and async Kasa discovery
  doubles to verify fail-closed control-plane gating, MAC normalization, and
  Influx Line Protocol output without live network access.
