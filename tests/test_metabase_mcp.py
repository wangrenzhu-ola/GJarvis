import io
import json
import socket
import urllib.error
from pathlib import Path

import pytest

from gjarvis.metabase_mcp import (
    MetabaseClient,
    PublicError,
    Settings,
    build_parameters,
    call_tool,
    dispatch,
    validate_arguments,
)


class Response:
    def __init__(self, value):
        self.value = value

    def read(self):
        return json.dumps(self.value, ensure_ascii=False).encode()


class Opener:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append((request, timeout))
        value = next(self.responses)
        if isinstance(value, Exception):
            raise value
        return Response(value)


def settings(**changes):
    values = dict(url="https://metabase.example", username="user", password="secret-password", access_code="secret-code", timeout=2)
    values.update(changes)
    return Settings(**values)


def text(result):
    return json.loads(result["content"][0]["text"])


def test_success_normalizes_chinese_keys_and_filters_summary_rows():
    opener = Opener([
        {"id": "session-token"},
        [
            {"日期": "2026-07-01", "优化师": "Alice", "团队": "增长一组", "消耗": "1,250.50", "收入": 2500, "ROI": "2.0"},
            {"日期": "2026-07-01", "优化师": "_", "团队": "增长一组", "消耗": 10},
            {"日期": "2026-07-01", "优化师": "总计", "团队": "", "消耗": 1260.5},
            {"日期": "2026-07-01", "优化师": "", "团队": "增长一组", "消耗": 10},
        ],
    ])
    client = MetabaseClient(settings(), opener)
    result = call_tool("get_optimizer_spend", {"start_date": "2026-07-01", "end_date": "2026-07-02", "platform": "Meta"}, client)

    assert result["isError"] is False
    assert result["structuredContent"] == {
        "source_card_id": 5805,
        "row_count": 1,
        "query_date_range": {"start_date": "2026-07-01", "end_date": "2026-07-02"},
        "data": [{"date": "2026-07-01", "optimizer": "Alice", "team": "增长一组", "spend": 1250.5, "revenue": 2500, "roi": 2}],
    }
    assert [request.full_url for request, _ in opener.requests] == [
        "https://metabase.example/api/session",
        "https://metabase.example/api/card/5805/query/json",
    ]
    query = json.loads(opener.requests[1][0].data)
    params = {item["target"][1][1]: item["value"] for item in query["parameters"]}
    assert params == {"start_day": "2026-07-01", "end_day": "2026-07-02", "access_code": "secret-code", "platform": "Meta"}


def test_custom_parameter_target_structure():
    params = build_parameters("2026-01-01", "2026-01-02", "code", team="Growth", targets={"team": ["dimension", ["field", 123, None]]})
    # Config key is the actual card template-tag name (user_name), not the public alias.
    assert params[-1]["target"] == ["variable", ["template-tag", "user_name"]]
    params = build_parameters("2026-01-01", "2026-01-02", "code", team="Growth", targets={"user_name": ["dimension", ["field", 123, None]]})
    assert params[-1]["target"] == ["dimension", ["field", 123, None]]


def test_parameter_contract_maps_public_optimizer_and_team_to_card_tags():
    params = build_parameters("2026-01-01", "2026-01-02", "code", optimizer="Alice", team="Growth")
    values = {item["target"][1][1]: item["value"] for item in params}
    assert values == {
        "start_day": "2026-01-01",
        "end_day": "2026-01-02",
        "access_code": "code",
        "channel_name": "Alice",
        "user_name": "Growth",
    }


def test_parameter_contract_omits_empty_optional_card_filters():
    params = build_parameters("2026-01-01", "2026-01-02", "code")
    assert [(item["target"][1][1], item["value"]) for item in params] == [
        ("start_day", "2026-01-01"),
        ("end_day", "2026-01-02"),
        ("access_code", "code"),
    ]


def test_real_card_5805_receipt_labels_normalize():
    opener = Opener([
        {"id": "session-token"},
        [{
            "日期": "2026-07-01",
            "优化师": "Alice",
            "投放团队": "增长一组",
            "广告花费": "1,250.50",
            "调整的首日收入": "2,500",
            "调整的首日ROI": "2.0",
        }],
    ])

    result = call_tool(
        "get_optimizer_spend",
        {"start_date": "2026-07-01", "end_date": "2026-07-01"},
        MetabaseClient(settings(), opener),
    )

    assert result["structuredContent"]["data"] == [{
        "date": "2026-07-01",
        "optimizer": "Alice",
        "team": "增长一组",
        "spend": 1250.5,
        "revenue": 2500,
        "roi": 2,
    }]


