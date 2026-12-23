"""Helpers for keeping credentials out of logs and user-facing errors."""

from collections.abc import Mapping, MutableMapping, MutableSequence
import re
from typing import Any

_REDACTED = "[redacted]"

# These names cover credentials used by trackers, torrent clients, and the
# authentication forms whose payloads are occasionally logged while debugging.
_SECRET_FIELD_NAMES = frozenset(
    {
        "announcekey",
        "announce_key",
        "api_key",
        "apikey",
        "api_token",
        "authorization",
        "auth",
        "authkey",
        "cookie",
        "password",
        "passkey",
        "rss_key",
        "rsskey",
        "session",
        "token",
        "torrent_pass",
        "torrent_passkey",
    }
)
_SECRET_FIELD_PATTERN = "|".join(
    re.escape(name) for name in sorted(_SECRET_FIELD_NAMES, key=len, reverse=True)
)

_SECRET_QUERY_PARAM = re.compile(
    rf"(?i)(?P<name>\b(?:{_SECRET_FIELD_PATTERN})=)"
    r"(?P<value>[^&\s\"'<>]+)"
)

# BeyondHD puts its API key directly after these API endpoints. UNIT3D uses
# ``/api/torrents/upload`` for the upload endpoint, so exclude the known route
# name to avoid making an otherwise useful URL look like a secret.
_SECRET_API_PATH = re.compile(
    r"(?i)(?P<prefix>/api/(?:upload|torrents)/(?!"
    r"(?:download|filter|upload)(?=[/?\s:)>]|$))"
    r")(?:[^/?\s\"'<>:),\]}]+)"
)

# UNIT3D can put a user-specific key in the final component of the generated
# torrent download URL. Redact the whole artifact component: the numeric
# torrent id is not needed for diagnosing a failed download, and the shape is
# safe for both keyed and unkeyed tracker responses.
_TRACKER_DOWNLOAD_PATH = re.compile(
    r"(?i)(?P<prefix>/(?:api/)?torrents?/download/)"
    r"[^/?\s\"'<>:),\]}]+"
)

# Keep this intentionally narrow: only redact path segments that explicitly
# identify themselves as a credential. This covers tracker-generated download
# URLs that carry an RSS/announce key without hiding ordinary URL components.
_NAMED_SECRET_PATH = re.compile(
    rf"(?i)(?P<prefix>/(?:{_SECRET_FIELD_PATTERN})/)"
    r"[^/?\s\"'<>:),\]}]+"
)

# Tracker announce URLs carry the passkey as a bare path segment rather than a
# named field, so the patterns above cannot see it. Both orderings are in use:
# `/<passkey>/announce` and `/announce/<passkey>`. The lookbehind on the first
# keeps `https://host/announce` from having its hostname mistaken for a key --
# the `/` before a hostname is always the second of the scheme's `//`.
_ANNOUNCE_KEY_PREFIX = re.compile(
    r"(?i)(?<!/)/[^/?\s\"'<>:),\]}]+(?P<suffix>/announce(?:\.php)?\b)"
)
_ANNOUNCE_KEY_SUFFIX = re.compile(
    r"(?i)(?P<prefix>/announce(?:\.php)?/)[^/?\s\"'<>:),\]}]+"
)

# URL userinfo is used by rTorrent. The first pattern handles a normal URI;
# the second handles the schemeless form emitted by xmlrpc.client.ProtocolError
# after ServerProxy has normalized the configured URL.
_URI_USERINFO_PASSWORD = re.compile(
    r"(?i)(?P<prefix>://[^/\s:@]+:)[^@\s]+(?P<suffix>@)"
)
_SCHEMELESS_USERINFO_PASSWORD = re.compile(
    r"(?i)(?P<prefix>(?<![\w./-])[^/\s:@<>]+:(?!//))"
    r"[^@\s<>]+"
    r"(?P<suffix>@(?=[A-Za-z0-9.-]+(?:[:/>\s]|$)))"
)

# ``str(dict)`` and JSON-like payloads are common in debug logs. These values
# do not use URL query syntax, so redact them by field name as well.
_SECRET_MAPPING_VALUE = re.compile(
    rf"(?i)(?P<prefix>['\"]?(?:{_SECRET_FIELD_PATTERN})['\"]?\s*[:=]\s*)"
    r"(?P<quote>['\"])(?P<value>[^'\"]*)(?P=quote)"
)

# rTorrent and Transmission store their credentials in URI userinfo rather
# than in the otherwise-public ``host`` field.  Keep the endpoint when sharing
# a profile, but remove everything before ``@`` in its authority.  Applying
# this only to URI-bearing fields avoids treating an ordinary host name as a
# credential while still covering both clients' supported configuration shape.
_URI_USERINFO = re.compile(
    r"(?i)^(?P<scheme>[a-z][a-z0-9+.-]*://)(?P<userinfo>[^/?#@]*)@"
)
_URI_CREDENTIAL_FIELDS = frozenset({"host", "base_url"})
_URI_USERINFO_PLACEHOLDERS = frozenset({"<user>:<password>"})


