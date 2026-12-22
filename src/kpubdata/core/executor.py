"""Generic Executor — performs dataset queries using declarative specs alone.

Execution layer for the spec system (#378). Interprets the authentication,
parameter, pagination, envelope, and error rules declared by
``kpubdata.core.spec.SpecDefinition`` to produce the same observable behavior
(RecordBatch semantics) as legacy adapters.

Scope (pilot):
- Auth: ``query_param``, ``path_segment``
- Pagination: ``page_no_rows``, ``page_display``, ``pindex_psize``, ``index_range``, ``none``
- Envelope: ``datago_standard`` (path-based generic extraction — shared by
  data.go.kr family) and ``seoul_service_row`` (Seoul Open Data Plaza)
- Error: ``header_result_code``, ``result_code`` (data.go.kr and Seoul codes)

Layering rule: core does not import providers. Duplicate datago adapter logic
but don't depend on it (verified: tests/unit/core/test_executor.py).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import re
import tempfile
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from types import MappingProxyType
from typing import cast
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from kpubdata._hosts import extra_hosts_env_var, host_is_allowed
from kpubdata.config import KPubDataConfig
from kpubdata.core._params import scalar_filter_value, sdk_param_error
from kpubdata.core._result_code import is_no_data_code, result_code_text
from kpubdata.core.capability import Operation, PaginationMode, QuerySupport
from kpubdata.core.models import (
    DatasetRef,
    FieldConstraints,
    FieldDescriptor,
    FieldIssue,
    Query,
    RecordBatch,
    SchemaDescriptor,
    ValidationReport,
)
from kpubdata.core.representation import Representation
from kpubdata.core.spec import SpecDefinition, reported_license
from kpubdata.exceptions import (
    AuthError,
    DatasetNotFoundError,
    IncompleteListError,
    InvalidRequestError,
    ParseError,
    ProviderResponseError,
    PublicDataError,
    RateLimitError,
    ServiceUnavailableError,
    TransportError,
)
from kpubdata.transport.decode import (
    decode_gateway_envelope,
    decode_json,
    decode_xml,
    detect_content_type,
)
from kpubdata.transport.http import HttpTransport

logger = logging.getLogger("kpubdata.core.executor")

_AUTH_ERROR_CODES = frozenset({"30", "31", "20", "32"})
_SERVICE_UNAVAILABLE_CODES = frozenset({"01", "02"})
_DEFAULT_PAGE_SIZE = 100
# To avoid importing providers from core, generalize the datago 403 hint.
_FORBIDDEN_HINT = (
    "Provider returned 403. This usually means the specific API has not been activated "
    "(활용신청) for your key. Check the dataset's documentation page for your provider."
)


def _resolve_path(path: str | None, spec: SpecDefinition | None = None) -> str | None:
    """Replace {operation} placeholder in path with the dataset's operation."""
    if path is None:
        return None
    if spec is None:
        return path
    return path.replace("{operation}", spec.endpoint.operation)


def _dot_get(payload: object, path: str | None) -> object | None:
    """Traverse a payload using dot-path notation.

    Numeric segments are treated as array indices (e.g. AJGCF.0.head.0.list_total_count).
    Special path "$" returns the root payload itself (for kosis top-level arrays, etc).
    """
    if path is None:
        return None
    if path == "$":
        return payload
    current: object = payload
    for raw_segment in path.split("."):
        if isinstance(current, dict):
            current = current.get(raw_segment)
        elif isinstance(current, list) and raw_segment.lstrip("-").isdigit():
            index = int(raw_segment)
            current = current[index] if -len(current) <= index < len(current) else None
        else:
            return None
        if current is None:
            return None
    return current


@dataclass(frozen=True, slots=True)
class _ProviderPage:
    """One request/response round-trip before column casting."""

    payload: dict[str, object]
    provenance: dict[str, object]
    staged: list[dict[str, object]]


@dataclass(frozen=True, slots=True)
class _FetchedPage:
    """One page held by ``SpecDatasetAdapter.query_records_all`` until casting is decided."""

    staged: list[dict[str, object]]
    payload: dict[str, object]
    provenance: dict[str, object]
    next_page: int | None


@dataclass(slots=True)
class _FieldEvidence:
    """What the rows seen so far say about one declared field."""

    found: bool = False
    castable: bool = True
    failed_count: int = 0
    non_null_count: int = 0
    null_count: int = 0
    sample_failures: list[str] | None = None


class _CastingDecision:
    """Column-level all-or-nothing casting, decided over rows seen a batch at a time.

    The rule (#481, #572): a declared column is cast only when every value of it, in
    the whole result, casts. ``observe`` takes the evidence of a batch and keeps no
    row; ``apply`` casts a batch in place by what has been observed; ``report`` is the
    validation report of everything observed. Observing all rows and then applying is
    what a single page does; a multi-page result observes each page as it arrives and
    applies once the last one is in, without holding the pages in memory (#789).
    """

    def __init__(self, spec: SpecDefinition) -> None:
        self._spec = spec
        self._rows = 0
        self._seen_keys: set[str] = set()
        self._evidence = {field.name: _FieldEvidence() for field in spec.fields}

    def observe(self, records: list[dict[str, object]]) -> None:
        """Take the evidence of ``records`` without changing them."""
        if not self._spec.fields:
            return
        self._rows += len(records)
        # Undeclared keys (spec drift) across every record: a column that first
        # appears on row 2 is just as much drift as one on row 1.
        for record in records:
            self._seen_keys.update(record.keys())
        for field in self._spec.fields:
            evidence = self._evidence[field.name]
            for record in records:
                if field.name not in record:
                    continue
                evidence.found = True
                raw_value = record[field.name]
                # Count on the value the cast actually sees: numeric null markers
                # ("", "-") become None, so they are nulls, not non-null values.
                effective = (
                    _normalize_numeric_lexeme(raw_value)
                    if field.type in ("integer", "number")
                    else raw_value
                )
                # Counted so the report can show a ratio. "10 failed of 12 non-null"
                # and "10 failed of 500" ask for different fixes — a wrong declaration
                # versus a few dirty rows — and the failure count alone cannot tell
                # them apart.
                if effective is None:
                    evidence.null_count += 1
                else:
                    evidence.non_null_count += 1
                succeeded, _coerced = _try_cast_field(raw_value, field.type)
                if not succeeded:
                    evidence.castable = False
                    evidence.failed_count += 1
                    if evidence.sample_failures is None:
                        evidence.sample_failures = []
                    if len(evidence.sample_failures) < 3:
                        evidence.sample_failures.append(repr(raw_value)[:60])

    def apply(self, records: list[dict[str, object]]) -> None:
        """Cast, in place, every column the evidence so far says is castable."""
        for field in self._spec.fields:
            evidence = self._evidence[field.name]
            if not evidence.found or not evidence.castable:
                continue
            for record in records:
                if field.name not in record:
                    continue
                succeeded, coerced = _try_cast_field(record[field.name], field.type)
                if succeeded:
                    record[field.name] = coerced

    def report(self) -> ValidationReport:
        """The validation report of every row observed."""
        # An empty result carries no evidence about columns at all. Reporting every
        # declared field as missing would make a legitimate 0-row page look invalid.
        if not self._spec.fields or self._rows == 0:
            return ValidationReport()
        declared_names = {field.name for field in self._spec.fields}
        issues: list[FieldIssue] = [
            FieldIssue(field=key, kind="undeclared")
            for key in sorted(self._seen_keys - declared_names)
        ]
        for field in self._spec.fields:
            evidence = self._evidence[field.name]
            if not evidence.found:
                issues.append(
                    FieldIssue(field=field.name, kind="missing", declared_type=field.type)
                )
            elif not evidence.castable:
                issues.append(
                    FieldIssue(
                        field=field.name,
                        kind="uncastable",
                        declared_type=field.type,
                        failed_count=evidence.failed_count,
                        sample_values=tuple(evidence.sample_failures or ()),
                        non_null_count=evidence.non_null_count,
                        null_count=evidence.null_count,
                    )
                )
        return ValidationReport(issues=tuple(issues))


