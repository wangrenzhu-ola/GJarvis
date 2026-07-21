"""Read-only stdlib MCP server for the fixed Metabase card 5805."""

from __future__ import annotations

import datetime as dt
import json
import os
import socket
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Optional

CARD_ID = 5805
DEFAULT_SECRET_FILE = "/opt/data/secrets/metabase.env"
CREDENTIAL_KEYS = {
    "URL": ("METABASE_URL", "VIDEO_METABASE_URL"),
    "USERNAME": ("METABASE_USERNAME", "VIDEO_BIZ_USERNAME"),
    "PASSWORD": ("METABASE_PASSWORD", "VIDEO_BIZ_PASSWORD"),
    "ACCESS_CODE": ("METABASE_ACCESS_CODE", "VIDEO_BIZ_ACCESS_CODE"),
}
SECRET_KEYS = frozenset(key for keys in CREDENTIAL_KEYS.values() for key in keys)
ERROR_CODES = {
    "permission_or_access_code_error",
    "invalid_parameters",
    "empty_data",
    "metabase_timeout",
    "metabase_unavailable",
    "metabase_error",
    "configuration_error",
}


class PublicError(Exception):
    def __init__(self, code: str, message: str):
        if code not in ERROR_CODES:
            code, message = "metabase_error", "Metabase request failed"
        self.code = code
        self.message = message
        super().__init__(code)

    def as_dict(self) -> dict[str, str]:
        return {"error": self.code, "message": self.message}


@dataclass(frozen=True)
class Settings:
    url: str
    username: str
    password: str
    access_code: str
    timeout: float = 15.0
    parameter_targets: Optional[Mapping[str, Any]] = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "Settings":
        values: dict[str, str] = {}
        configured_path = env.get("METABASE_SECRET_FILE", "").strip()
        secret_path = configured_path or DEFAULT_SECRET_FILE
        if configured_path or os.path.exists(secret_path):
            values.update(_read_secret_file(secret_path))

        # Explicit process environment wins over the file; generic names win over
        # legacy production aliases.
        values.update({key: env[key] for key in SECRET_KEYS if key in env})
        credentials = {
            name: next((values[key] for key in keys if key in values), "")
            for name, keys in CREDENTIAL_KEYS.items()
        }
        if any(not value.strip() for value in credentials.values()):
            raise PublicError("configuration_error", "Required Metabase configuration is missing")
        try:
            timeout = float(env.get("METABASE_TIMEOUT_SECONDS", "15"))
            if timeout <= 0:
                raise ValueError
            targets_raw = env.get("METABASE_PARAMETER_TARGETS", "")
            targets = json.loads(targets_raw) if targets_raw else None
            if targets is not None and not isinstance(targets, dict):
                raise ValueError
        except (ValueError, TypeError, json.JSONDecodeError):
            raise PublicError("configuration_error", "Metabase configuration is invalid") from None
        return cls(credentials["URL"].rstrip("/"), credentials["USERNAME"], credentials["PASSWORD"], credentials["ACCESS_CODE"], timeout, targets)


def _read_secret_file(path: str) -> dict[str, str]:
    """Parse only the credential assignments we understand, without shell expansion."""
    try:
        with open(path, encoding="utf-8") as secret_file:
            lines = secret_file.readlines()
    except (OSError, UnicodeError):
        raise PublicError("configuration_error", "Metabase secret file is invalid") from None

    values: dict[str, str] = {}
    try:
        for raw_line in lines:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            key, separator, value = line.partition("=")
            key = key.strip()
            if not separator:
                raise ValueError
            # Shared secret files may contain credentials for other services. Ignore
            # those assignments without interpreting or validating their values.
            if key not in SECRET_KEYS:
                continue
            value = value.strip()
            if key in values or not value:
                raise ValueError
            if value[:1] in ("'", '"'):
                if len(value) < 2 or value[-1] != value[0]:
                    raise ValueError
                value = value[1:-1]
            if not value or "\x00" in value or "\n" in value or "\r" in value:
                raise ValueError
            values[key] = value
    except ValueError:
        raise PublicError("configuration_error", "Metabase secret file is invalid") from None
    if not values:
        raise PublicError("configuration_error", "Metabase secret file is invalid")
    return values


DEFAULT_TYPES = {
    "start_day": "date/single",
    "end_day": "date/single",
    "access_code": "text",
    "platform": "text",
    "channel_name": "text",
    "user_name": "text",
}


def _target(name: str, overrides: Optional[Mapping[str, Any]]) -> Any:
    target = overrides.get(name) if overrides else None
    return target if target is not None else ["variable", ["template-tag", name]]


def build_parameters(start_date: str, end_date: str, access_code: str, platform: str = "", optimizer: str = "", team: str = "", targets: Optional[Mapping[str, Any]] = None) -> list[dict[str, Any]]:
    values = {
        "start_day": start_date,
        "end_day": end_date,
        "access_code": access_code,
    }
    values.update((name, value) for name, value in (
        ("platform", platform),
        ("channel_name", optimizer),
        ("user_name", team),
    ) if value)
    return [{"type": DEFAULT_TYPES[name], "target": _target(name, targets), "value": value} for name, value in values.items()]


