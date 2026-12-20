import sys
from pathlib import Path

from prometheus_client import generate_latest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "synthetic_exporter"))
from exporter import DEMO_SITES, TABLESPACES, SyntheticCollector  # noqa: E402


def sample(c, name, **labels):
    v = c.registry.get_sample_value(name, labels)
    assert v is not None, (name, labels)
    return v


def test_exports_all_sites_and_tablespaces():
    c = SyntheticCollector(seed=1)
    c.update()
    for site in DEMO_SITES:
        assert sample(c, "smartops_demo_oracledb_up", site=site) in (0, 1)
        assert sample(c, "smartops_demo_oracledb_sessions", site=site) >= 0
        for ts in TABLESPACES:
            assert 0 <= sample(c, "smartops_demo_oracledb_tablespace_used_percent", site=site, tablespace=ts) <= 100


def test_marked_synthetic():
    c = SyntheticCollector(seed=1)
    assert sample(c, "smartops_demo_info", data="synthetic") == 1


def test_deterministic_for_seed():
    a, b = SyntheticCollector(seed=7), SyntheticCollector(seed=7)
    for _ in range(25):
        a.update(); b.update()
    assert generate_latest(a.registry) == generate_latest(b.registry)


def test_outage_injected_only_on_site_c():
    c = SyntheticCollector(seed=3)
    downs = {s: 0 for s in DEMO_SITES}
    for _ in range(50):
        c.update(outage_every=10)
        for s in DEMO_SITES:
            downs[s] += sample(c, "smartops_demo_oracledb_up", site=s) == 0
    assert downs["demo-site-c"] > 0
    assert downs["demo-site-a"] == downs["demo-site-b"] == 0


def test_outage_can_be_disabled():
    c = SyntheticCollector(seed=3)
    for _ in range(30):
        c.update(outage_every=0)
        assert sample(c, "smartops_demo_oracledb_up", site="demo-site-c") == 1
