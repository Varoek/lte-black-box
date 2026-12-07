from app.collector import PING_LOSS, PING_RTT

GOOD = (
    "3 packets transmitted, 3 received, 0% packet loss, time 602ms\n"
    "rtt min/avg/max/mdev = 38.123/41.456/45.001/2.9 ms"
)
DEAD = "3 packets transmitted, 0 received, 100% packet loss, time 2050ms"


def test_parses_loss_and_average_rtt():
    assert float(PING_LOSS.search(GOOD).group(1)) == 0.0
    assert float(PING_RTT.search(GOOD).group(1)) == 41.456


def test_dead_link_has_full_loss_and_no_rtt():
    assert float(PING_LOSS.search(DEAD).group(1)) == 100.0
    assert PING_RTT.search(DEAD) is None