def _date(value: Any, name: str, required: bool = True) -> str:
    if not value and not required:
        return ""
    if not isinstance(value, str):
        raise PublicError("invalid_parameters", f"{name} must be YYYY-MM-DD")
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError:
        raise PublicError("invalid_parameters", f"{name} must be YYYY-MM-DD") from None
    if parsed.isoformat() != value:
        raise PublicError("invalid_parameters", f"{name} must be YYYY-MM-DD")
    return value


def validate_arguments(arguments: Any, dates_required: bool) -> dict[str, str]:
    if not isinstance(arguments, dict):
        raise PublicError("invalid_parameters", "Tool arguments must be an object")
    allowed = {"start_date", "end_date", "optimizer", "team", "platform"}
    if set(arguments) - allowed:
        raise PublicError("invalid_parameters", "Unknown parameter")
    start_present, end_present = bool(arguments.get("start_date")), bool(arguments.get("end_date"))
    if not dates_required and start_present != end_present:
        raise PublicError("invalid_parameters", "start_date and end_date must be provided together")
    start = _date(arguments.get("start_date"), "start_date", dates_required) if (dates_required or start_present) else ""
    end = _date(arguments.get("end_date"), "end_date", dates_required) if (dates_required or end_present) else ""
    if start and end and start > end:
        raise PublicError("invalid_parameters", "start_date must not be after end_date")
    result = {"start_date": start, "end_date": end}
    for name in ("optimizer", "team", "platform"):
        value = arguments.get(name, "")
        if not isinstance(value, str):
            raise PublicError("invalid_parameters", f"{name} must be a string")
        result[name] = value.strip()
    return result


class MetabaseClient:
    def __init__(self, settings: Settings, opener: Any = None):
        self.settings = settings
        self.opener = opener or urllib.request.build_opener()

    def _post(self, path: str, body: Mapping[str, Any], session: str = "") -> Any:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if session:
            headers["X-Metabase-Session"] = session
        request = urllib.request.Request(self.settings.url + path, data=json.dumps(body).encode(), headers=headers, method="POST")
        try:
            response = self.opener.open(request, timeout=self.settings.timeout)
            raw = response.read()
            return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403) or (path == "/api/session" and exc.code == 400) or (path.startswith("/api/card/") and exc.code == 404):
                raise PublicError("permission_or_access_code_error", "Metabase authentication or access code was rejected") from None
            if exc.code == 400:
                try:
                    error_body = exc.read(8192).decode("utf-8", "ignore").lower()
                except Exception:
                    error_body = ""
                if any(marker in error_body for marker in ("access_code", "access code", "permission", "unauthorized", "forbidden")):
                    raise PublicError("permission_or_access_code_error", "Metabase authentication or access code was rejected") from None
                if path.startswith("/api/card/"):
                    raise PublicError("invalid_parameters", "Metabase rejected the card parameters") from None
            if exc.code in (502, 503, 504):
                raise PublicError("metabase_unavailable", "Metabase is unavailable") from None
            raise PublicError("metabase_error", "Metabase request failed") from None
        except (socket.timeout, TimeoutError):
            raise PublicError("metabase_timeout", "Metabase request timed out") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, (socket.timeout, TimeoutError)):
                raise PublicError("metabase_timeout", "Metabase request timed out") from None
            raise PublicError("metabase_unavailable", "Metabase is unavailable") from None
        except (ConnectionError, OSError):
            raise PublicError("metabase_unavailable", "Metabase is unavailable") from None
        except (json.JSONDecodeError, UnicodeError, AttributeError, TypeError):
            raise PublicError("metabase_error", "Metabase returned an invalid response") from None

    def query(self, args: Mapping[str, str]) -> list[dict[str, Any]]:
        login = self._post("/api/session", {"username": self.settings.username, "password": self.settings.password})
        token = login.get("id") if isinstance(login, dict) else None
        if not isinstance(token, str) or not token:
            raise PublicError("permission_or_access_code_error", "Metabase authentication or access code was rejected")
        body = {"parameters": build_parameters(args["start_date"], args["end_date"], self.settings.access_code, args["platform"], args["optimizer"], args["team"], self.settings.parameter_targets)}
        result = self._post(f"/api/card/{CARD_ID}/query/json", body, token)
        if isinstance(result, dict):
            text = json.dumps(result, ensure_ascii=False).lower()
            if "access_code" in text or "permission" in text or "unauthorized" in text or "forbidden" in text:
                raise PublicError("permission_or_access_code_error", "Metabase authentication or access code was rejected")
            raise PublicError("metabase_error", "Metabase request failed")
        if not isinstance(result, list):
            raise PublicError("metabase_error", "Metabase returned an invalid response")
        return result