def scrub_secrets(text: str) -> str:
    """Redact credentials from URLs, exception messages, and payload reprs."""

    text = _SECRET_QUERY_PARAM.sub(rf"\g<name>{_REDACTED}", text)
    text = _TRACKER_DOWNLOAD_PATH.sub(rf"\g<prefix>{_REDACTED}", text)
    text = _SECRET_API_PATH.sub(rf"\g<prefix>{_REDACTED}", text)
    text = _NAMED_SECRET_PATH.sub(rf"\g<prefix>{_REDACTED}", text)
    text = _ANNOUNCE_KEY_PREFIX.sub(rf"/{_REDACTED}\g<suffix>", text)
    text = _ANNOUNCE_KEY_SUFFIX.sub(rf"\g<prefix>{_REDACTED}", text)
    text = _URI_USERINFO_PASSWORD.sub(rf"\g<prefix>{_REDACTED}\g<suffix>", text)
    text = _SCHEMELESS_USERINFO_PASSWORD.sub(rf"\g<prefix>{_REDACTED}\g<suffix>", text)
    return _SECRET_MAPPING_VALUE.sub(_replace_mapping_value, text)


def _replace_mapping_value(match: re.Match[str]) -> str:
    quote = match.group("quote")
    return f"{match.group('prefix')}{quote}{_REDACTED}{quote}"


def scrub_mapping(mapping: Mapping[str, object]) -> dict[str, object]:
    """Return a shallow copy with known credential fields replaced.

    Tracker payloads are often interpolated into debug messages before they
    reach the logger. Redacting the mapping at construction time keeps those
    logs safe even when a value is not represented as a URL.
    """

    return {
        key: _REDACTED if key.casefold() in _SECRET_FIELD_NAMES else value
        for key, value in mapping.items()
    }


# Everything above answers "what must never appear in a log". Exporting a
# profile asks a wider question -- "what must never leave this machine" --
# which takes in fields that are identity rather than secrecy (`username`,
# `api_user`) and a passkey that is carried as an ordinary URL
# (`announce_url`). Both questions are answered from this one module so that
# adding a tracker means extending one vocabulary rather than finding two.
CREDENTIAL_FIELD_NAMES = _SECRET_FIELD_NAMES | frozenset(
    {
        "alt_2_fa_token",
        "announce_url",
        "api_user",
        "rss_key",
        "session_cookie",
        "tmdb_api_key",
        "totp",
        "user",
        "username",
        "webhook_url",
    }
)
"""Profile keys whose value is a credential, in any table at any depth.

Deliberately not a superset of everything personal: `releasers_name` and
`release_group` are the user's publishing identity and are usually the point of
sharing a configuration, so they are left alone and named in the export's summary
instead of being stripped silently.
"""


def blank_credentials(document: MutableMapping[str, Any]) -> tuple[str, ...]:
    """Empty every credential in `document`, in place, returning what was hit.

    Blanked to `""` rather than to `[redacted]`, which is what the logger uses:
    the result here has to remain a *loadable profile*, and `""` is what the
    packaged default holds for every one of these keys. A placeholder would
    survive schema validation and then be sent to a tracker as though it were a
    key.

    Only string values are touched. A credential name is a credential name
    wherever it appears, but a table sitting under one -- a Chevereto instance
    whose id happens to be `password` -- is recursed into rather than replaced,
    which would delete its contents.

    The returned dotted keys are for reporting. Callers show them so that an
    export says what it removed instead of asking the user to take it on trust.
    """
    touched: list[str] = []
    _blank_mapping(document, "", touched)
    return tuple(touched)


def _blank_mapping(
    mapping: MutableMapping[str, Any], prefix: str, touched: list[str]
) -> None:
    for key, value in mapping.items():
        path = f"{prefix}{key}"
        if isinstance(value, MutableMapping):
            _blank_mapping(value, f"{path}.", touched)
        elif isinstance(value, MutableSequence):
            _blank_sequence(value, path, touched)
        elif (
            isinstance(value, str)
            and value
            and key.casefold() in CREDENTIAL_FIELD_NAMES
        ):
            mapping[key] = ""
            touched.append(path)
        elif isinstance(value, str) and key.casefold() in _URI_CREDENTIAL_FIELDS:
            without_userinfo = _URI_USERINFO.sub(_remove_uri_userinfo, value)
            if without_userinfo != value:
                mapping[key] = without_userinfo
                touched.append(path)


def _remove_uri_userinfo(match: re.Match[str]) -> str:
    if match.group("userinfo").casefold() in _URI_USERINFO_PLACEHOLDERS:
        return match.group(0)
    return match.group("scheme")


def _blank_sequence(
    sequence: MutableSequence[Any], prefix: str, touched: list[str]
) -> None:
    """Walk an array of tables, which TOML allows anywhere a table is allowed.

    Nothing in the current schema uses one -- Chevereto instances are keyed
    sub-tables precisely because tomlkit drops an empty array-of-tables -- but a
    credential hidden one array deep would be exported in full, and noticing
    that after the fact is not a recoverable mistake.
    """
    for index, value in enumerate(sequence):
        if isinstance(value, MutableMapping):
            _blank_mapping(value, f"{prefix}[{index}].", touched)
        elif isinstance(value, MutableSequence):
            _blank_sequence(value, f"{prefix}[{index}]", touched)
