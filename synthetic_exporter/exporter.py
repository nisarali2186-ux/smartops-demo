"""SmartOps synthetic demo exporter.

Emits *fabricated* Oracle-style and application metrics for three fictional
sites so the SmartOps dashboards and alert rules can be demonstrated without
touching any real database, client network or production system.

Nothing here connects to a database. All values come from a seeded random walk.
"""
from __future__ import annotations

import argparse
import math
import random
import time
from dataclasses import dataclass, field

from prometheus_client import CollectorRegistry, Gauge, start_http_server

DEMO_SITES = ("demo-site-a", "demo-site-b", "demo-site-c")
TABLESPACES = ("SYSTEM", "SYSAUX", "USERS", "APP_DATA")
WAIT_CLASSES = ("User I/O", "Concurrency", "Commit", "Network", "Other")


@dataclass
class SiteState:
    name: str
    rng: random.Random
    sessions: float = 40.0
    tablespace_pct: dict[str, float] = field(default_factory=dict)
    up: int = 1

    def step(self, tick: int, outage_every: int) -> None:
        # Sessions follow a daily-like sine plus noise.
        base = 60 + 35 * math.sin(tick / 30.0)
        self.sessions = max(1.0, base + self.rng.gauss(0, 6))
        for ts in TABLESPACES:
            cur = self.tablespace_pct.get(ts, self.rng.uniform(35, 70))
            cur = min(99.0, max(5.0, cur + self.rng.gauss(0.05, 0.4)))
            self.tablespace_pct[ts] = cur
        # Deterministic, short synthetic outage on demo-site-c to exercise alerts.
        self.up = 0 if (outage_every and self.name == "demo-site-c" and tick % outage_every < 5 and tick > 0) else 1


class SyntheticCollector:
    def __init__(self, seed: int, registry: CollectorRegistry | None = None) -> None:
        self.registry = registry or CollectorRegistry()
        self.sites = [SiteState(name=s, rng=random.Random(f"{seed}-{s}")) for s in DEMO_SITES]
        lbl = ["site"]
        self.up = Gauge("smartops_demo_oracledb_up", "Synthetic database availability (1=up)", lbl, registry=self.registry)
        self.sessions = Gauge("smartops_demo_oracledb_sessions", "Synthetic active session count", lbl, registry=self.registry)
        self.ts_used = Gauge("smartops_demo_oracledb_tablespace_used_percent", "Synthetic tablespace usage percent", lbl + ["tablespace"], registry=self.registry)
        self.wait = Gauge("smartops_demo_oracledb_wait_time_seconds", "Synthetic wait time by class over last interval", lbl + ["wait_class"], registry=self.registry)
        self.app_latency = Gauge("smartops_demo_app_response_seconds", "Synthetic application response time", lbl, registry=self.registry)
        self.info = Gauge("smartops_demo_info", "Marks every series from this exporter as synthetic", ["data"], registry=self.registry)
        self.info.labels(data="synthetic").set(1)
        self.tick = 0

    def update(self, outage_every: int = 120) -> None:
        for s in self.sites:
            s.step(self.tick, outage_every)
            self.up.labels(s.name).set(s.up)
            self.sessions.labels(s.name).set(round(s.sessions if s.up else 0, 1))
            for ts, pct in s.tablespace_pct.items():
                self.ts_used.labels(s.name, ts).set(round(pct, 2))
            for wc in WAIT_CLASSES:
                self.wait.labels(s.name, wc).set(round(abs(s.rng.gauss(0.4, 0.3)), 3))
            self.app_latency.labels(s.name).set(round(abs(s.rng.gauss(0.18, 0.05)) + (2.0 if not s.up else 0.0), 3))
        self.tick += 1


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=9161)
    p.add_argument("--interval", type=float, default=15.0)
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--outage-every", type=int, default=120, help="ticks between synthetic outages on demo-site-c (0 disables)")
    a = p.parse_args()
    c = SyntheticCollector(a.seed)
    start_http_server(a.port, registry=c.registry)
    while True:
        c.update(a.outage_every)
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