def test_access_error_maps_to_public_error_without_secret():
    error = urllib.error.HTTPError("https://metabase.example/api/session", 403, "secret-password secret-code", {}, io.BytesIO(b'{"message":"secret-code"}'))
    result = call_tool("get_optimizer_spend", {"start_date": "2026-01-01", "end_date": "2026-01-02"}, MetabaseClient(settings(), Opener([error])))
    rendered = json.dumps(result)
    assert text(result)["error"] == "permission_or_access_code_error"
    assert "secret-password" not in rendered
    assert "secret-code" not in rendered


def test_access_code_error_body_maps_without_rendering_body():
    error = urllib.error.HTTPError("https://metabase.example/api/card/5805/query/json", 400, "bad", {}, io.BytesIO(b'{"message":"invalid access_code secret-code"}'))
    client = MetabaseClient(settings(), Opener([{"id": "token"}, error]))
    result = call_tool("get_optimizer_spend", {"start_date": "2026-01-01", "end_date": "2026-01-02"}, client)
    assert text(result)["error"] == "permission_or_access_code_error"
    assert "secret-code" not in json.dumps(result)


def test_url_error_caused_by_socket_timeout_maps_to_timeout():
    error = urllib.error.URLError(socket.timeout("timed out"))
    client = MetabaseClient(settings(), Opener([error]))
    result = call_tool("get_optimizer_spend", {"start_date": "2026-01-01", "end_date": "2026-01-02"}, client)

    assert result["isError"] is True
    assert text(result)["error"] == "metabase_timeout"


@pytest.mark.parametrize("body", [
    b'{"message":"missing required parameter: start_day"}',
    b'{"message":"invalid parameter value"}',
])
def test_card_query_bad_parameters_map_to_invalid_parameters(body):
    error = urllib.error.HTTPError("https://metabase.example/api/card/5805/query/json", 400, "bad request", {}, io.BytesIO(body))
    client = MetabaseClient(settings(), Opener([{"id": "token"}, error]))
    result = call_tool("get_optimizer_spend", {"start_date": "2026-01-01", "end_date": "2026-01-02"}, client)

    assert result["isError"] is True
    assert text(result)["error"] == "invalid_parameters"


@pytest.mark.parametrize("status", [401, 403, 404])
def test_card_query_access_statuses_keep_permission_mapping(status):
    error = urllib.error.HTTPError("https://metabase.example/api/card/5805/query/json", status, "access denied", {}, io.BytesIO(b""))
    client = MetabaseClient(settings(), Opener([{"id": "token"}, error]))
    result = call_tool("get_optimizer_spend", {"start_date": "2026-01-01", "end_date": "2026-01-02"}, client)

    assert text(result)["error"] == "permission_or_access_code_error"


@pytest.mark.parametrize("arguments", [
    {"start_date": "07/01/2026", "end_date": "2026-07-02"},
    {"start_date": "2026-07-03", "end_date": "2026-07-02"},
    {"start_date": "2026-07-01", "end_date": "2026-07-02", "endpoint": "https://evil"},
])
def test_parameter_errors(arguments):
    result = call_tool("get_optimizer_spend", arguments)
    assert result["isError"] is True
    assert text(result)["error"] == "invalid_parameters"


