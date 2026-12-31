# Feature Kasa: Technical Implementation

## Stateless Telegraf Collector Architecture

Feature Kasa operates without local SQLite database state. The thin CLI
entrypoint agent/features/kasa/bin/power_kasa.py delegates execution to
mxy.agent.hardware.KasaTelemetry, invoked periodically by Telegraf via the
inputs.exec plugin.

## Control-Plane Gate and HardwareRegistry Mapping

KasaTelemetry.isControlPlane() resolves cluster profile.json from evacuated
state/agent storage (or /hostfs inside Telegraf) and fails closed to False when
profile.json is absent or unreadable. Only the active control-plane node polls
Kasa HS300 power strips.

Outlet-to-node mappings are read from HardwareRegistry JSON records under
METACLAW_CONFIG/data/hardware/power/*.json rather than strip firmware aliases.
Each discovered strip MAC address is normalized and matched against its plugs
dictionary, emitting device=empty for unmapped sockets.

## Execution Flow

When power_kasa.py runs on the control plane, KasaTelemetry.exportMetrics()
executes the following steps:

1. Verify control-plane membership via isControlPlane(), exiting silently when
   False.
2. Load raw hardware records via HardwareRegistry and emit host_metadata
   active=1i lines for purchased compute nodes.
3. Discover HS300 strips using Linux ARP table lookups, configured static IPs,
   UDP broadcast discovery, and a bounded /24 unicast fallback sweep.
4. Poll each strip energy module for watts, volts, and amps per outlet and
   write Influx Line Protocol (kasa_power,device=UID) to stdout.

## Observability and VictoriaMetrics Alerting

- **Grafana Dashboard:** Time-series wattage and thermal views are defined in
  assets/visualizers/grafana/dashboards/kasa/dashboard.json.
- **VictoriaMetrics Watchdog:** agent/features/kasa/bin/kasa_alert.sh loads
  evacuated state/agent dotenv files and queries VictoriaMetrics at
  /api/v1/query for max(timestamp(kasa_power_watts)), posting a webhook alert
  when telemetry goes stale beyond KASA_ALERT_STALE_SEC (default 120 seconds).
- **VictoriaMetrics Alert Rules:** Threshold rules in data/alerts.yaml are
  evaluated by vmalert against VictoriaMetrics metrics.

## Testing Architecture

Unit tests live at agent/tests/python/mxy/agent/hardware/TestKasaTelemetry.py
with 1:1 parity against mxy.agent.hardware.KasaTelemetry. Tests inject offline
HardwareRegistry directories, synthetic ARP tables, and async Kasa discovery
doubles to verify fail-closed control-plane gating and Influx formatting inside
Seatbelt jails.
