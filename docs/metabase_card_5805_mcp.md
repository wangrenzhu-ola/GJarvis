# Metabase card 5805 read-only MCP

This stdlib-only JSON-RPC stdio server exposes exactly one Metabase card and two
read-only tools. It cannot select another card, endpoint, or execute arbitrary SQL.

## Configuration

Set credentials in the existing server-side secret file; do not put credential values
in MCP configuration, tool arguments, command lines, or logs. By default, the server
reads `/opt/data/secrets/metabase.env` when that file exists. The file may use either
the generic names or the existing production aliases:

```dotenv
METABASE_URL=...
METABASE_USERNAME=...
METABASE_PASSWORD=...
METABASE_ACCESS_CODE=...

# Existing production names are also recognized:
VIDEO_METABASE_URL=...
VIDEO_BIZ_USERNAME=...
VIDEO_BIZ_PASSWORD=...
VIDEO_BIZ_ACCESS_CODE=...
```

Generic `METABASE_*` process-environment values remain supported and take precedence
over file values and `VIDEO_*` aliases. Non-credential options remain ordinary
server-side environment variables:

```sh
export METABASE_TIMEOUT_SECONDS='15' # optional
```

For explicit operations and tests only, `METABASE_SECRET_FILE` can select another
file. Do not accept this path from MCP input or untrusted users: an arbitrary path
would let the process attempt to read other files accessible to its OS account.
An explicitly selected missing, empty, malformed, duplicate-key, or unknown-key file
fails with a sanitized `configuration_error`; neither its path nor contents are
returned. The MCP process OS user must have read access to the selected file.

Use a least-privilege Metabase account that can only read card 5805 and its backing
data. Never commit these values. The server does not log request bodies, credentials,
session IDs, access codes, upstream response bodies, or raw exceptions. Stdout is
reserved for MCP JSON-RPC messages.

Card parameters default to standard Metabase template-tag targets. If this card uses
a different target structure, set `METABASE_PARAMETER_TARGETS` to a JSON object keyed
by `start_day`, `end_day`, `access_code`, `platform`, `channel_name`, or `user_name`.
The public `optimizer` argument maps to the card's `channel_name` tag, while the public
`team` argument maps to its `user_name` tag. A separate `team` template tag is not sent.
For example:

```sh
export METABASE_PARAMETER_TARGETS='{"user_name":["dimension",["field",123,null]]}'
```

This changes parameter target shapes only; it cannot change the fixed URL path or
card ID.

## Run / deployment

After installing this repository (`python -m pip install .`), configure an MCP client:

```json
{
  "mcpServers": {
    "optimizer-spend": {
      "command": "gjarvis-metabase-mcp"
    }
  }
}
```

No credential-bearing `env` block is needed when the default secret file is mounted
and readable. For an explicit operational override, the `env` block should contain
only `METABASE_SECRET_FILE`, never the credentials themselves.

For a source checkout, use `python -m gjarvis.metabase_mcp` with `PYTHONPATH=src`.
The server logs in via `POST /api/session`, then calls only
`POST /api/card/5805/query/json` with a timeout.

## Tools

- `get_optimizer_spend`: required `start_date`, `end_date` in strict `YYYY-MM-DD`;
  optional `optimizer`, `team`, `platform`.
- `list_optimizers`: optional paired `start_date`/`end_date`, and optional `platform`.

A successful spend response has fixed fields:

```json
{
  "source_card_id": 5805,
  "row_count": 1,
  "query_date_range": {"start_date": "2026-07-01", "end_date": "2026-07-01"},
  "data": [{"date": "2026-07-01", "optimizer": "Alice", "team": "Growth", "spend": 100, "revenue": 200, "roi": 2}]
}
```

`list_optimizers` returns sorted, unique optimizer/team mappings (and `row_count`
counts those mappings):

```json
{
  "source_card_id": 5805,
  "row_count": 2,
  "query_date_range": {"start_date": "", "end_date": ""},
  "data": [
    {"optimizer": "Alice", "team": "Growth 1"},
    {"optimizer": "Bob", "team": "Growth 2"}
  ]
}
```

Chinese card column names are normalized to `date`, `optimizer`, `team`, `spend`,
`revenue`, and `roi`; blank, underscore-only, summary, and total rows are removed.
Public structured error codes are limited to `permission_or_access_code_error`,
`invalid_parameters`, `empty_data`, `metabase_timeout`, `metabase_unavailable`,
`metabase_error`, and `configuration_error`.
