"""Failure messages of the shared domain-test helpers."""

import re

import pytest

from bridge.tests.domain_fakes import collect_until


@pytest.mark.asyncio
async def test_collect_until_timeout_reports_count_and_every_packet_in_full():
    long_message = "memory_unavailable: " + "x" * 2000
    packets = [
        {"type": "domain_ack", "request_id": "run-1"},
        {"type": "domain_result", "request_id": "run-1", "text": "first"},
        {"type": "domain_error", "request_id": "run-2", "message": long_message},
    ]

    with pytest.raises(AssertionError) as raised:
        await collect_until(None, packets, 2, timeout=0)

    message = str(raised.value)
    assert "2 domain_result packet(s) not received within 0 s" in message
    assert "received 3 packet(s)" in message
    assert "'domain_ack'" in message
    assert "'first'" in message
    assert "'run-2'" in message
    assert long_message in re.sub(r"'\s+'", "", message)
