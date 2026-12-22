# Public API specification — KPubData SDK

## 1. Top-level API

```python
from kpubdata import Client
```

## Credential transport safety

Recognized credentials in requests to an API origin must not be sent over
plaintext HTTP (#893), including through raw calls. Credentials visible in query
or header arguments, transport config or provider requirements are refused with
`TransportError` before cache reads or
client initialization. This includes named query/header credentials and
adapter-declared secret values such as path keys. Adapters must declare values
sent under unlisted names or inside request bodies.
Stateless unauthenticated HTTP/raw requests remain available; endpoints are never silently
upgraded. Exact historical HTTP fixture replay remains offline and does not prove
HTTPS/live-provider verification. A replay miss cannot bypass the live guard.

One owner-approved exception exists (#1147, 2026-12-22): the `seoul` provider may
send its credential to the exact origin `http://openapi.seoul.go.kr:8088`, because
Seoul Open Data Plaza serves that API only over plain HTTP. Every other provider
and every other origin still refuses credential-bearing plaintext HTTP, and a
followed redirect to another origin is refused as before.

The remaining HTTP specs cannot be used live until their HTTPS endpoints and
trusted recordings are migrated under #893. This guard does not complete that
migration or certify catalogue credential issuers. A final prepared-request check
also covers client-default headers/query parameters, authentication, URL userinfo
and cookies, including cookies set by earlier HTTPS responses. That check runs
only when a prepared request is about to be sent: an existing anonymous HTTP
cache hit can return without it, with no credentials transmitted. This containment
does not redesign cache keys or resolve inherited cache isolation for credentials
added through the underlying HTTPX client, including on HTTPS.
Followed redirects
cannot send recognized or adapter-declared credentials over HTTP, even with
`follow_credentialed_redirects=True`. This tightens HTTP downgrade handling;
that option still does not establish safety for credential forwarding to another
HTTPS origin.

The SDK's default cookie jar does not accept cookies from HTTP responses. This
prevents anonymous routing cookies from turning later HTTP calls
into credentialed requests, including during redirects or concurrent requests.
The raw response headers and `response.cookies` remain available. Explicit or
preloaded cookies and cookies retained from HTTPS responses still require HTTPS.
Stateful cookie-based HTTP sessions are not supported by this containment.
Late prepared-request errors retain the supplied provider/dataset context without
including raw credentials or attaching them to request extensions.
The returned HTTPX client's hooks and transports must not be rewritten while
requests are in flight; caller-supplied code is not an untrusted-code sandbox.
Changing its cookie jar/policy opts out of the default jar's cookie-preservation
guarantee. Cleanup for a substituted ordinary HTTPX jar can discard HTTP cookies
but cannot reconstruct HTTPS state that its own policy already allowed HTTP to
overwrite. The prepared-request credential check remains enforced.

Proxy authentication is a separate hop: HTTPX may add credentials from a proxy URL
inside its proxy transport, after request hooks run. The origin-request guard does
not inspect or certify that configuration. Authenticated plaintext proxies can
expose their proxy credentials even for HTTPS destination URLs; use a protected
proxy hop or omit proxy credentials. Explicit `Proxy-Authorization` headers on an
origin HTTP request are still refused. Inherited late-client credential cache
isolation and cross-HTTPS-origin redirect policy also remain outside this patch.

## 2. Client construction

### Explicit construction

```python
client = Client(
    provider_keys={
        "datago": "...",
        "seoul": "...",
    },
    timeout=10.0,
    cache=True,
    cache_ttl_seconds=3600,
)
```

`Client(...)` supports these transport/cache options:

- `timeout: float = 30.0`
- `max_retries: int = 3`
- `cache: bool | ResponseCache = False`
  - `False`: disable cache (default)
  - `True`: use default disk cache directory
  - `ResponseCache(...)`: use a caller-supplied cache instance.
    `ResponseCache(base_dir=..., max_bytes=...)` bounds the cache on disk
    (default 256 MiB). Each successful write deletes expired entries, then the
    oldest entries until the total fits. A negative or non-integer `max_bytes`
    raises `ValueError`; `0` stores nothing.
- `cache_ttl_seconds: int = 86400`
- `env_keys: bool = True`
  - `True`: a provider missing from `provider_keys` is looked up in the
    environment (`KPUBDATA_<PROVIDER>_API_KEY`, then `<PROVIDER>_API_KEY`)
  - `False`: explicit-keys-only — only `provider_keys` is used, for every call
    (including `probe`), and no credential is read from the environment
    (including `KPUBDATA_SGIS_CONSUMER_SECRET`). Use it when the client holds
    someone else's key, so a missing entry is never filled with the operator's
    key (#694)

Any other keyword argument is a `TypeError` (#781): an option is applied or
refused, never silently dropped.
An option of the wrong type or out of range is a `ConfigError` at construction:
`env_keys` must be a real `bool` (a string such as `"no"` is refused, not read as
true), `cache` a `bool` or a `ResponseCache`, `max_retries` and
`cache_ttl_seconds` integers `>= 0` (a `bool` is not an integer here), `timeout`
a positive number or `None`, and `provider_keys` a dict of str to str (a `None`
value counts as absent).

### Environment construction

```python
client = Client.from_env()
```

`Client.from_env()` additionally honors:

- `KPUBDATA_CACHE_ENABLED=1` (legacy alias: `KPUBDATA_CACHE=1`)
- `KPUBDATA_CACHE_DIR=/custom/cache/path`
- `KPUBDATA_CACHE_TTL_SECONDS=3600` (legacy alias: `KPUBDATA_CACHE_TTL=3600`)

When a preferred name and its legacy alias are both set to non-empty values,
differing values raise `ConfigError` instead of silently ignoring one.

### Closing

- `client.close()` closes the transport resources the client uses. It is idempotent;
  a client used again after `close()` rebuilds its connection pools lazily.
- `Client` is a context manager: `with Client.from_env() as client:` calls `close()`
  on exit.

## 3. Discovery API

```python
client.datasets.list()
client.datasets.list(provider="datago")
client.datasets.search("예보")
client.datasets.search("forecast", provider="datago")
client.datasets.search("weathr", threshold=0.5)  # fuzzy match
client.dataset("datago.apt_trade")
```

### Search behavior

`search(text, *, provider=None, threshold=0.5)` scores each dataset against
*text* using substring, token-overlap, and fuzzy matching across **name**,
**description**, **tags**, **id**, **dataset_key**, and **provider**. Results are
returned in descending relevance order.

- **Exact substring** match in any field → score 1.0, so it is included for any
  *threshold* up to 1.0. A *threshold* above 1.0 excludes everything
  (`search("apt_trade", threshold=1.01)` returns `[]`).
- **Fuzzy match** via `difflib.SequenceMatcher` → included if score ≥ *threshold*.
- **threshold** default is `0.5`.  Raise it (e.g. `0.8`) for stricter results,
  lower it (e.g. `0.2`) for broader recall.

Discovery refuses arguments of the wrong type with canonical errors:
`client.dataset()` given a non-str id raises `DatasetNotFoundError`;
`datasets.list()` and `datasets.search()` given a non-str `provider`, a non-str
`text` or a `threshold` that is not a finite number raise `InvalidRequestError`.

Each `DatasetRef` returned by discovery exposes:
- `id`, `provider`, `dataset_key`, `name`, `representation`, `operations`
- `description`: human-readable summary (may be ``None``)
- `tags`: categorization keywords as a tuple (e.g. ``("weather", "forecast")``)
- `source_url`: link to original API documentation (may be ``None``)
- `license`: the spec's `license` section as parsed (`LicenseSpec`), or ``None`` when the
  dataset declares none. ``None`` means unknown, never "no restrictions" (#609)
- `status`: a `DatasetStatus` — how far the dataset has been verified (#783):
  `application_required` (the call is refused until an application is approved),
  `fixture_verified` (tests pass on fixtures; no recorded live response),
  `live_verified` (a recorded live response exists), and `in_progress`, `planned`,
  `production`, `unstable`, `broken`, `retired`. It is what `SUPPORTED_DATA.md`
  records, shipped with the package, not a live check — `Client.probe()` makes the
  call. ``None`` means the table does not list the dataset (`datago.generic`, a
  provider registered at run time): unknown, never "verified"
- `verification`: a `VerificationLevel` — how far the dataset has been checked, alone
  (#842). It stays `fixture_verified` while `status` is `application_required`. ``None``
  for an unlisted or a retired dataset
- `application_requirement`: an `ApplicationRequirement` — `required`, `not_required` or
  `unknown` (#842). It says what is recorded: the catalogue's declared
  `application.required`, then the `application.required` that
  `dataset_metadata.json` records (a spec has no `application` field, #902), then a
  recorded `application_required` level. `unknown` is not "none needed"

`DatasetRef.to_dict()` returns the reference as a JSON-serialisable dict (#784): the
fields above plus `query_support`, `request_parameters`, `application` and
`verified_at`, with `status` as its string value. A spec dataset's `application` is the
entry `dataset_metadata.json` records for it (#902). Every key is always present and
``None`` means "nothing declared". The key list is in
[`docs/compatibility.md`](./docs/compatibility.md) §3; `kpubdata datasets list
--format json` and `datasets show --format json` print the same dict, except that `datasets show` adds
`capabilities` (a copy of `query_support` under its older name) and
`raw_metadata_keys` (the sorted keys of the provider metadata `to_dict()` leaves out).

### Spec definitions

`find_spec(dataset_key, provider=None)` returns the `SpecDefinition` of a spec-served
dataset, or ``None``; `discover_specs()` returns all of them. `SpecDefinition` is
importable as `from kpubdata import SpecDefinition` (#913). It is a frozen dataclass.

The compatibility promise covers only these attributes:

- `id`, `provider`, `dataset_key`
- `examples`: a tuple of examples, each with `name` and `params`
- `pagination.type`
- `endpoint.base_url`
- `auth.type`

Every other attribute of `SpecDefinition`, and of the objects nested in it, is **not
covered** by the compatibility promise: it may be renamed, retyped or removed in any
release. Nothing is added to the stable list until it is documented here.

## 4. Bound dataset operations

### List/query

```python
dataset = client.dataset("datago.apt_trade")
result = dataset.list(LAWD_CD="11680", DEAL_YMD="202503")
```

`list()` returns exactly one page of results. When another page is available,
the returned `RecordBatch.next_page` is set.

Filter values are transmitted only as explicitly supported scalars: strings,
integers, finite numbers and Decimal values. Optional `None` filters are
omitted rather than transmitting the literal string `"None"`; an explicitly
provided `None` for a required spec filter is an error. Boolean values are
accepted only for spec parameters declared with `type: boolean` (serialized as
lowercase `true`/`false`). Lists, mappings, datetime objects and other
unsupported objects raise `InvalidRequestError` **before an HTTP request**.
Date/period formats are provider-specific: pass the required format as a
string, rather than relying on an implicit conversion. Existing text and
numeric filter strings are not reformatted (#968). This applies to every
provider's `list()`, spec-backed or custom adapter; custom adapters declare no
boolean parameters, so they refuse boolean values.

A `list()` filter named like a parameter the SDK sets is handled the same way on
spec-backed datasets and on these adapters, with names matched case-insensitively:

| Adapter | Credential (dropped) | Paging (refused) | Response format (refused) |
| :--- | :--- | :--- | :--- |
| spec datasets | the spec's auth parameter | the spec's page and size parameters | the spec's format parameter |
| datago | the service key parameter | `pageNo`/`numOfRows` (or the odcloud names) | the format parameter |
| localdata, semas | the service key parameter | `pageNo`, `numOfRows` | the format parameter |
| neis | `KEY` | `pIndex`, `pSize` | `Type` |
| korean | `key` | `start`, `num` | `req_type` |
| kipris | `serviceKey` | `pageNo`, `numOfRows` | `_type` |
| lofin | `Key` | `pIndex`, `pSize` | `Type` |
| law | `OC` | `page`, `display`, `page_size` | `type` |
| kosis | `apiKey` | — | `format`, `jsonVD` |
| sgis | `accessToken` | — | — |

A paging or format name raises `InvalidRequestError` naming the filter (never its
value) before any HTTP request: for paging use `page` and `page_size`; the
response format is fixed by the adapter. A filter named like the credential
parameter is dropped, never sent or echoed, because the credential always comes
from the configured key. data.go.kr fixed catalogue parameters, law's `target`
and kosis's `orgId`/`tblId`/`startPrdDe`/`endPrdDe` keep their existing handling
(the SDK's value is sent), and korean's `type_search` may still be set by a filter. fds, bok and seoul put the key and paging in the URL
path, so no filter can reach them. bok `list()` sends only the `frequency`,
`start_date` and `end_date` filters and seoul `list()` only the dataset's path
parameters; any other filter on them raises `InvalidRequestError` naming the
filter before any HTTP request, instead of being dropped. `call_raw` keeps provider-native parameter
handling, except that on neis, korean, kipris, kosis, law, lofin, localdata and
semas a parameter named like the credential, in any case, never replaces or
duplicates the configured key. lofin `call_raw` also reads `pIndex`/`pSize` (and
`page`/`page_size`) in any case as the page values and never sends a second `Type`,
`pIndex` or `pSize`: a `Type` other than `json`, or one name given twice in
different cases, raises `InvalidRequestError` before any HTTP request. Every
`InvalidRequestError` from these filter and parameter checks carries `provider` and
`dataset_id`.

For spec-backed normalized queries, every declared required filter must be
present after authentication, format and pagination parameters are assembled.
Missing required filters and invalid declared enum values raise
`InvalidRequestError` before transport. These errors name the public filter alias and
omit rejected values. A spec's examples are sample calls, not implicit defaults.
An explicit empty string remains a supplied value; an enum still restricts it
when declared. Optional and undeclared filters keep their existing behavior.
`call_raw()` keeps provider-native parameter handling without enforcing these
normalized required/enum constraints (#969).

A declared parameter is recognised by its public alias and by its provider name, so
the provider name cannot be used to skip enum validation. Giving the same parameter
under both spellings raises `InvalidRequestError`. A spec-backed dataset declares no
time range, sorting, field selection or cursor paging, so a `list()` that sets
`start_date`, `end_date`, `sort`, `fields` or `cursor` raises `InvalidRequestError`
instead of dropping the option. Pass the provider's own date or sort parameters as
filters under the names the spec declares.

### List all pages

```python
dataset = client.dataset("datago.apt_trade")
for batch in dataset.list_all(LAWD_CD="11680", DEAL_YMD="202503"):
    for item in batch.items:
        print(item)
```

`list_all()` yields one `RecordBatch` per page and follows `next_page`
automatically until pagination is exhausted. `page` and `page_size` are
pagination controls, not filters: they are never sent as raw provider
parameters. When more than `max_pages` pages (default 1000) would be needed,
the pages fetched so far are yielded and then `InvalidRequestError` is raised.
This is intentional: `max_pages` is a safety limit against runaway pagination,
not a way to take the first N pages, so a cut-off result never looks complete.
Exactly `max_pages` pages are yielded and page `max_pages + 1` is not requested.
A result that ends on page `max_pages` — its last page reports no next page or
cursor — finishes without an error. To keep a capped prefix on purpose, iterate
in a loop and catch the `InvalidRequestError` after it.
Catching it also catches other pagination faults, because a repeated provider
page and several empty pages in a row with a continuation token also raise
`InvalidRequestError`, as does a pagination cycle (a page or cursor requested
twice) on the legacy `Dataset.list_all` path only. Code that
keeps a capped prefix should tell them apart instead of accepting any truncation,
for example by checking that it received exactly `max_pages` pages before it
treats the error as the intended cap. Do not rely on the message text.

Existing `index_range` specs report `query_support.pagination` as `index`.
Normalized single and bulk queries use `page` and the capped `page_size` to
construct each URL range, respecting the declared zero- or one-based start.

For spec-backed datasets, `list_all()` decides column casting across all pages
at once, so it **buffers**: every page is fetched before the first batch is
yielded.
`page_size` is capped to the spec's `pagination.max_size`, as in `list()`. Each
batch still carries its own page's `raw`, `meta["provenance"]`, `next_page` and
`validation`; `meta["validation_total"]` holds the report for the whole result,
which is the one that decided casting.

On that path a fetched page waits in a temporary file, not in memory, so memory use
follows the page size and not the size of the result (#789). If a page fails, the
exception propagates and no batch is yielded — the pages fetched before it are
discarded.

`list_all(partial=True)` keeps them (#876). When a request after the first fails,
the pages read before it are yielded — on the spec path, cast over those pages —
and then `IncompleteListError` is raised. Its `pages` is how many were yielded, its
`__cause__` is the failure, and the failure's `provider`, `status_code`,
`provider_code` and `retryable` are copied onto it. A failure of the first request is
raised as it is, since nothing was read. The other paths already yield each page as
it arrives; `partial=True` gives them the same ending, so a caller tells a short
listing from a complete one the same way on every path. `partial` must be a bool.

The pages arrive before the exception, so consume the generator in a loop and catch
around it. `list(dataset.list_all(partial=True))` loses them: the exception leaves
`list()` before it returns anything.

```python
from kpubdata import IncompleteListError

rows = []
try:
    for batch in dataset.list_all(partial=True):
        rows.extend(batch.items)
except IncompleteListError as error:
    print(f"kept {error.pages} page(s); stopped by {error.__cause__!r}")
```

`IncompleteListError` covers a failed request only. A listing that a safety guard
stops ends with `InvalidRequestError` instead, and how much it returned depends on
the path (#1171):

| Stop | legacy (catalog) path | spec-backed, `partial=False` | spec-backed, `partial=True` |
|---|---|---|---|
| reached `max_pages` | the pages read are yielded | the pages read are yielded | the pages read are yielded |
| provider repeats a page, or 3 empty pages in a row | the pages read before the offending page are yielded | **no page is yielded** | the pages read before the offending page are yielded |

On a spec-backed dataset the default `partial=False` yields nothing when the
integrity guard stops the walk, because the columns are cast over every page
together (#481, #965). A caller that needs the pages read before the guard must ask
for `partial=True`. Only a repeated-page or empty-page stop is reported this way:
`partial=True` still raises `IncompleteListError` for a failed request.
Because `partial` is now an option of `list_all()`, it can no longer be sent as a
provider filter of that name through `list_all()`.

Dataset metadata may expose provider-specific pagination styles through
`DatasetRef.query_support.pagination`, including `offset`, `cursor`, and
index-window based `index` pagination.

#### Query validation

`list()` validates canonical query parameters and raises `InvalidRequestError` for invalid values before provider invocation:

| Parameter | Accepted values |
|---|---|
| `page` | `None` or positive integer (`>= 1`) |
| `page_size` | `None` or positive integer (`>= 1`) |
| `cursor` | `None` or non-empty string |
| `start_date`, `end_date` | `None` or non-empty string (provider-specific format) |
| `fields`, `sort` | `None` or `list[str]` |

Other kwargs are passed as provider-specific filters to the adapter. For example, `dataset.list(region="11", custom_param="value")` passes `{"region": "11", "custom_param": "value"}` as provider-specific filters.

**Provider-specific rules** (enforced by adapters):
- Required provider parameters (e.g., some datasets require `start_date`/`end_date`)
- Provider-specific date formats (e.g., `YYYYMM` vs `YYYYMMDD`)
- Provider-specific maximum page size: a `page_size` above the dataset's
  `query_support.max_page_size` is cut to that maximum before it is sent, so
  `list_all()` advances by the size the provider honours instead of skipping rows
  (datago, localdata, semas, bok, lofin, law; neis, korean, kipris and fds already
  capped). Seoul refuses a `page_size` above 1000 instead. A single `list()` therefore
  returns at most `max_page_size` rows, with `next_page` set when more remain; use
  `list_all()` to read everything. The cap is only as good as the declared maximum,
  and the datago, bok and semas values are not yet checked against each service.
- A dataset whose `query_support.pagination` is `none` (kosis, krx, sgis) answers
  in one response: a `page` other than 1 raises `InvalidRequestError`, and
  `page_size` is accepted with no effect.

### Schema

```python
schema = dataset.schema()
```

### Raw

```python
raw = dataset.call_raw(operation="list", LAWD_CD="11680", DEAL_YMD="202503")
```

A **spec-backed** dataset has one request, so it ignores the `operation` argument:
any value sends the spec's request with `params`. Spec-backed datasets are the ones
defined by a YAML file under `src/kpubdata/specs/`; for the other datasets the
adapter decides what `operation` selects.

For **spec-backed** datasets, the raw escape hatch uses the same provider
credential and host allowlist rules as normalized queries. Credentials come
from `Client(provider_keys=...)` or the permitted SDK environment fallback,
not from a raw filter that happens to be named `serviceKey`. For
`path_segment` authentication, the key is inserted into the URL path and
is not forwarded as a query parameter. Both the spec base host and the
resolved path-template host are checked before reading a credential; the
actual URL is checked once more before transmission (#972). Provider-specific
custom adapter behavior is unchanged.
Configured-key precedence applies to the exact declared authentication parameter
name. Additional raw parameter names keep their existing case-sensitive spelling;
this does not certify how every provider interprets differently cased duplicates.

### Parsing a saved payload

```python
raw = dataset.call_raw(LAWD_CD="11680", DEAL_YMD="202503")
batch = dataset.parse_raw(raw)
```

`Dataset.parse_raw(payload: Mapping[str, object]) -> RecordBatch` turns an
already-received payload into the `RecordBatch` that `list()` would return for
it, with no request and no credential lookup. It is for spec-backed datasets;
on other datasets it raises `UnsupportedCapabilityError`.

It applies the same envelope check, item extraction, field normalization and
total-count reading as `list()`:

- a provider error code raises the same canonical error (`AuthError`,
  `RateLimitError`, `ProviderResponseError`, ...) as `list()`, with the same
  `provider_code`;
- a payload that is not a mapping, or whose envelope does not carry the
  declared error-code path, raises `ParseError`;
- otherwise it returns a `RecordBatch` with the normalized `items`, `total_count`
  when the envelope advertises one, `validation` and `raw` set to the payload;
- `meta` is empty and `next_page` is `None`, because no request or page
  parameters were given.

The payload is not modified.

## 4a. Reachability probe

```python
from kpubdata import PROBE_STATUSES, Client, ProbeResult

client = Client(provider_keys={"datago": user_key}, env_keys=False)
one: ProbeResult | None = client.probe("datago.apt_trade")
every: list[ProbeResult] = client.probe_all(provider="datago")
```

- `Client.probe(dataset_id) -> ProbeResult | None` — at most one call per
  dataset, classified into `PROBE_STATUSES` (the `ProbeStatus` vocabulary of
  ADR 0005). It covers:
  - every spec-defined dataset, called through its spec with the first
    `examples[]` entry;
  - the catalogue datasets (no spec) of the data.go.kr adapters `datago`,
    `semas` and `localdata`, called through the adapter with one
    `list` call of one record (`page=1`, `page_size=1`). These adapters share
    data.go.kr's gateway, which refuses a key not activated for the service
    with HTTP 403 (raised as `AuthError`), and its result-code table, so the
    verdict means the same as a spec dataset's. A dataset that needs filters
    is called without them; once the gateway lets the key through, the
    service's answer to the missing filters reads `params_invalid`.

  It returns `None` for every other id: an unknown one, a catalogue dataset
  without a `list` operation (`datago.generic`), and the catalogue datasets of
  every other provider, whose error codes are their own and would have to be
  guessed onto this vocabulary.
- `Client.probe_all(*, provider=None) -> list[ProbeResult]` — every
  spec-defined dataset, or those of one provider. It does not enumerate
  catalogue datasets; probe those one at a time with `probe`.
- Provider names are matched case-insensitively, as in `dataset()` and
  `datasets.list()`. `probe_all` raises `ProviderNotRegisteredError` for an
  unknown `provider`, as `datasets.list` does; `probe` still returns `None` for
  an unknown id. A non-str `dataset_id` or `provider` raises
  `InvalidRequestError`.
- A failed call is the verdict, not an exception.
- Probing uses its own fast-fail transport (15 s timeout, zero retries, no
  cache), not the client's `timeout`, `max_retries` or `cache`.
- When the dataset needs a key the client does not have, no call is made and
  the status is `auth_unknown`.
- `ProbeResult` is a frozen dataclass: `dataset_id`, `service_id` (the
  data.go.kr service the activation request is made for), `status`,
  `probed_at` (ISO 8601, UTC), `detail`, and the evidence fields the drift
  step reads (docs/LIVE_PROBE.md): `http_status` (200 on success, the raised
  error's status otherwise), `result_code` (the provider code read off the
  raised error; `None` on success — a successful query does not parse the
  envelope), `latency_ms` (the one call), `schema_hash` (a fingerprint of the
  returned field names; `None` when the call failed or the page was empty)
  and `classification` (the `DriftClassification` this outcome feeds the
  dataset status machine; `None` when the outcome says nothing about the
  upstream API). Each evidence field is `None` where it could not be
  observed — never guessed. Configured keys never appear in `detail`, in log
  records or in exception messages.

## 5. Convenience aliases

Optional convenience aliases may be added for common datasets, but only if they do not obscure the canonical dataset id.

Example:

```python
client.apartment_trades.list(LAWD_CD="11680", DEAL_YMD="202503")
```

Rules:

- convenience aliases are secondary
- docs should always show the canonical `client.dataset(...)` path

## 6. Return values

### `list()`

Returns `RecordBatch`.

`RecordBatch.validation` is a `ValidationReport | None` (`None` when the adapter did
not run field-level validation). A report holds `issues: tuple[FieldIssue, ...]` and
exposes:

| Member | Description |
|---|---|
| `ok` | `True` when there are no issues |
| `issues_of(kind)` | Issues of one `IssueKind` (`"uncastable"`, `"missing"`, `"undeclared"`); raises `ValueError` for an unknown kind |
| `to_dict()` | JSON-serialisable `{"ok": bool, "issues": [...]}` |

Counts are taken on the value the cast sees, so numeric null markers (`""`, `"-"`)
count as nulls. A page with no records produces an empty (ok) report.

### `list_all()`

Returns a generator of `RecordBatch` values, one per page.

### `schema()`

Returns `SchemaDescriptor | None`.

`schema()` is not gated by `DatasetRef.operations`: a dataset without `Operation.SCHEMA`
may still return a schema, and it does not raise `UnsupportedCapabilityError`. `None` means
the schema is unknown, not that the dataset has no fields.

`SchemaDescriptor.fields` contains `FieldDescriptor` objects. Each `FieldDescriptor` may carry a `constraints: FieldConstraints | None` with structured metadata:

| Attribute | Type | Description |
|---|---|---|
| `max_length` | `int \| None` | Maximum character length |
| `min_value` | `float \| None` | Minimum numeric value |
| `max_value` | `float \| None` | Maximum numeric value |
| `pattern` | `str \| None` | Regex pattern |
| `allowed_values` | `tuple[str, ...] \| None` | Permitted values |
| `format` | `str \| None` | Semantic format hint (e.g. `"YYYYMM"`) |

### `call_raw()`

Returns provider-native payload / response object.

### `parse_raw()`

Returns a `RecordBatch` built from a saved payload, with no request. On a
spec-backed dataset it applies the same envelope errors, normalization and total
count as `list()`; a payload that is not a mapping or does not carry the declared
envelope error-code path raises `ParseError`. Other datasets raise
`UnsupportedCapabilityError`.

## 7. Public API promises

KPubData SDK promises stability for:

- `Client`
- `Client.from_env()`
- `Client.probe()` / `Client.probe_all()`, `ProbeResult`, `PROBE_STATUSES`
- dataset discovery methods
- `find_spec()` / `discover_specs()` and the `SpecDefinition` they return (#913), limited to the attributes listed under *Spec definitions* below
- `Dataset.list/list_all/schema/call_raw/parse_raw`
- canonical model classes
- canonical error types, each error's `code` and the keys of `to_dict()`
- `SENSITIVE_PARAM_KEYS`: the parameter and header names kpubdata masks as credentials (casefolded, matched exactly). Names are only added
- the serialization schema and the export surface defined in *Serialization and export surface* below (#841)

### Errors

Every error is a `PublicDataError` and carries `provider`, `dataset_id`, `operation`,
`status_code`, `provider_code` and `retryable`. `to_dict()` returns those with `code`,
`type` and `message` as a JSON-serialisable dict; `code` names the kind of failure and
does not change with the message, so map on it rather than on the text.

| Type | `code` | Raised for |
| --- | --- | --- |
| `AuthError` | `auth_error` | HTTP 401, a provider's 403, a provider auth result code |
| `RateLimitError` | `rate_limited` | HTTP 429, a provider quota code |
| `ServiceUnavailableError` | `service_unavailable` | HTTP 503 after retries, a provider outage code |
| `TransportTimeoutError` | `transport_timeout` | the request timed out |
| `TransportError` | `transport_error` | any other HTTP status or network failure |
| `InvalidRequestError` | `invalid_request` | a query the library or the provider refuses |
| `DatasetNotFoundError` | `dataset_not_found` | an unknown dataset id, or a service that is gone |
| `ProviderResponseError` | `provider_response_error` | a response that breaks the provider's contract |
| `ParseError` | `parse_error` | a body that cannot be decoded |
| `ConfigError` | `config_error` | a missing key or invalid configuration |
| `UnsupportedCapabilityError` | `unsupported_capability` | an operation the dataset does not have |
| `ProviderNotRegisteredError` | `provider_not_registered` | a provider absent from the registry |
| `CapabilityContractError` | `capability_contract_error` | an adapter whose declared and actual capabilities disagree; import it from `kpubdata.exceptions` (it is not in `kpubdata.__all__`) |
| `IncompleteListError` | `incomplete_list` | `list_all(partial=True)` stopped after yielding `pages` pages; `__cause__` is the failure |

`RateLimitError`, `ServiceUnavailableError` and `TransportTimeoutError` are
`TransportError`s; `AuthError` is not, so `except TransportError` does not catch a 401.

KPubData SDK does **not** promise stability for:

- internal adapter helper functions
- internal transport implementation details
- provider-specific metadata layout beyond documented keys

### Serialization and export surface (#841)

The public names are the ones in `kpubdata.__all__`. Adding a name to it is a
compatible change; removing or renaming one is a breaking change. These types
are public with the stated limit, whether or not they are in `__all__`:

| Type | Where it comes from | Stability promise |
| --- | --- | --- |
| `Dataset` | returned by `Client.dataset()`; import path `kpubdata.core.dataset` | public as the bound dataset object: `ref`, `id`, `name`, `provider`, `operations`, and the methods in section 4. The constructor is not public. Not re-exported from `kpubdata`; adding that export later is compatible |
| `ValidationReport` | `RecordBatch.validation`; import path `kpubdata.core.models` | public canonical model type: `ok`, `issues`, `issues_of()`, `to_dict()`. Not re-exported from `kpubdata` |
| `ResponseCache` | `Client(cache=...)`; import path `kpubdata.transport.cache` | public only where documented in section 2: the constructor `(base_dir=None, max_bytes=...)`, `base_dir`, `max_bytes` and `clear()`. Other members are internal transport details |
| `SpecDefinition` | `find_spec()`, `discover_specs()` | public only for the attributes listed under *Spec definitions* in section 3 |
| `find_spec()` | `kpubdata` | returns `SpecDefinition | None`; `None` means no spec has that id or key |
| `discover_specs()` | `kpubdata` | returns `list[SpecDefinition]` |

`KPubDataConfig.extra` and `KPubDataConfig.from_env(extra=...)` are deprecated
(#841). Nothing in kpubdata reads `extra`. It stays for at least one minor
release, emits a `DeprecationWarning` when set to a non-empty dict, and is
ignored on the next major or breaking minor release. New code must not use it.

#### Serialization schema

`DatasetRef.to_dict()` returns a JSON-serialisable dict with the fixed key list
in [`docs/compatibility.md`](./docs/compatibility.md) §3: every key is always
present, and `None` means "nothing declared" (unknown), never "none needed" or
"no restrictions". Adding a key is compatible; removing a key or changing its
meaning is breaking. Strings are plain UTF-8 JSON values; enums are their
string values; sets and `frozenset` values are sorted lists.

- `request_parameters` is a list of parameter objects in spec or catalogue
  declaration order (not sorted). Each has `name` (the name a caller passes; the
  spec alias when one is declared), `required` (bool) and `type` (string), and
  optionally `api_name` (the provider's original name when it differs from
  `name`), `description`, `example` and `enum` (list of allowed values).
  `None` means the dataset declares no request parameters.
- `application` is `{"required": bool, "url": str | None}` from the spec or
  catalogue, or from `dataset_metadata.json` when the spec has none; `None` when
  unrecorded. `verified_at` is an ISO `YYYY-MM-DD` date or `None`.
- `status` is a `DatasetStatus` value recorded in the shipped status table
  (`dataset_status.json` / `SUPPORTED_DATA.md`). It is what was last recorded,
  not a live call — `Client.probe()` makes the call. `None` when the dataset is
  not listed. `verification` separates the verification axis from an
  application requirement and stays fixed while an application is pending;
  `application_requirement` records `required`, `not_required` or `unknown`,
  and `unknown` is not "none needed". See section 3 for the value lists.

`ValidationReport.to_dict()` returns `{"ok": bool, "issues": [...]}`. Each issue
has `field`, `kind` (`uncastable`, `missing` or `undeclared`), `declared_type`,
`failed_count`, `sample_values` (list), `non_null_count` and `null_count`, with
every key always present.

#### Deprecation policy

Something that leaves the public surface is not deleted at once. It is announced
in `CHANGELOG.md` under `## [Unreleased]`, emits a `DeprecationWarning` where the
library can do so, and stays for at least one minor release before removal.
Removal is a breaking change and follows the procedure in
[`docs/compatibility.md`](./docs/compatibility.md) §4.

## 8. Anti-goals for the API surface

Avoid turning the public API into:

- copied endpoint names from providers
- a giant generic `query()` with dozens of weakly-defined arguments
- a mandatory dataframe API
- a fake SQL-like language

## 9. Suggested usage style

Preferred:

```python
client.dataset("seoul.subway_realtime_arrival").list(stationName="강남")
```

Acceptable advanced usage:

```python
client.dataset("seoul.subway_realtime_arrival").call_raw(
    "realtimeStationArrival", stationName="강남"
)
```

Discouraged as the main public entry point:

```python
client.call_provider_endpoint("seoul", "SearchSTNTimeTableByIDService", ...)
```

## 10. CLI

설치 후에는 콘솔 스크립트 `kpubdata`를 사용할 수 있습니다.

- 데이터셋 목록: `kpubdata datasets list`
- 메타데이터 확인: `kpubdata datasets show <dataset_id>`
- 정규화 조회: `kpubdata fetch <dataset_id> ...`
- Raw 호출: `kpubdata raw <dataset_id> <operation> ...`

상세 사용법, 출력 형식, 종료 코드, 환경 변수 연동은 [docs/cli.md](./docs/cli.md)를 참고하세요.

---

## 관련 문서

### 이 저장소 내 문서
| 문서 | 설명 |
| :--- | :--- |
| [ARCHITECTURE.md](./ARCHITECTURE.md) | 시스템 아키텍처 설계 |
| [CANONICAL_MODEL.md](./CANONICAL_MODEL.md) | 표준 데이터 모델 정의 |
| [PROVIDER_ADAPTER_CONTRACT.md](./PROVIDER_ADAPTER_CONTRACT.md) | 어댑터 구현 규약 |
| [VALIDATION.md](./VALIDATION.md) | 아키텍처 타당성 검증 |
