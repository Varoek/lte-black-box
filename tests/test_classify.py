from app.collector import classify


def test_healthy_round_is_ok():
    assert classify(0, 40, 0, 45, 20, 200) == "ok"


def test_both_ping_targets_lost_is_down():
    assert classify(100, None, 100, None, None, None) == "down"


def test_one_ping_target_lost_is_only_degraded():
    assert classify(100, None, 0, 45, 20, 200) == "degraded"


def test_partial_packet_loss_is_degraded():
    assert classify(33.3, 40, 0, 45, 20, 200) == "degraded"


def test_slow_ping_is_degraded():
    assert classify(0, 400, 0, 45, 20, 200) == "degraded"


def test_dns_failure_is_degraded():
    assert classify(0, 40, 0, 45, None, 200) == "degraded"


def test_tunnel_server_error_is_degraded():
    assert classify(0, 40, 0, 45, 20, 502) == "degraded"


def test_tunnel_timeout_is_degraded():
    assert classify(0, 40, 0, 45, 20, None) == "degraded"