ALIASES = {
    "date": ("date", "日期", "时间", "day", "统计日期"),
    "optimizer": ("optimizer", "优化师", "投手", "渠道名称", "channel_name", "渠道"),
    "team": ("team", "团队", "投放团队", "组别", "用户名", "user_name", "小组"),
    "spend": ("spend", "消耗", "广告花费", "花费", "成本"),
    "revenue": ("revenue", "收入", "调整的首日收入", "营收", "流水"),
    "roi": ("roi", "ROI", "调整的首日ROI", "回报率"),
}
SUMMARY = ("合计", "汇总", "总计", "summary", "total")


def _pick(row: Mapping[str, Any], names: tuple[str, ...]) -> Any:
    folded = {str(key).strip().lower(): value for key, value in row.items()}
    for name in names:
        if name.lower() in folded:
            return folded[name.lower()]
    return None


def _number(value: Any) -> Any:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    try:
        number = Decimal(str(value).replace(",", "").replace("%", "").strip())
        return int(number) if number == number.to_integral() else float(number)
    except (InvalidOperation, ValueError):
        return None


def normalize_rows(rows: list[Any]) -> list[dict[str, Any]]:
    output = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        optimizer = str(_pick(row, ALIASES["optimizer"]) or "").strip()
        team = str(_pick(row, ALIASES["team"]) or "").strip()
        marker = (optimizer + " " + team).lower()
        if not optimizer or optimizer.strip("_") == "" or any(word in marker for word in SUMMARY):
            continue
        output.append({
            "date": _pick(row, ALIASES["date"]),
            "optimizer": optimizer,
            "team": team,
            "spend": _number(_pick(row, ALIASES["spend"])),
            "revenue": _number(_pick(row, ALIASES["revenue"])),
            "roi": _number(_pick(row, ALIASES["roi"])),
        })
    return output


GET_SCHEMA = {
    "type": "object",
    "properties": {
        "start_date": {"type": "string", "format": "date"}, "end_date": {"type": "string", "format": "date"},
        "optimizer": {"type": "string"}, "team": {"type": "string"}, "platform": {"type": "string"},
    },
    "required": ["start_date", "end_date"], "additionalProperties": False,
}
LIST_SCHEMA = {"type": "object", "properties": {"start_date": {"type": "string", "format": "date"}, "end_date": {"type": "string", "format": "date"}, "platform": {"type": "string"}}, "additionalProperties": False}
TOOLS = [
    {"name": "get_optimizer_spend", "description": "Read normalized optimizer spend and revenue from fixed Metabase card 5805.", "inputSchema": GET_SCHEMA},
    {"name": "list_optimizers", "description": "List optimizer and team mappings visible in fixed Metabase card 5805.", "inputSchema": LIST_SCHEMA},
]


def call_tool(name: str, arguments: Any, client: Optional[MetabaseClient] = None) -> dict[str, Any]:
    try:
        if name not in {"get_optimizer_spend", "list_optimizers"}:
            raise PublicError("invalid_parameters", "Unknown tool")
        args = validate_arguments(arguments, name == "get_optimizer_spend")
        active_client = client or MetabaseClient(Settings.from_env())
        data = normalize_rows(active_client.query(args))
        if not data:
            raise PublicError("empty_data", "No matching data was returned")
        if name == "list_optimizers":
            optimizer_teams = sorted({(row["optimizer"], row["team"]) for row in data})
            payload: dict[str, Any] = {"source_card_id": CARD_ID, "row_count": len(optimizer_teams), "query_date_range": {"start_date": args["start_date"], "end_date": args["end_date"]}, "data": [{"optimizer": optimizer, "team": team} for optimizer, team in optimizer_teams]}
        else:
            payload = {"source_card_id": CARD_ID, "row_count": len(data), "query_date_range": {"start_date": args["start_date"], "end_date": args["end_date"]}, "data": data}
        return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "structuredContent": payload, "isError": False}
    except PublicError as exc:
        payload = exc.as_dict()
        return {"content": [{"type": "text", "text": json.dumps(payload)}], "structuredContent": payload, "isError": True}
    except Exception:
        payload = PublicError("metabase_error", "Metabase request failed").as_dict()
        return {"content": [{"type": "text", "text": json.dumps(payload)}], "structuredContent": payload, "isError": True}


def dispatch(message: Mapping[str, Any]) -> Optional[dict[str, Any]]:
    request_id = message.get("id")
    method = message.get("method")
    if request_id is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}}, "serverInfo": {"name": "gjarvis-metabase-card-5805", "version": "1.0.0"}}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = message.get("params", {})
        result = call_tool(params.get("name", "") if isinstance(params, dict) else "", params.get("arguments", {}) if isinstance(params, dict) else {})
    else:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "Method not found"}}
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def main() -> int:
    for line in sys.stdin:
        try:
            message = json.loads(line)
            response = dispatch(message) if isinstance(message, dict) else None
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False, separators=(",", ":")) + "\n")
                sys.stdout.flush()
        except (json.JSONDecodeError, TypeError):
            sys.stdout.write('{"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}\n')
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
