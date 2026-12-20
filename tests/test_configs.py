"""Static safety checks: the demo must not reference real hosts or secrets."""
import ipaddress
import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_FILES = [p for p in ROOT.rglob("*") if p.is_file() and p.suffix in {".yml", ".yaml", ".json", ".py", ".md", ".example"} and "tests" not in p.parts]
ALLOWED_HOSTS = {"localhost", "prometheus", "alertmanager", "grafana", "node-exporter", "blackbox-exporter", "synthetic-exporter", "demo-web"}


def test_yaml_and_json_parse():
    for p in ROOT.rglob("*.yml"):
        yaml.safe_load(p.read_text())
    for p in ROOT.rglob("*.json"):
        json.loads(p.read_text())


def test_no_ip_addresses_except_loopback():
    for p in CONFIG_FILES:
        for m in re.finditer(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", p.read_text()):
            try:
                ip = ipaddress.ip_address(m.group())
            except ValueError:
                continue  # version strings
            assert ip.is_loopback, f"{p}: non-loopback IP {ip}"


def test_scrape_targets_are_compose_services():
    cfg = yaml.safe_load((ROOT / "prometheus/prometheus.yml").read_text())
    for job in cfg["scrape_configs"]:
        for sc in job.get("static_configs", []):
            for t in sc["targets"]:
                host = re.sub(r"^https?://", "", t).split("/")[0].split(":")[0]
                assert host in ALLOWED_HOSTS, f"{job['job_name']}: unexpected host {host}"


def test_no_published_ports_beyond_loopback():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    for name, svc in compose["services"].items():
        for port in svc.get("ports", []):
            assert str(port).startswith("127.0.0.1:"), f"{name} publishes {port} on all interfaces"


def test_no_real_secrets_committed():
    assert not (ROOT / ".env").exists()
    pattern = re.compile(r"(ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|xox[bp]-)")
    for p in CONFIG_FILES:
        assert not pattern.search(p.read_text()), p