def test_list_optimizers_optional_range_and_discovery():
    listed = dispatch({"jsonrpc": "2.0", "id": 7, "method": "tools/list"})
    tools = listed["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["get_optimizer_spend", "list_optimizers"]
    assert tools[0]["inputSchema"]["required"] == ["start_date", "end_date"]
    assert "required" not in tools[1]["inputSchema"]

    client = MetabaseClient(settings(), Opener([{"id": "token"}, [
        {"优化师": "Bob", "团队": "Growth 2"},
        {"优化师": "Alice", "团队": "Growth 1"},
        {"优化师": "Bob", "团队": "Growth 2"},
        {"优化师": "Bob", "团队": "Growth 1"},
    ]]))
    result = call_tool("list_optimizers", {}, client)
    assert result["structuredContent"]["data"] == [
        {"optimizer": "Alice", "team": "Growth 1"},
        {"optimizer": "Bob", "team": "Growth 1"},
        {"optimizer": "Bob", "team": "Growth 2"},
    ]
    assert result["structuredContent"]["row_count"] == 3


def test_list_requires_dates_as_pair():
    with pytest.raises(PublicError) as exc:
        validate_arguments({"start_date": "2026-01-01"}, False)
    assert exc.value.code == "invalid_parameters"


def test_missing_configuration_is_sanitized(monkeypatch):
    monkeypatch.setattr("gjarvis.metabase_mcp.os.path.exists", lambda _path: False)
    with pytest.raises(PublicError) as exc:
        Settings.from_env({})
    assert exc.value.code == "configuration_error"
    assert exc.value.message == "Required Metabase configuration is missing"


def test_settings_uses_default_secret_file_when_present(tmp_path, monkeypatch):
    secret_file = tmp_path / "metabase.env"
    secret_file.write_text(
        "METABASE_URL=https://default.example\n"
        "METABASE_USERNAME=default-user\n"
        "METABASE_PASSWORD=default-password\n"
        "METABASE_ACCESS_CODE=default-code\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("gjarvis.metabase_mcp.DEFAULT_SECRET_FILE", str(secret_file))
    assert Settings.from_env({}).url == "https://default.example"


def test_settings_loads_video_aliases_from_explicit_secret_file(tmp_path, capsys):
    secret_file = tmp_path / "metabase.env"
    secret_file.write_text(
        "VIDEO_METABASE_URL=https://video-metabase.example/\n"
        "VIDEO_BIZ_USERNAME=fixture-user\n"
        "VIDEO_BIZ_PASSWORD='fixture-password'\n"
        'VIDEO_BIZ_ACCESS_CODE="fixture-code"\n',
        encoding="utf-8",
    )

    loaded = Settings.from_env({"METABASE_SECRET_FILE": str(secret_file)})

    assert loaded == Settings(
        url="https://video-metabase.example",
        username="fixture-user",
        password="fixture-password",
        access_code="fixture-code",
    )
    assert capsys.readouterr() == ("", "")


def test_settings_ignores_unrelated_assignments_in_shared_secret_file(capsys):
    secret_file = Path(__file__).parent / "fixtures" / "shared_metabase.env"

    loaded = Settings.from_env({"METABASE_SECRET_FILE": str(secret_file)})

    assert loaded == Settings(
        url="https://video-metabase.example",
        username="fixture-user",
        password="fixture-password",
        access_code="fixture-code",
    )
    assert capsys.readouterr() == ("", "")


def test_generic_environment_overrides_secret_file_aliases(tmp_path):
    secret_file = tmp_path / "metabase.env"
    secret_file.write_text(
        "VIDEO_METABASE_URL=https://video-metabase.example\n"
        "VIDEO_BIZ_USERNAME=file-user\n"
        "VIDEO_BIZ_PASSWORD=file-password\n"
        "VIDEO_BIZ_ACCESS_CODE=file-code\n",
        encoding="utf-8",
    )
    loaded = Settings.from_env({
        "METABASE_SECRET_FILE": str(secret_file),
        "METABASE_URL": "https://generic.example/",
        "METABASE_USERNAME": "env-user",
        "METABASE_PASSWORD": "env-password",
        "METABASE_ACCESS_CODE": "env-code",
    })
    assert (loaded.url, loaded.username, loaded.password, loaded.access_code) == (
        "https://generic.example", "env-user", "env-password", "env-code"
    )


@pytest.mark.parametrize("contents", [
    "",
    "# comments only\n",
    "VIDEO_BIZ_PASSWORD\n",
    "UNRECOGNIZED=value\n",
    "VIDEO_BIZ_PASSWORD='unterminated\n",
])
def test_empty_or_malformed_secret_file_is_sanitized(tmp_path, contents):
    secret_file = tmp_path / "metabase.env"
    secret_file.write_text(contents, encoding="utf-8")

    with pytest.raises(PublicError) as exc:
        Settings.from_env({"METABASE_SECRET_FILE": str(secret_file)})

    assert exc.value.as_dict() == {
        "error": "configuration_error",
        "message": "Metabase secret file is invalid",
    }
    assert str(secret_file) not in str(exc.value.as_dict())
    if contents:
        assert contents not in str(exc.value.as_dict())


def test_explicit_missing_secret_file_is_configuration_error(tmp_path):
    missing = tmp_path / "missing.env"
    with pytest.raises(PublicError) as exc:
        Settings.from_env({"METABASE_SECRET_FILE": str(missing)})
    assert exc.value.code == "configuration_error"
    assert str(missing) not in exc.value.message