class _PageSpool:
    """Fetched pages kept on disk until the casting decision is made (#789).

    One JSON line per page in an anonymous temporary file, removed when the spool is
    closed. A page's rows and payload came out of a JSON or XML decoder, so the round
    trip gives the same values back; a page that will not serialise is kept in memory
    instead of being altered.

    The file is written and read with ``surrogatepass``: a broken character in a
    provider's text decodes to a lone surrogate, which serialises but which strict UTF-8
    refuses to write — one such row failed the whole read (#804). ``surrogatepass``
    writes it and reads the same code point back.
    """

    def __init__(self) -> None:
        # Closed by ``close()``: the spool outlives any one ``with`` block.
        self._file = tempfile.TemporaryFile(  # noqa: SIM115
            "w+", encoding="utf-8", errors="surrogatepass"
        )
        self._held: dict[int, _FetchedPage] = {}
        self._count = 0

    def __len__(self) -> int:
        return self._count

    def append(self, page: _FetchedPage) -> None:
        try:
            line = json.dumps(
                {
                    "staged": page.staged,
                    "payload": page.payload,
                    "provenance": page.provenance,
                    "next_page": page.next_page,
                },
                ensure_ascii=False,
            )
        except (TypeError, ValueError):
            self._held[self._count] = page
            line = "null"
        self._file.write(line)
        self._file.write("\n")
        self._count += 1

    def __iter__(self) -> Iterator[_FetchedPage]:
        self._file.flush()
        self._file.seek(0)
        for index, line in enumerate(self._file):
            held = self._held.get(index)
            if held is not None:
                yield held
                continue
            data = json.loads(line)
            yield _FetchedPage(
                data["staged"], data["payload"], data["provenance"], data["next_page"]
            )

    def close(self) -> None:
        self._held.clear()
        self._file.close()


def _page_size(spec: SpecDefinition, query: Query) -> int:
    """Resolve the mode default and cap once for requests and page progression."""
    default = 20 if spec.pagination.type == "page_display" else _DEFAULT_PAGE_SIZE
    size = query.page_size or default
    return min(size, spec.pagination.max_size) if spec.pagination.max_size is not None else size


def _next_page(
    spec: SpecDefinition, query: Query, total_count: int | None, item_count: int
) -> int | None:
    """The page after ``query``, or ``None`` when the result is exhausted.

    ``page_size`` is capped to ``pagination.max_size`` exactly as
    ``build_params`` caps the request, so the decision is made with the size
    that was actually asked for (#614).
    """
    if spec.pagination.type == "none":
        return None
    page = query.page or 1
    page_size = _page_size(spec, query)
    if total_count == 0:
        # The provider says there is nothing; no page follows (#642).
        return None
    if total_count is not None:
        has_next = page * page_size < total_count
    else:
        has_next = item_count == page_size
    return page + 1 if has_next else None


