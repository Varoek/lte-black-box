import time

from app import metrics


def test_empty_database_still_exports_ip_counter(database):
    text = metrics.render()
    assert "lte_ip_changes_total 0.0" in text
    assert "lte_ping_ms{" not in text


def test_healthy_round_is_exported(add_round):
    add_round(int(time.time()))
    text = metrics.render()
    assert 'lte_ping_ms{target="1.1.1.1"} 40.0' in text
    assert 'lte_state{state="ok"} 1.0' in text
    assert "lte_state_code 0.0" in text


def test_dead_link_omits_missing_samples(add_round):
    add_round(int(time.time()), state="down", cf_loss=100, cf_ms=None,
              g_loss=100, g_ms=None, dns_cf=None, code=None, http_ms=None)
    text = metrics.render()
    assert "lte_ping_ms{" not in text
    assert not any(line.startswith("lte_http_ms ") for line in text.splitlines())
    assert 'lte_ping_loss_percent{target="1.1.1.1"} 100.0' in text
    assert "lte_state_code 2.0" in text


def test_ip_changes_ignore_the_first_address(add_ip):
    now = int(time.time())
    add_ip(now - 100, "1.2.3.4")
    add_ip(now - 50, "5.6.7.8")
    assert "lte_ip_changes_total 1.0" in metrics.render()
