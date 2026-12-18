import pytest

from approval_gate.protocol import (
    MAX_PREVIEW_BYTES,
    ProtocolError,
    Reply,
    parse_request,
    parse_timeout,
)

from conftest import demo_request


def test_valid_request_round_trips():
    req = parse_request(demo_request())
    assert req.service == "demo"
    assert req.scope("group-10m").grant_key == "demo:group:7"
    assert parse_request(req.to_json()) == req


@pytest.mark.parametrize(
    "over, code",
    [
        ({"v": 2}, "unsupported_version"),
        ({"v": None}, "unsupported_version"),
        ({"service": "Demo"}, "invalid_request"),
        ({"service": "-x"}, "invalid_request"),
        ({"action": ""}, "invalid_request"),
        ({"resource": ""}, "invalid_request"),
        ({"reason": "x" * 1025}, "invalid_request"),
        ({"preview": {"title": "t", "text": "x" * (MAX_PREVIEW_BYTES + 1)}}, "invalid_request"),
        ({"preview": "text"}, "invalid_request"),
        ({"match_keys": ["k"] * 17}, "invalid_request"),
        ({"match_keys": [""]}, "invalid_request"),
        ({"scopes": []}, "invalid_request"),
        ({"scopes": [{"id": "a", "label": "A", "ttl_s": 60}]}, "invalid_request"),
        ({"scopes": [{"id": "a", "label": "A", "ttl_s": True}]}, "invalid_request"),
        ({"scopes": [{"id": "a", "label": "A", "ttl_s": -1}]}, "invalid_request"),
        ({"scopes": [{"id": "a", "label": "A", "ttl_s": 0}] * 2}, "invalid_request"),
        ({"scopes": [{"id": f"s{i}", "label": "A", "ttl_s": 0} for i in range(9)]},
         "invalid_request"),
    ],
)
def test_invalid_requests_are_refused(over, code):
    with pytest.raises(ProtocolError) as ei:
        parse_request(demo_request(**over))
    assert ei.value.code == code


def test_preview_limit_counts_bytes_not_characters():
    # 3-byte characters: under the limit in characters, over it in bytes.
    text = "\u20ac" * (MAX_PREVIEW_BYTES // 3 + 1)
    with pytest.raises(ProtocolError):
        parse_request(demo_request(preview={"title": "", "text": text}))


def test_timeout_defaults_and_bounds():
    assert parse_timeout({}) == 120
    assert parse_timeout({"timeout_s": 5}) == 5
    with pytest.raises(ProtocolError):
        parse_timeout({"timeout_s": 0})
    with pytest.raises(ProtocolError):
        parse_timeout({"timeout_s": 3601})


def test_reply_error_raises():
    with pytest.raises(ProtocolError) as ei:
        Reply.from_json({"v": 1, "error": {"code": "bad_op", "message": "nope"}})
    assert ei.value.code == "bad_op"