def _to_int(value: object) -> int | None:
    """Convert string/integer to int (skip bool; return None on failure)."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


#: Numeric null markers — after whitespace trimming, these count as None for
#: integer/number casting and do NOT block all-or-nothing fallback (#461).
#: "-" is a very common Korean public-data missing-value marker.  String fields
#: are unaffected: "-" can carry meaning there, so null recognition is scoped
#: to numeric casting.
_DEFAULT_NULL_MARKERS: frozenset[str] = frozenset({"", "-"})

#: Valid thousands-separator pattern (e.g. "1,200", "12,345,678", "-1,200.5").
#: Malformed grouping like "12,34" does NOT match and will fail the cast.
_GROUPED_NUMERIC_RE = re.compile(r"^[+-]?\d{1,3}(,\d{3})*(\.\d+)?$")


def _normalize_numeric_lexeme(value: object) -> object:
    """Normalize a string for numeric casting (#461).

    Steps (in order):
    1. Trim surrounding whitespace.
    2. Map null markers ("", "-") to None — these are cast successes.
    3. Remove thousands separators only when the grouping is valid.
    4. For integer fields, accept integral decimal strings like "3.0" → 3.

    Units ("85㎡"), arbitrary text, and malformed grouping are left as-is
    so they still trigger all-or-nothing fallback.
    """
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if stripped in _DEFAULT_NULL_MARKERS:
        return None
    if _GROUPED_NUMERIC_RE.match(stripped):
        stripped = stripped.replace(",", "")
    return stripped


#: Exact integer-string patterns — plain digits or integral decimals like "3.0".
#: Rejects scientific notation ("1e3"), NaN/inf, and non-integral decimals (#461).
_PLAIN_INTEGER_RE = re.compile(r"^[+-]?\d+$")
_INTEGRAL_DECIMAL_RE = re.compile(r"^[+-]?\d+\.0+$")
#: Strict decimal for ``number``: ASCII digits only, no underscores, nan or inf.
_PLAIN_NUMBER_RE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
#: A leading zero before another digit ("06102", "0766") marks a code, not a
#: quantity. Casting it would drop the zero, so it fails the cast and the
#: all-or-nothing rule leaves the whole column as text, reported as uncastable —
#: a safety net for a code column declared numeric by mistake (#613).
_LEADING_ZERO_RE = re.compile(r"^[+-]?0\d")


def _try_cast_field(value: object, field_type: str) -> tuple[bool, object]:
    """Attempt cast to declared type; return (success, value).

    Even on failure, return the original value—caller examines the entire column
    to decide whether to apply the result (see _normalize_fields).
    """
    if value is None:
        return True, None
    if field_type in ("integer", "number"):
        normalized = _normalize_numeric_lexeme(value)
        if normalized is None:
            return True, None
        if isinstance(normalized, str) and _LEADING_ZERO_RE.match(normalized):
            return False, value
        value = normalized
    if field_type == "integer":
        if isinstance(value, bool):
            return False, value
        if isinstance(value, int):
            return True, value
        if isinstance(value, float):
            return (True, int(value)) if value.is_integer() else (False, value)
        if isinstance(value, str):
            # Exact string parsing — no float() round-trip, which would
            # silently corrupt large integers like 9007199254740993 (#461).
            if _PLAIN_INTEGER_RE.match(value):
                return True, int(value)
            if _INTEGRAL_DECIMAL_RE.match(value):
                return True, int(value.split(".")[0])
            return False, value
        return False, value
    if field_type == "number":
        if isinstance(value, bool):
            return False, value
        if isinstance(value, (int, float)):
            return True, value
        if isinstance(value, str):
            # Reject NaN/inf — they are not valid normalized public-data values.
            if value.lower() in ("nan", "inf", "-inf", "+inf", "infinity", "-infinity"):
                return False, value
            if "e" in value.lower():
                return False, value
            if not _PLAIN_NUMBER_RE.fullmatch(value):
                return False, value
            return True, float(value)
        return False, value
    if field_type == "boolean":
        if isinstance(value, bool):
            return True, value
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered == "true":
                return True, True
            if lowered == "false":
                return True, False
        return False, value
    return True, value


def _normalize_item_list(value: object) -> list[dict[str, object]]:
    """Normalize items leaf value to record dict list (single dict → 1-item list)."""
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    return []


def _apply_transform(value: object, transform: str) -> object:
    """Apply single-field transformation (return as-is if no value)."""
    if value is None:
        return None
    if isinstance(value, str) and transform == "strip_comma":
        return value.replace(",", "")
    if (
        isinstance(value, str)
        and transform == "date_yyyymmdd"
        and len(value) == 8
        and value.isdigit()
    ):
        return f"{value[:4]}-{value[4:6]}-{value[6:]}"
    # ``to_int`` and ``to_float`` change nothing here: the column is cast to the
    # declared ``type`` afterwards ("transform, then type cast", ADR 0006), and that
    # cast alone decides the result for every type/transform pair.
    if (
        isinstance(value, str)
        and transform == "date_yyyymm"
        and len(value) == 6
        and value.isdigit()
    ):
        return f"{value[:4]}-{value[4:]}"
    return value


#: The envelope returned by data.go.kr gateway when it rejects before reaching
#: the service. Instead of the service's <response>, this shape arrives when
#: rejected (unregistered key, expired activation request, disallowed IP, quota exceeded).
_GATEWAY_ENVELOPE_KEY = "OpenAPI_ServiceResponse"
_GATEWAY_HEADER_KEY = "cmmMsgHeader"


def _gateway_rejection(payload: dict[str, object]) -> tuple[str, str] | None:
    """Return (code, message) if gateway rejection, else None.

    returnReasonCode uses the same vocabulary as service envelope's resultCode,
    so it can use the same mapping. #478 added this branch only to the datago
    adapter, but ~20 datasets on the spec-first path still failed with
    "error code not found in response envelope". What could be fixed was seen
    as a parse error.
    """
    gateway = payload.get(_GATEWAY_ENVELOPE_KEY)
    if not isinstance(gateway, dict):
        return None
    header = cast(dict[str, object], gateway).get(_GATEWAY_HEADER_KEY)
    if not isinstance(header, dict):
        return None
    header_dict = cast(dict[str, object], header)
    raw_code = header_dict.get("returnReasonCode")
    if raw_code is None:
        return None
    for key in ("returnAuthMsg", "errMsg"):
        value = header_dict.get(key)
        if isinstance(value, str) and value.strip():
            return str(raw_code).strip(), value.strip()
    return (
        str(raw_code).strip(),
        f"data.go.kr gateway rejected the request (returnReasonCode={raw_code})",
    )


def _mask_provenance_url(url: str, secret_param_names: set[str], secrets: tuple[str, ...]) -> str:
    """Mask a URL by parameter name and by secret value; raise if a secret survives."""
    parts = urlsplit(url)
    path = parts.path
    # By value, not by segment: a key containing "/" spans segments.
    for secret in secrets:
        path = path.replace(secret, "[REDACTED]")
    query = urlencode(
        [
            (key, "[REDACTED]" if key.casefold() in secret_param_names else value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
        ],
        safe="[]",
    )
    masked = urlunsplit(parts._replace(path=path, query=query))
    if any(secret in masked for secret in secrets):
        msg = "a secret survived URL masking"
        raise ValueError(msg)
    return masked


def _build_provenance(
    response: object,
    params: dict[str, str],
    spec: SpecDefinition,
    secret_values: tuple[str, ...] = (),
) -> dict[str, object]:
    """Build standardized provenance metadata for RecordBatch.meta (#479).

    Fail-closed: if masking fails for any field, that field is omitted entirely
    rather than leaking the unmasked value.

    The URL is masked by **parameter name** — the sensitive names plus the spec's
    own auth parameter — and by the key's value in every encoded form, path
    segments included. The earlier ``str.replace`` of the plain key missed a
    percent-encoded key and a key already removed from ``params`` for a path
    segment (#612).
    """
    from kpubdata.transport._sensitive import SENSITIVE_PARAM_KEYS, _secret_forms

    secret_param_names = set(SENSITIVE_PARAM_KEYS)
    if spec.auth.type != "none" and spec.auth.param_name:
        secret_param_names.add(spec.auth.param_name.casefold())
    secrets = _secret_forms(secret_values)
    from kpubdata.transport.cache import CACHE_HIT_EXTENSION, CACHED_AT_EXTENSION

    provenance: dict[str, object] = {}

    # cached — whether this came from the response cache. The transport marks
    # a cache hit in ``response.extensions`` together with the original fetch
    # time (#616).
    extensions = getattr(response, "extensions", None)
    if not isinstance(extensions, dict):
        extensions = {}
    extensions = cast(dict[str, object], extensions)
    cached = extensions.get(CACHE_HIT_EXTENSION) is True

    # fetched_at — UTC ISO-8601. On a cache hit this is when the body was
    # originally fetched, not when it was read back from disk.
    cached_at = extensions.get(CACHED_AT_EXTENSION)
    if cached and isinstance(cached_at, int | float) and not isinstance(cached_at, bool):
        fetched = datetime.fromtimestamp(float(cached_at), tz=UTC)
    else:
        fetched = datetime.now(tz=UTC)
    provenance["fetched_at"] = fetched.isoformat(timespec="seconds")

    # content_sha256 — hash of the raw response bytes
    content = getattr(response, "content", None)
    if content is not None and isinstance(content, bytes):
        provenance["content_sha256"] = hashlib.sha256(content).hexdigest()

    # content_type — declared or inferred
    ct = getattr(response, "headers", None)
    if ct is not None:
        declared = ct.get("content-type", "")
        if declared:
            provenance["content_type"] = declared.split(";")[0].strip()

    provenance["cached"] = cached

    # url — masked, fail-closed (omit if we cannot safely mask)
    url = str(getattr(response, "url", ""))
    if url:
        # Fail-closed: omit rather than leak.
        with contextlib.suppress(Exception):
            provenance["url"] = _mask_provenance_url(url, secret_param_names, secrets)

    # params — masked, fail-closed
    try:
        safe_params = {
            k: ("[REDACTED]" if k.casefold() in secret_param_names or v in secrets else v)
            for k, v in params.items()
        }
        provenance["params"] = safe_params
    except Exception:
        pass  # fail-closed: omit rather than leak

    return provenance


#: Where a path-segment key waits in ``params`` when the spec names no parameter for it.
_PATH_KEY_SLOT = "__path_key__"


def _path_key_slot(spec: SpecDefinition) -> str:
    """The ``params`` entry holding a ``path_segment`` key until the URL is built.

    One name for putting it in, reading it and taking it out (#839). With no
    ``param_name`` it was stored under ``__path_key__`` and looked for under ``""``: the
    URL got an empty key, and the real one went out as a query parameter called
    ``__path_key__`` with nothing marking it secret.
    """
    return spec.auth.param_name or _PATH_KEY_SLOT


class SpecExecutor:
    """Provider-agnostic executor that interprets spec to execute queries."""

    def __init__(self, transport: HttpTransport, config: KPubDataConfig) -> None:
        """Initialize the executor with transport and config injection."""
        self._transport = transport
        self._config = config

    # ------------------------------------------------------------------
    # Request assembly
    # ------------------------------------------------------------------

    def _resolve_format_value(self, spec: SpecDefinition, format_hint: str | None) -> str | None:
        """Resolve format parameter value from spec matching format_hint."""
        format_param = spec.endpoint.format_param
        if format_param is None or not format_param.name:
            return None
        hint = format_hint or spec.response.format
        if format_param.values:
            return format_param.values.get(hint)
        return hint

    def _require_allowed_host(self, spec: SpecDefinition, url_or_host: str) -> None:
        """Refuse before a credential is assembled for a host we do not trust.

        A spec names both the host to call and the credential to attach, and
        nothing verified that the two belonged together (#519). The check has to
        run *before* the key is read, not before the request is sent: once the
        key is in the parameter dict it can reach a log, an exception message or
        a retry.
        """
        credential_owner = spec.auth.provider_key or spec.provider
        if host_is_allowed(credential_owner, url_or_host):
            return
        # The message names the provider and the variable that widens the list,
        # but never the host's credential.
        msg = (
            f"{spec.id}: refusing to send the {credential_owner!r} credential to "
            f"a host that is not on its allowlist. Set "
            f"{extra_hosts_env_var(credential_owner)} if this host is legitimate."
        )
        raise InvalidRequestError(msg, provider=spec.provider, dataset_id=spec.id)

    def _add_auth_params(self, spec: SpecDefinition, params: dict[str, str]) -> None:
        """Share credential preflight and injection across query and raw requests.

        Check both the declared base URL and the resolved path-template host
        *before* accessing credentials. The final actual URL is checked again
        in _request, after interpolation, as a second security boundary.
        """
        if spec.auth.type == "none":
            return

        self._require_allowed_host(spec, spec.endpoint.base_url)
        self._require_allowed_host(spec, self.build_url(spec, api_key=""))

        if spec.auth.type == "query_param":
            if not spec.auth.param_name:
                msg = f"{spec.id}: auth.query_param 방식은 param_name 선언이 필요합니다."
                raise InvalidRequestError(msg, provider=spec.provider, dataset_id=spec.id)
            provider_key = spec.auth.provider_key or spec.provider
            # Ignore raw caller overrides: the configured key is the credential
            # for the chosen provider, never a user filter (#972).
            params[spec.auth.param_name] = self._config.require_provider_key(provider_key)
        elif spec.auth.type == "path_segment":
            template = spec.endpoint.path_template or ""
            if "{key}" not in template:
                msg = f"{spec.id}: path_segment 인증은 path_template의 {{key}}가 필요합니다."
                raise InvalidRequestError(msg, provider=spec.provider, dataset_id=spec.id)
            params[_path_key_slot(spec)] = self._config.require_provider_key(
                spec.auth.provider_key or spec.provider
            )
        else:
            msg = (
                f"{spec.id}: auth.type={spec.auth.type!r}은(는) 아직 spec 실행기가 "
                "지원하지 않습니다."
            )
            raise NotImplementedError(msg)

    def build_params(
        self, spec: SpecDefinition, query: Query, format_hint: str | None = None
    ) -> dict[str, str]:
        """Assemble auth, format, pagination, and filters into query parameters.

        Args:
            spec: The dataset spec definition.
            query: The user query.
            format_hint: Optional format override.

        Raises:
            InvalidRequestError: If a declared required filter is absent or None,
                an enum value is invalid, or pagination configuration is incomplete.
        """
        unsupported = [
            name
            for name in ("cursor", "start_date", "end_date", "fields", "sort")
            if getattr(query, name) is not None
        ]
        if unsupported:
            raise InvalidRequestError(
                f"Spec datasets do not support the query option(s): {', '.join(unsupported)}; "
                "pass provider parameters as filters instead",
                provider=spec.provider,
                dataset_id=spec.id,
            )
        params: dict[str, str] = {}
        self._add_auth_params(spec, params)

        format_value = self._resolve_format_value(spec, format_hint)
        format_param = spec.endpoint.format_param
        if format_param is not None and format_param.name and format_value is not None:
            params[format_param.name] = format_value

        page = query.page or 1
        page_size = _page_size(spec, query)
        if spec.pagination.type == "page_no_rows":
            page_param = spec.pagination.page_param or "pageNo"
            size_param = spec.pagination.size_param or "numOfRows"
            params[page_param] = str(page)
            params[size_param] = str(page_size)
        elif spec.pagination.type in {"pindex_psize", "page_display"}:
            # lofin(pIndex/pSize, 1-based)·law(page/display) — query parameter style
            defaults: dict[str, tuple[str, str]] = {
                "pindex_psize": ("pIndex", "pSize"),
                "page_display": ("page", "display"),
            }
            default_page_p, default_size_p = defaults[spec.pagination.type]
            page_param = spec.pagination.page_param or default_page_p
            size_param = spec.pagination.size_param or default_size_p
            params[page_param] = str(page)
            params[size_param] = str(page_size)
        elif spec.pagination.type == "index_range":
            # BOK/Seoul family — start/end go in URL path (path_template {{start}}/{{end}}).
            if not spec.endpoint.path_template:
                msg = f"{spec.id}: index_range 페이지네이션은 path_template이 필요합니다."
                raise InvalidRequestError(msg, provider=spec.provider, dataset_id=spec.id)
        elif spec.pagination.type != "none":
            msg = (
                f"{spec.id}: pagination.type={spec.pagination.type!r}은(는) "
                "아직 spec 실행기가 지원하지 않습니다."
            )
            raise NotImplementedError(msg)

        reserved = {key.lower() for key in params}
        format_names = {format_param.name.lower()} if format_param and format_param.name else set()
        credential_names: set[str] = set()
        if spec.auth.type == "query_param" and spec.auth.param_name:
            credential_names.add(spec.auth.param_name.lower())
        elif spec.auth.type == "path_segment":
            credential_names.add(_path_key_slot(spec).lower())
        declared = {param.exposed_name: param for param in spec.params}
        by_provider_name = {param.name: param for param in spec.params}
        for declared_param in spec.params:
            if (
                declared_param.exposed_name != declared_param.name
                and declared_param.exposed_name in query.filters
                and declared_param.name in query.filters
            ):
                raise InvalidRequestError(
                    f"Filter {declared_param.exposed_name!r} was given under both its public alias "
                    "and its provider name",
                    provider=spec.provider,
                    dataset_id=spec.id,
                )
        for key, raw_value in query.filters.items():
            # A credential comes from the configured key, never from a filter, so a
            # filter under its name is dropped. Format and paging parameters are set
            # by the SDK; refuse them instead of silently sending the SDK's value.
            if key.lower() in credential_names:
                continue
            if key.lower() in reserved:
                raise sdk_param_error(
                    key,
                    paging=key.lower() not in format_names,
                    provider=spec.provider,
                    dataset_id=spec.id,
                )
            param_spec = declared.get(key) or by_provider_name.get(key)
            provider_name = param_spec.name if param_spec is not None else key
            encoded = scalar_filter_value(
                provider_name,
                raw_value,
                allow_bool=param_spec is not None and param_spec.type == "boolean",
                provider=spec.provider,
                dataset_id=spec.id,
            )
            if encoded is None:
                if param_spec is not None and param_spec.required:
                    raise InvalidRequestError(
                        f"Required filter {param_spec.exposed_name!r} cannot be None",
                        provider=spec.provider,
                        dataset_id=spec.id,
                    )
                continue
            if param_spec is not None and param_spec.enum and encoded not in param_spec.enum:
                raise InvalidRequestError(
                    f"Filter {param_spec.exposed_name!r} must be one of the declared enum values",
                    provider=spec.provider,
                    dataset_id=spec.id,
                )
            params[provider_name] = encoded

        for param_spec in spec.params:
            if param_spec.required and param_spec.name not in params:
                raise InvalidRequestError(
                    f"Required filter {param_spec.exposed_name!r} is missing",
                    provider=spec.provider,
                    dataset_id=spec.id,
                )

        return params

    # ------------------------------------------------------------------
    # Transport and decoding
    # ------------------------------------------------------------------

    def build_url(
        self,
        spec: SpecDefinition,
        page: int = 1,
        page_size: int = _DEFAULT_PAGE_SIZE,
        api_key: str = "",
    ) -> str:
        """Assemble spec endpoint URL.

        If ``endpoint.path_template`` exists, replace {key}, {operation}, {start}, {end}
        placeholders (for BOK/Seoul family path-based keys and ranges). Otherwise use
        the default {base}/{operation} form.
        """
        template = spec.endpoint.path_template
        if template:
            start_index = spec.pagination.start_index_base
            if start_index is None:
                start_index = 1
            start = (page - 1) * page_size + start_index
            end = start + page_size - 1
            return template.format(
                base_url=spec.endpoint.base_url.rstrip("/"),
                key=api_key,
                operation=spec.endpoint.operation,
                start=start,
                end=end,
            )
        return f"{spec.endpoint.base_url.rstrip('/')}/{spec.endpoint.operation.lstrip('/')}"

    def _request(
        self, spec: SpecDefinition, params: dict[str, str], *, query: Query | None = None
    ) -> tuple[dict[str, object], dict[str, object]]:
        """Send GET request to spec endpoint and return decoded dict.

        Args:
            spec: The dataset spec.
            params: Request parameters.
            query: Canonical paging context for normalized index-range requests.

        Raises:
            AuthError: On transport 403 (with activation request hint).
            ProviderResponseError: If decoded result is not a dict.
        """
        if spec.endpoint.method != "GET":
            # The spec schema allows ``POST``, and every request here was sent as a GET
            # whatever the spec said (#844). Where a POST's parameters go — body or
            # query — is not defined, so it is refused rather than sent as something else.
            msg = (
                f"{spec.id}: endpoint.method {spec.endpoint.method!r} is not executed by "
                "the spec executor yet; only GET is"
            )
            raise InvalidRequestError(msg, provider=spec.provider, dataset_id=spec.id)
        page_part = params.get(spec.pagination.page_param or "", "1")
        size_part = params.get(spec.pagination.size_param or "", str(_DEFAULT_PAGE_SIZE))
        if query is not None and spec.pagination.type == "index_range":
            page_part = str(query.page or 1)
            size_part = str(_page_size(spec, query))
        url = self.build_url(
            spec,
            page=_to_int(page_part) or 1,
            page_size=_to_int(size_part) or _DEFAULT_PAGE_SIZE,
            api_key=params.get(_path_key_slot(spec), "")
            if spec.auth.type == "path_segment"
            else "",
        )
        if spec.auth.type != "none":
            # ``path_template`` is free-form and can embed a host that
            # ``base_url`` never mentions, which would walk past the check in
            # ``build_params``. Re-check what will actually be requested (#519).
            self._require_allowed_host(spec, url)
        # Taken before a path-segment key leaves ``params``, so provenance can
        # still mask it (#612).
        key_slot = (
            _path_key_slot(spec) if spec.auth.type == "path_segment" else spec.auth.param_name
        )
        secret_values = (params.get(key_slot or "", ""),) if spec.auth.type != "none" else ()
        if spec.auth.type == "path_segment":
            params = {k: v for k, v in params.items() if k != key_slot}
        try:
            response = self._transport.request(
                "GET",
                url,
                params=params,
                dataset_id=spec.id,
                provider=spec.provider,
                # The key's value, not only its parameter name: a spec may send the
                # key under a name the sensitive-name list does not have, and the
                # transport then has nothing else to recognise it by (#805).
                secret_values=tuple(value for value in secret_values if value),
            )
        except TransportError as exc:
            # Check exc.status_code. When we relied on __cause__, if transport broke
            # the chain on mixed-key requests (as it should), the 403 determination
            # vanished entirely — key masking and 403 hint defeated each other.
            if exc.status_code == 403:
                raise AuthError(
                    _FORBIDDEN_HINT,
                    provider=spec.provider,
                    dataset_id=spec.id,
                    status_code=403,
                ) from exc
            raise
        try:
            content_type = detect_content_type(response)
            if content_type == "xml":
                decoded: object = decode_xml(response.content)
            else:
                decoded = decode_json(response.content)
        except ParseError as exc:
            exc.provider = spec.provider
            exc.dataset_id = spec.id
            raise
        except ImportError as exc:
            # A gateway refusal arrives as XML even on JSON endpoints; read it without
            # the extra so the key error is not reported as a missing package (#1101).
            gateway = decode_gateway_envelope(response.content)
            if gateway is None:
                msg = "XML 응답을 파싱하려면 선택 의존성이 필요합니다: pip install kpubdata[xml]"
                raise InvalidRequestError(msg, provider=spec.provider, dataset_id=spec.id) from exc
            decoded = gateway

        if isinstance(decoded, dict):
            provenance = _build_provenance(response, params, spec, secret_values)
            return decoded, provenance
        msg = f"{spec.id}: 응답 페이로드가 객체가 아닙니다({type(decoded).__name__})."
        raise ProviderResponseError(msg, provider=spec.provider, dataset_id=spec.id)

    # ------------------------------------------------------------------
    # Envelope and error mapping
    # ------------------------------------------------------------------

    def _require_supported_envelope(self, spec: SpecDefinition) -> None:
        """Explicitly reject envelopes outside the executor's supported set."""
        if spec.response.envelope not in {"datago_standard", "seoul_service_row"}:
            msg = (
                f"{spec.id}: envelope={spec.response.envelope!r}은(는) "
                "아직 spec 실행기가 지원하지 않습니다."
            )
            raise NotImplementedError(msg)

    def _check_error(self, spec: SpecDefinition, payload: dict[str, object]) -> None:
        """Delegate to module function.

        Previously, the same logic was implemented separately here, and the copy
        missed four enhancements that exist in the module only: err_field style
        (kosis), {operation} substitution in code_path (lofin family), KorService
        top-level resultCode fallback, and resultMsg/errMsg message fallback.

        As a result, ``make verify`` used the module function while actual execution
        used this method—verify passing did not guarantee the execution path worked.
        Providers without a code system like kosis failed on success responses saying
        "error code not found in envelope".
        """
        check_payload_error(spec, payload)

    def _extract_items(
        self, spec: SpecDefinition, payload: dict[str, object]
    ) -> list[dict[str, object]]:
        """Delegate to module function.

        The copy lacked neis_double_list envelope, {operation} substitution, and $
        (root for kosis top-level array) — those providers passed verify but returned
        empty lists at runtime.
        """
        return extract_items(spec, payload)

    def _extract_total_count(self, spec: SpecDefinition, payload: dict[str, object]) -> int | None:
        """Same as ``extract_total_count`` (resolves ``{operation}``)."""
        return extract_total_count(spec, payload)

    # ------------------------------------------------------------------
    # Normalization
    # ------------------------------------------------------------------

    @staticmethod
    def _stage_fields(
        spec: SpecDefinition, items: list[dict[str, object]]
    ) -> list[dict[str, object]]:
        """Stage 1 only: rename + transform (no casting) (#481).

        Every field reads its source from the original item, so the result does not
        depend on field order: renaming in place let ``c <- b`` read the output of
        ``b <- a``, and ``addr <- addr2`` overwrote a raw ``addr`` another field read.
        Undeclared keys are kept; a renamed source is dropped unless it is itself a
        declared field name.
        """
        if not spec.fields:
            return items
        declared = {field.name for field in spec.fields}
        renamed_sources = {
            field.source_name
            for field in spec.fields
            if field.source_name and field.source_name != field.name
        }
        dropped = renamed_sources - declared
        staged: list[dict[str, object]] = []
        for item in items:
            record = {key: value for key, value in item.items() if key not in dropped}
            for field in spec.fields:
                source_name = field.source_name or field.name
                if source_name in item:
                    record[field.name] = _apply_transform(item[source_name], field.transform or "")
            staged.append(record)
        return staged

    @staticmethod
    def _finalize_casting(
        spec: SpecDefinition, staged: list[dict[str, object]]
    ) -> tuple[list[dict[str, object]], ValidationReport]:
        """Stage 2 only: column-level all-or-nothing casting (#481, #572).

        Returns (items_with_casting_applied, validation_report). The decision and its
        application are :class:`_CastingDecision`'s, so a result that is cast a page at
        a time (``query_records_all``) follows exactly these rules.
        """
        decision = _CastingDecision(spec)
        decision.observe(staged)
        decision.apply(staged)
        report = decision.report()
        for issue in report.issues_of("uncastable"):
            logger.debug(
                "leaving column uncast: a value does not match the declared type",
                extra={"dataset_id": spec.id, "field": issue.field, "type": issue.declared_type},
            )
        if not report.ok:
            logger.info(
                "normalization validation issues",
                extra={"dataset_id": spec.id, "issue_count": len(report.issues)},
            )
        return staged, report

    @staticmethod
    def _normalize_fields(
        spec: SpecDefinition, items: list[dict[str, object]]
    ) -> tuple[list[dict[str, object]], ValidationReport]:
        """Apply rename/transform/casting only when a fields[] declaration exists.

        Casting applies **per column, and only when every value succeeds**.
        Deciding row by row would mix cast values with originals in one
        column, breaking the type for consumers working in tabular form —
        for example, the apartment-trade ``aptDong`` is mostly ``"105"`` but
        some rows carry a dong *name* (a Korean neighborhood string), so
        row-wise casting would produce a column where int and str coexist.
        If even one value fails to cast, the column stays as-is — even when
        the spec's type declaration disagrees with the real data,
        downstream does not break.

        Returns (normalized_items, cast_fallback_diagnostics) — the second
        element lists fields that stayed string despite a numeric/typed
        declaration (#461).
        """
        if not spec.fields:
            return items, ValidationReport()
        staged = SpecExecutor._stage_fields(spec, items)
        return SpecExecutor._finalize_casting(spec, staged)

    def _fetch_page(
        self, spec: SpecDefinition, query: Query, format_hint: str | None = None
    ) -> _ProviderPage:
        """Request one page and return its payload, provenance and staged rows.

        Internal interface for ``SpecDatasetAdapter.query_records_all``. It runs
        the same envelope check, parameter assembly, request, error check, item
        extraction and stage-1 normalization as ``query()``.
        """
        self._require_supported_envelope(spec)
        params = self.build_params(spec, query, format_hint=format_hint)
        payload, provenance = self._request(spec, params, query=query)
        self._check_error(spec, payload)
        staged = self._stage_fields(spec, self._extract_items(spec, payload))
        return _ProviderPage(payload=payload, provenance=provenance, staged=staged)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def query(
        self,
        spec: SpecDefinition,
        dataset: DatasetRef,
        query: Query,
        format_hint: str | None = None,
    ) -> RecordBatch:
        """Execute the query per spec and return a RecordBatch."""
        self._require_supported_envelope(spec)
        params = self.build_params(spec, query, format_hint=format_hint)
        payload, provenance = self._request(spec, params, query=query)
        self._check_error(spec, payload)

        items, validation = self._normalize_fields(spec, self._extract_items(spec, payload))
        total_count = self._extract_total_count(spec, payload)

        page = query.page or 1
        next_page = _next_page(spec, query, total_count, len(items))

        if not items:
            logger.debug("Spec executor: zero items", extra={"dataset_id": spec.id, "page": page})

        meta: dict[str, object] = {"provenance": provenance}
        return RecordBatch(
            items=items,
            dataset=dataset,
            total_count=total_count,
            next_page=next_page,
            meta=meta,
            validation=validation,
            raw=payload,
        )

    def parse_payload(
        self,
        spec: SpecDefinition,
        dataset: DatasetRef,
        payload: Mapping[str, object],
    ) -> RecordBatch:
        """Build the RecordBatch a query would return from an already-received payload (#914).

        Makes no request. The envelope error check, item extraction, field
        normalization and total count are the same ones ``query()`` runs, so a
        provider error code raises the same canonical error it raises on a live
        query. A payload that is not a mapping, or whose envelope does not carry
        the declared error code path, raises ``ParseError``.

        ``next_page`` is ``None``: the payload does not say which page produced
        it, and no query parameters are given here.
        """
        self._require_supported_envelope(spec)
        if not isinstance(payload, Mapping):
            msg = f"{spec.id}: 응답 페이로드가 객체가 아닙니다({type(payload).__name__})."
            raise ParseError(msg, provider=spec.provider, dataset_id=spec.id)
        payload_dict = dict(payload)
        try:
            self._check_error(spec, payload_dict)
        except ProviderResponseError as exc:
            # A provider error code carries provider_code; a payload that lacks the
            # declared code path has none and is a structural mismatch.
            if exc.provider_code is None and exc.status_code is None:
                msg = (
                    f"{spec.id}: 응답 구조가 spec과 맞지 않습니다"
                    f"({spec.response.error.code_path!r})."
                )
                raise ParseError(msg, provider=spec.provider, dataset_id=spec.id) from exc
            raise

        items, validation = self._normalize_fields(spec, self._extract_items(spec, payload_dict))
        total_count = self._extract_total_count(spec, payload_dict)
        return RecordBatch(
            items=items,
            dataset=dataset,
            total_count=total_count,
            meta={},
            validation=validation,
            raw=payload_dict,
        )

    def fetch(
        self,
        spec: SpecDefinition,
        query: Query,
        format_hint: str | None = None,
    ) -> tuple[dict[str, str], dict[str, object]]:
        """Return the request parameters together with the decoded raw payload (for recording).

        Unlike query, this performs no envelope interpretation or
        normalization — a low-level entry point so recording tools can store
        raw/expected themselves. A path-segment credential is in the URL, not in
        query parameters, so it is left out of the returned parameters.
        """
        self._require_supported_envelope(spec)
        params = self.build_params(spec, query, format_hint=format_hint)
        payload, _provenance = self._request(spec, params, query=query)
        if spec.auth.type == "path_segment":
            key_slot = _path_key_slot(spec)
            params = {key: value for key, value in params.items() if key != key_slot}
        return params, payload

    def request_raw(
        self,
        spec: SpecDefinition,
        params: dict[str, object],
        format_hint: str | None = None,
    ) -> dict[str, object]:
        """Return the decoded raw payload without envelope interpretation (raw escape hatch)."""
        declared = {param.name: param for param in spec.params}
        string_params: dict[str, str] = {}
        for key, value in params.items():
            param_spec = declared.get(key)
            encoded = scalar_filter_value(
                key,
                value,
                allow_bool=param_spec is not None and param_spec.type == "boolean",
                provider=spec.provider,
                dataset_id=spec.id,
            )
            if encoded is not None:
                string_params[key] = encoded
        self._add_auth_params(spec, string_params)
        format_value = self._resolve_format_value(spec, format_hint)
        format_param = spec.endpoint.format_param
        if format_param is not None and format_param.name and format_value is not None:
            string_params.setdefault(format_param.name, format_value)
        payload, _provenance = self._request(spec, string_params)
        return payload


def raise_for_code(spec: SpecDefinition, code: str, message: str) -> None:
    """Map error code to standard exception (data.go.kr and Seoul code tables)."""
    seoul = spec.response.envelope == "seoul_service_row"
    if code in _AUTH_ERROR_CODES or (seoul and code in {"INFO-100", "INFO-300"}):
        raise AuthError(message, provider=spec.provider, dataset_id=spec.id, provider_code=code)
    if seoul and code in {"INFO-400", "ERROR-300", "ERROR-301", "ERROR-310", "ERROR-336"}:
        raise InvalidRequestError(
            message, provider=spec.provider, dataset_id=spec.id, provider_code=code
        )
    if code == "22":
        raise RateLimitError(
            message, provider=spec.provider, dataset_id=spec.id, provider_code=code, retryable=False
        )
    if code == "10":
        raise InvalidRequestError(
            message, provider=spec.provider, dataset_id=spec.id, provider_code=code
        )
    if code == "12":
        raise DatasetNotFoundError(
            message, provider=spec.provider, dataset_id=spec.id, provider_code=code
        )
    if code in _SERVICE_UNAVAILABLE_CODES:
        raise ServiceUnavailableError(
            message, provider=spec.provider, dataset_id=spec.id, provider_code=code
        )
    raise ProviderResponseError(
        message, provider=spec.provider, dataset_id=spec.id, provider_code=code
    )


def check_payload_error(spec: SpecDefinition, payload: dict[str, object]) -> None:
    """Check error code path and raise if failure code (shared by record/verify).

    If gateway rejected instead of service, declared code_path won't exist.
    Both builder's verify and record use this function, so check it too.
    """
    error = spec.response.error
    gateway = _gateway_rejection(payload)
    if gateway is not None:
        raise_for_code(spec, gateway[0], gateway[1])
    if error.style == "err_field":
        # kosis family: no code system; err field presence itself means failure.
        err_raw = payload.get("err")
        if isinstance(err_raw, (str, dict)):
            raise ProviderResponseError(
                f"{spec.id}: Provider 오류 응답: {str(err_raw)[:200]}",
                provider=spec.provider,
                dataset_id=spec.id,
            )
        return
    raw_code = _dot_get(payload, _resolve_path(error.code_path, spec))
    # Fallback: Korean Tourism Organization KorService returns errors at top-level
    # resultCode outside envelope (success uses normal envelope). If declared path
    # missing, check top-level.
    if raw_code is None and isinstance(payload.get("resultCode"), (str, int)):
        raw_code = payload.get("resultCode")
    code = result_code_text(raw_code)
    if code is None:
        msg = f"{spec.id}: 응답 envelope에서 에러 코드를 찾을 수 없습니다({error.code_path!r})."
        raise ProviderResponseError(msg, provider=spec.provider, dataset_id=spec.id)

    ok_strings = {str(value) for value in error.ok_values}
    code_as_int = _to_int(code)
    is_success = code in ok_strings or (code_as_int == 0)
    # NODATA_ERROR: no record matched the request. An empty result, not a failure (#787).
    if is_success or is_no_data_code(code):
        return

    raw_message = _dot_get(payload, _resolve_path(_message_path(error.code_path), spec))
    if not isinstance(raw_message, str) or not raw_message:
        alternate = _resolve_path(_alternate_message_path(error.code_path), spec)
        raw_message = _dot_get(payload, alternate)
    if not isinstance(raw_message, str) or not raw_message:
        raw_message = payload.get("resultMsg")
    if not isinstance(raw_message, str) or not raw_message:
        raw_message = payload.get("errMsg")
    message = (
        raw_message if isinstance(raw_message, str) and raw_message else "Provider returned error"
    )
    raise_for_code(spec, code, message)


def extract_items(spec: SpecDefinition, payload: dict[str, object]) -> list[dict[str, object]]:
    """Extract record list using spec's items_path rule (shared by record/verify).

    Supports:
    - {operation} placeholder (lofin family: {operation}.1.row)
    - $ for root (kosis top-level array)
    - neis_double_list envelope merges row blocks per operation
    """
    if spec.response.envelope == "neis_double_list":
        return _extract_neis_rows(spec, payload)
    resolved = _resolve_path(spec.response.items_path, spec) or ""
    if resolved == "$":
        return _normalize_item_list(payload)
    if "." in resolved:
        container_path, leaf = resolved.rsplit(".", 1)
    else:
        container_path, leaf = "", resolved
    container = _dot_get(payload, container_path) if container_path else payload
    if container is None:
        return []
    value = container.get(leaf) if isinstance(container, dict) else None
    return _normalize_item_list(value)


def _extract_neis_rows(spec: SpecDefinition, payload: dict[str, object]) -> list[dict[str, object]]:
    """NEIS double-list envelope: merge all {operation}[].row blocks."""
    blocks = payload.get(spec.endpoint.operation)
    rows: list[dict[str, object]] = []
    if not isinstance(blocks, list):
        return rows
    for block in blocks:
        if not isinstance(block, dict):
            continue
        row_value = block.get("row")
        if isinstance(row_value, list):
            rows.extend(item for item in row_value if isinstance(item, dict))
        elif isinstance(row_value, dict):
            rows.append(row_value)
    return rows


def normalize_items(
    spec: SpecDefinition, items: list[dict[str, object]]
) -> list[dict[str, object]]:
    """Rename, transform and cast ``items`` exactly as a query would, with no transport.

    Replay verification compared only ``extract_items`` — the values *before*
    normalization — so a cast that dropped a leading zero ("06102" → 6102) passed
    it (#613). This gives the verifier the values users actually receive.
    """
    return SpecExecutor._normalize_fields(spec, items)[0]


def extract_total_count(spec: SpecDefinition, payload: dict[str, object]) -> int | None:
    """Extract total count using spec's total_count_path rule (None if absent).

    ``0`` stays ``0``: "no results" and "count unknown" are different answers,
    and ``coerced if coerced else None`` turned the first into the second (#642).
    """
    resolved = _resolve_path(spec.response.total_count_path, spec)
    raw = _dot_get(payload, resolved)
    return _to_int(raw)


def _message_path(code_path: str | None) -> str | None:
    """Infer corresponding resultMsg path from resultCode path."""
    if not code_path:
        return None
    segments = code_path.split(".")
    segments[-1] = "resultMsg"
    return ".".join(segments)


def _alternate_message_path(code_path: str | None) -> str | None:
    """Sibling ``MESSAGE`` path for envelopes that name the code field ``CODE``."""
    if not code_path:
        return None
    segments = code_path.split(".")
    if segments[-1] != "CODE":
        return None
    segments[-1] = "MESSAGE"
    return ".".join(segments)


def _spec_request_parameters(spec: SpecDefinition) -> tuple[MappingProxyType[str, object], ...]:
    """Convert spec params to catalog request_parameters format (#375).

    query_support.filterable_fields only names "filterable" fields, so consumers
    (Builder/Studio) couldn't tell which parameters are **required** or what values
    to use. Spec already has this info; expose it directly.

    Match catalog entry request_parameters (#374) key names so consumers can read
    both paths in one format. name is the calling name (alias first); original API
    param goes in api_name separately — when they differ, name is what users pass.
    """
    parameters: list[MappingProxyType[str, object]] = []
    for param in spec.params:
        entry: dict[str, object] = {
            "name": param.exposed_name,
            "required": param.required,
            "type": param.type,
        }
        if param.alias:
            entry["api_name"] = param.name
        if param.description:
            entry["description"] = param.description
        if param.example is not None:
            entry["example"] = param.example
        if param.enum:
            entry["enum"] = list(param.enum)
        parameters.append(MappingProxyType(entry))
    return tuple(parameters)


def spec_schema(spec: SpecDefinition, dataset: DatasetRef) -> SchemaDescriptor | None:
    """Build the ``SchemaDescriptor`` a spec's ``fields`` declare (#643)."""
    if not spec.fields:
        return None
    fields = []
    for declared in spec.fields:
        extra = {
            key: value
            for key, value in (
                ("unit", declared.unit),
                ("source_name", declared.source_name),
                ("transform", declared.transform),
            )
            if value
        }
        fields.append(
            FieldDescriptor(
                name=declared.name,
                title=declared.title,
                type=declared.type,
                description=declared.description,
                raw=MappingProxyType(extra),
                constraints=FieldConstraints(format=declared.format) if declared.format else None,
                semantic_kind=declared.semantic_kind,
            )
        )
    return SchemaDescriptor(
        dataset=dataset, fields=fields, raw=MappingProxyType({"source": "spec", "spec_id": spec.id})
    )


def build_spec_dataset_ref(spec: SpecDefinition) -> DatasetRef:
    """Convert SpecDefinition to DatasetRef with catalog-equivalent semantics."""
    paginated = spec.pagination.type in {"page_no_rows", "page_display", "pindex_psize"}
    pagination = PaginationMode.OFFSET if paginated else PaginationMode.NONE
    if spec.pagination.type == "index_range":
        pagination = PaginationMode.INDEX
    query_support = QuerySupport(
        pagination=pagination,
        filterable_fields=frozenset(param.exposed_name for param in spec.params),
        max_page_size=spec.pagination.max_size,
    )
    raw_metadata: dict[str, object] = {}
    request_parameters = _spec_request_parameters(spec)
    if request_parameters:
        raw_metadata["request_parameters"] = request_parameters
    if spec.source is not None and spec.source.verified_at:
        # Spec basis date — lets consumers judge metadata freshness.
        raw_metadata["verified_at"] = spec.source.verified_at
    # ``allowed`` without its attribution text is reported as ``unknown`` (#812).
    licence = reported_license(spec.license)
    if licence is not None:
        raw_metadata["license"] = {
            "type": licence.type,
            "redistribution": licence.redistribution,
            "attribution": licence.attribution,
            "quota": licence.quota,
            "pii_columns": list(licence.pii_columns),
            "commercial_use": licence.commercial_use,
        }
    return DatasetRef(
        id=spec.id,
        provider=spec.provider,
        dataset_key=spec.dataset_key,
        name=spec.title,
        representation=Representation.API_JSON,
        # SCHEMA only where fields are declared: get_schema answers None otherwise.
        operations=frozenset(
            {Operation.LIST, Operation.RAW} | ({Operation.SCHEMA} if spec.fields else set())
        ),
        query_support=query_support,
        description=spec.description,
        tags=(spec.provider, "spec"),
        source_url=spec.source.url if spec.source else None,
        raw_metadata=MappingProxyType(raw_metadata),
        license=licence,
    )


class SpecDatasetAdapter:
    """Expose one Provider's spec bundle as ProviderAdapter protocol.

    Pilot version before registry integration: provides same interface as
    built-in adapters but spec executor performs queries. call_raw always
    returns the raw payload.
    """

    def __init__(self, provider: str, specs: list[SpecDefinition], executor: SpecExecutor) -> None:
        """Initialize the adapter with provider ID, spec list, and executor."""
        self._provider = provider
        self._specs = {spec.dataset_key: spec for spec in specs if spec.provider == provider}
        self._executor = executor
        self.requires_api_key: bool = any(spec.auth.type != "none" for spec in self._specs.values())

    @property
    def name(self) -> str:
        """Return the Provider identifier."""
        return self._provider

    def list_datasets(self) -> list[DatasetRef]:
        """Return all held specs as DatasetRef."""
        return [build_spec_dataset_ref(spec) for spec in self._specs.values()]

    def search_datasets(self, text: str) -> list[DatasetRef]:
        """Return substring search results in id, title, description."""
        needle = text.lower()
        return [
            build_spec_dataset_ref(spec)
            for spec in self._specs.values()
            if needle in spec.id.lower()
            or needle in spec.title.lower()
            or (spec.description is not None and needle in spec.description.lower())
        ]

    def get_dataset(self, dataset_key: str) -> DatasetRef:
        """Resolve a provider-local key into a DatasetRef.

        Raises:
            DatasetNotFoundError: The key is unknown.
        """
        spec = self._specs.get(dataset_key)
        if spec is None:
            msg = f"Unknown dataset key for spec adapter: {self._provider}.{dataset_key}"
            raise DatasetNotFoundError(msg, provider=self._provider)
        return build_spec_dataset_ref(spec)

    def query_records(self, dataset: DatasetRef, query: Query) -> RecordBatch:
        """Run a canonical list query through the spec executor."""
        spec = self._specs.get(dataset.dataset_key)
        if spec is None:
            msg = f"Unknown dataset key for spec adapter: {dataset.id}"
            raise DatasetNotFoundError(msg, provider=self._provider, dataset_id=dataset.id)
        return self._executor.query(spec, dataset, query)

    def query_records_all(
        self,
        dataset: DatasetRef,
        query: Query,
        *,
        max_pages: int | None = None,
        partial: bool = False,
    ) -> Iterator[RecordBatch]:
        """Multi-page query with global column casting (#481, #614, #789).

        Casting is decided once across the whole result (all-or-nothing per column,
        #481), so no page can be cast — and therefore none can be yielded — until the
        last page has been fetched. Every page is requested first, then one batch per
        page is yielded.

        **Memory is one page, not the result** (#789). A fetched page is written to a
        temporary file and only its evidence for the casting decision is kept; once
        the last page is in, the pages are read back one at a time, cast and yielded.
        The file holds the whole result — bounded by ``max_pages`` pages — and is
        removed when the generator finishes, fails or is closed.

        **A page that fails takes the earlier ones with it.** If a request fails, or a
        provider error comes back, on page *n*, the exception propagates and no batch
        is yielded: pages 1 to *n*-1 are discarded with the temporary file. They could
        not be yielded earlier without knowing how their columns would be cast.

        **Unless the caller asks to keep them** (``partial=True``, #876). Then the
        columns are cast over the pages that were read, those pages are yielded, and
        ``IncompleteListError`` is raised with the failure as its cause. A provider
        key's daily quota is spent on every page requested; without this a failure on
        page 31 spent 31 requests and returned nothing. A failure on the first page is
        raised as it is.

        Pagination follows :meth:`SpecExecutor.query` exactly: ``page_size``
        is capped to the spec's ``pagination.max_size`` and ``next_page`` is
        computed from the capped value, so a request for more rows than the
        provider serves does not end the walk early.

        Each batch keeps what a single ``query()`` would carry: its own
        ``raw`` payload, ``meta["provenance"]``, ``next_page`` and a
        ``validation`` report for that page's rows. The report for the
        whole result — the one that governed casting — is in
        ``meta["validation_total"]`` on every batch.

        Raises:
            DatasetNotFoundError: The dataset key is unknown.
            InvalidRequestError: More than ``max_pages`` pages would be
                needed. As in the legacy ``Dataset.list_all`` path, the
                ``max_pages`` batches already fetched are yielded first.
            IncompleteListError: With ``partial=True``, a request after the first
                failed; the pages before it were yielded first.
        """
        spec = self._specs.get(dataset.dataset_key)
        if spec is None:
            msg = f"Unknown dataset key for spec adapter: {dataset.id}"
            raise DatasetNotFoundError(msg, provider=self._provider, dataset_id=dataset.id)

        effective_max = max_pages if max_pages is not None else 1000
        decision = _CastingDecision(spec)
        spool = _PageSpool()
        failure: PublicDataError | None = None
        safety_error: InvalidRequestError | None = None
        try:
            total_count: int | None = None
            page_query = query
            next_page: int | None = None
            previous_staged: list[dict[str, object]] | None = None
            consecutive_empty_pages = 0

            while True:
                try:
                    page = self._executor._fetch_page(spec, page_query)
                    payload, provenance, staged = page.payload, page.provenance, page.staged
                except PublicDataError as error:
                    if not partial or not len(spool):
                        raise
                    # Keep what was read (#876): cast and yield it, then raise.
                    failure = error
                    break
                page_count = extract_total_count(spec, payload)
                if total_count is None:
                    total_count = page_count
                next_page = _next_page(spec, page_query, page_count, len(staged))

                # Match the legacy paging guard (#837) before either observing or
                # spooling the offending page. Retain only the previous page's rows.
                if staged and previous_staged == staged:
                    safety_error = InvalidRequestError(
                        "Detected repeated page: the provider may ignore the page parameter.",
                        provider=self._provider,
                        dataset_id=dataset.id,
                    )
                elif not staged:
                    consecutive_empty_pages += 1
                    if consecutive_empty_pages >= 3:
                        safety_error = InvalidRequestError(
                            "Received 3 consecutive empty pages while paginating.",
                            provider=self._provider,
                            dataset_id=dataset.id,
                        )
                else:
                    consecutive_empty_pages = 0

                if safety_error is not None:
                    if not partial:
                        raise safety_error
                    # With partial=True, yield only the safe, already staged pages
                    # before raising the integrity error (not IncompleteListError).
                    break

                previous_staged = staged
                # The evidence stays; the rows go to disk (#789).
                decision.observe(staged)
                spool.append(_FetchedPage(staged, payload, provenance, next_page))

                if next_page is None or len(spool) >= effective_max:
                    break
                page_query = replace(page_query, page=next_page)

            # Global casting decision across all pages (#481), made from the evidence.
            validation_total = decision.report()
            if not validation_total.ok:
                logger.info(
                    "normalization validation issues",
                    extra={"dataset_id": spec.id, "issue_count": len(validation_total.issues)},
                )

            for fetched in spool:
                # The page's own report runs on a copy, so it cannot disturb the
                # global decision applied to the rows that are yielded.
                page_copy = [dict(record) for record in fetched.staged]
                _, page_validation = SpecExecutor._finalize_casting(spec, page_copy)
                decision.apply(fetched.staged)
                yield RecordBatch(
                    items=fetched.staged,
                    dataset=dataset,
                    total_count=total_count,
                    next_page=fetched.next_page,
                    meta={
                        "provenance": fetched.provenance,
                        "validation_total": validation_total,
                    },
                    validation=page_validation,
                    raw=fetched.payload,
                )
        finally:
            spool.close()

        if failure is not None:
            raise IncompleteListError(
                failure, pages=len(spool), provider=dataset.provider, dataset_id=dataset.id
            ) from failure
        if safety_error is not None:
            raise safety_error
        if next_page is not None:
            raise InvalidRequestError(
                f"Pagination limit exceeded: reached {effective_max + 1} pages "
                f"(max: {effective_max}). "
                "This may indicate a bug in the provider API or an infinite pagination loop.",
                provider=self._provider,
                dataset_id=dataset.id,
            )

    def parse_raw(self, dataset: DatasetRef, payload: Mapping[str, object]) -> RecordBatch:
        """Parse a saved response payload into a RecordBatch without a request (#914)."""
        spec = self._specs.get(dataset.dataset_key)
        if spec is None:
            msg = f"Unknown dataset key for spec adapter: {dataset.id}"
            raise DatasetNotFoundError(msg, provider=self._provider, dataset_id=dataset.id)
        return self._executor.parse_payload(spec, dataset, payload)

    def get_schema(self, dataset: DatasetRef) -> SchemaDescriptor | None:
        """The schema a spec declares in ``fields``, in declaration order (#643).

        Returns ``None`` when the spec declares no fields: the columns are then
        unknown, and an empty list would claim there are none.

        ``title`` and ``format`` stay unset — ``FieldSpec`` has neither, and their
        mapping belongs to the column-metadata contract (#644), not to a guess here.
        ``unit``, ``source_name`` and ``transform`` go in ``raw``.

        Raises:
            DatasetNotFoundError: The key has no spec.
        """
        spec = self._specs.get(dataset.dataset_key)
        if spec is None:
            msg = f"Unknown dataset key for spec adapter: {dataset.id}"
            raise DatasetNotFoundError(msg, provider=self._provider, dataset_id=dataset.id)
        return spec_schema(spec, dataset)

    def call_raw(self, dataset: DatasetRef, operation: str, params: dict[str, object]) -> object:
        """Guarantee the raw escape hatch returning the original payload."""
        spec = self._specs.get(dataset.dataset_key)
        if spec is None:
            msg = f"Unknown dataset key for spec adapter: {dataset.id}"
            raise DatasetNotFoundError(msg, provider=self._provider, dataset_id=dataset.id)
        return self._executor.request_raw(spec, params)


__all__ = [
    "SpecDatasetAdapter",
    "SpecExecutor",
    "build_spec_dataset_ref",
    "check_payload_error",
    "extract_items",
    "extract_total_count",
    "normalize_items",
    "spec_schema",
    "raise_for_code",
]
