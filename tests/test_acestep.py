import json

import pytest

from workbench.services.acestep import (
    AceStepError,
    _multipart_value,
    parse_task_result,
    unwrap_response,
)


def test_unwrap_response() -> None:
    assert unwrap_response({"code": 200, "data": {"task_id": "x"}, "error": None}) == {
        "task_id": "x"
    }


def test_unwrap_response_error() -> None:
    with pytest.raises(AceStepError, match="bad"):
        unwrap_response({"code": 500, "data": None, "error": "bad"})


def test_parse_task_result_json_string() -> None:
    record = {
        "file": "/v1/audio?path=x",
        "seed_value": "123",
        "dit_model": "acestep-v15-xl-turbo",
    }
    task = {"status": 1, "result": json.dumps([record])}
    assert parse_task_result(task) == [record]


def test_parse_task_result_rejects_invalid_shape() -> None:
    with pytest.raises(AceStepError):
        parse_task_result({"status": 1, "result": json.dumps("not-a-list")})


def test_multipart_boolean_encoding() -> None:
    assert _multipart_value(True) == "true"
    assert _multipart_value(False) == "false"
    assert _multipart_value(["a"]) == '["a"]'
