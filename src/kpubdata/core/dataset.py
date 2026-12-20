"""Bound Dataset — user-facing object for dataset operations."""

from __future__ import annotations

import logging
from collections.abc import Generator, Mapping
from typing import cast

from kpubdata.core.capability import Operation
from kpubdata.core.models import DatasetRef, Query, RecordBatch, SchemaDescriptor
from kpubdata.core.protocol import ProviderAdapter
from kpubdata.exceptions import (
    IncompleteListError,
    InvalidRequestError,
    PublicDataError,
    UnsupportedCapabilityError,
)

from .._typing import override

logger = logging.getLogger("kpubdata.dataset")


def _build_query(kwargs: Mapping[str, object]) -> Query:
    """
    Build a Query from kwargs, separating canonical fields from provider-specific filters.

    Canonical query parameters (extracted as direct Query fields):
        page, page_size, cursor, start_date, end_date, fields, sort

    All other kwargs are preserved in Query.filters for provider-specific handling.

    Args:
        kwargs: Raw keyword arguments from Dataset.list()

    Returns:
        Query with canonical fields populated and remaining kwargs in filters.
    """
    page: object = None
    page_size: object = None
    cursor: object = None
    start_date: object = None
    end_date: object = None
    fields: object = None
    sort: object = None
    filters: dict[str, object] = {}

    for key, value in kwargs.items():
        if key == "page":
            page = value
        elif key == "page_size":
            page_size = value
        elif key == "cursor":
            cursor = value
        elif key == "start_date":
            start_date = value
        elif key == "end_date":
            end_date = value
        elif key == "fields":
            fields = value
        elif key == "sort":
            sort = value
        else:
            filters[key] = value

    return Query(
        filters=filters,
        page=cast(int | None, page),
        page_size=cast(int | None, page_size),
        cursor=cast(str | None, cursor),
        start_date=cast(str | None, start_date),
        end_date=cast(str | None, end_date),
        fields=cast(list[str] | None, fields),
        sort=cast(list[str] | None, sort),
    )


_DEFAULT_MAX_PAGES = 1000


class Dataset:
    """Bound dataset that routes operations to a Provider adapter."""

    def __init__(self, ref: DatasetRef, adapter: ProviderAdapter) -> None:
        """Initialize a dataset bound to a canonical reference and adapter."""

        self._ref: DatasetRef = ref
        self._adapter: ProviderAdapter = adapter

    @property
    def ref(self) -> DatasetRef:
        """Return the immutable canonical dataset reference."""

        return self._ref

    @property
    def id(self) -> str:
        """Return the canonical dataset identifier."""

        return self._ref.id

    @property
    def name(self) -> str:
        """Return a human-readable dataset name."""

        return self._ref.name

    @property
    def provider(self) -> str:
        """Return the Provider identifier that provides this dataset."""

        return self._ref.provider

    @property
    def operations(self) -> frozenset[Operation]:
        """Return the operation capabilities declared for this dataset."""

        return self._ref.operations

    def list(self, **kwargs: object) -> RecordBatch:
        """Query records from this dataset using canonical list semantics.

        Canonical query parameters (page, page_size, cursor, start_date,
        end_date, fields, sort) are extracted as Query fields. Remaining
        kwargs are passed as provider-specific filters.

        Raises:
            UnsupportedCapabilityError: If this dataset does not support list.
        """

        if Operation.LIST not in self._ref.operations:
            logger.debug(
                "Dataset does not support LIST",
                extra={
                    "dataset_id": self._ref.id,
                    "provider": self._ref.provider,
                    "operation": "list",
                },
            )
            raise UnsupportedCapabilityError(
                f"Dataset does not support list: {self._ref.id}",
                provider=self._ref.provider,
                dataset_id=self._ref.id,
                operation=Operation.LIST.value,
            )

        query = _build_query(kwargs)

        logger.debug(
            "Dataset.list dispatching",
            extra={
                "dataset_id": self._ref.id,
                "provider": self._ref.provider,
                "page": query.page,
                "page_size": query.page_size,
                "cursor": query.cursor,
                "start_date": query.start_date,
                "end_date": query.end_date,
                "fields": query.fields,
                "sort": query.sort,
                "filter_keys": sorted(query.filters.keys()),
            },
        )
        batch = self._adapter.query_records(self._ref, query)
        logger.debug(
            "Dataset.list completed",
            extra={
                "dataset_id": self._ref.id,
                "provider": self._ref.provider,
                "item_count": len(batch.items),
                "total_count": batch.total_count,
                "next_page": batch.next_page,
                "next_cursor": batch.next_cursor,
            },
        )
        return batch

    def list_all(
        self,
        *,
        max_pages: int | None = None,
        partial: bool = False,
        **kwargs: object,
    ) -> Generator[RecordBatch, None, None]:
        """Continuously yield RecordBatch while next page or cursor exists.

        Args:
            max_pages: Maximum number of pages to fetch. Defaults to 1000.
                This is a safety limit, not a way to take the first N pages: when
                page N still reports a next page or cursor, the N pages are
                yielded, page N+1 is not requested, and ``InvalidRequestError``
                is raised. A result of exactly N pages ends without an error.
            partial: Keep what was read when a later page fails (#876). The pages
                read before the failed request are yielded, then
                ``IncompleteListError`` is raised with the failure as its cause. A
                failure of the first request is raised as it is: nothing was read.
                Without it, a spec dataset yields nothing when any page fails, since
                its columns are cast over every page together (#481, #789).
            **kwargs: Filter parameters passed to the provider adapter.

        Raises:
            UnsupportedCapabilityError: If this dataset does not support list.
            InvalidRequestError: If more than ``max_pages`` pages would be needed,
                or a pagination cycle or repeated page is detected.
            IncompleteListError: With ``partial=True``, after the pages read
                before a failed request were yielded.
        """
        if Operation.LIST not in self._ref.operations:
            raise UnsupportedCapabilityError(
                f"Dataset does not support list: {self._ref.id}",
                provider=self._ref.provider,
                dataset_id=self._ref.id,
                operation=Operation.LIST.value,
            )

        # Validate max_pages parameter
        if max_pages is not None:
            if isinstance(max_pages, bool):
                raise InvalidRequestError(
                    f"max_pages must be None or a positive integer, got bool: {max_pages}",
                    provider=self._ref.provider,
                    dataset_id=self._ref.id,
                )
            if not isinstance(max_pages, int):
                raise InvalidRequestError(
                    f"max_pages must be None or a positive integer, "
                    f"got {type(max_pages).__name__}: {max_pages}",
                    provider=self._ref.provider,
                    dataset_id=self._ref.id,
                )
            if max_pages <= 0:
                raise InvalidRequestError(
                    f"max_pages must be None or a positive integer, got {max_pages}",
                    provider=self._ref.provider,
                    dataset_id=self._ref.id,
                )

        if not isinstance(partial, bool):
            raise InvalidRequestError(
                f"partial must be True or False, got {type(partial).__name__}: {partial!r}",
                provider=self._ref.provider,
                dataset_id=self._ref.id,
            )

        effective_max_pages = max_pages if max_pages is not None else _DEFAULT_MAX_PAGES

        # Spec-backed datasets: use global column casting across all pages (#481).
        # This prevents mixed types when page 1 casts a column but page 2 cannot.
        # That path buffers every page before yielding the first (see
        # SpecDatasetAdapter.query_records_all).
        query_records_all = getattr(self._adapter, "query_records_all", None)
        # A composite adapter has the method for every key but serves only some
        # (#611); it says which.
        supports = getattr(self._adapter, "supports_query_records_all", None)
        if callable(query_records_all) and (
            not callable(supports) or supports(self._ref.dataset_key)
        ):
            # Split page/page_size/... out of the filters, as list() does, so they
            # drive pagination instead of being sent as raw parameters (#614).
            query = _build_query(kwargs)
            # Passed only when asked for, so an adapter written before #876 is
            # called as it was.
            options: dict[str, object] = {"partial": True} if partial else {}
            batches = query_records_all(self._ref, query, max_pages=effective_max_pages, **options)
            for batch in batches:
                yield batch
            return

        seen_pages: set[int] = set()
        seen_cursors: set[str] = set()
        consecutive_empty_batches = 0
        MAX_CONSECUTIVE_EMPTY = 3

        logger.debug(
            "Dataset.list_all starting",
            extra={
                "dataset_id": self._ref.id,
                "provider": self._ref.provider,
                "filter_keys": sorted(kwargs.keys()),
                "max_pages": effective_max_pages,
            },
        )
        page_kwargs = dict(kwargs)
        # Record the starting page or cursor the first request will use, so a
        # provider that echoes it back is stopped before the second request (#1168).
        start_query = _build_query(page_kwargs)
        if start_query.cursor is not None:
            seen_cursors.add(start_query.cursor)
        elif start_query.page is not None:
            seen_pages.add(start_query.page)
        else:
            seen_pages.add(1)  # We implicitly requested page 1
            seen_cursors.add("")  # We implicitly requested with no cursor
        batch = self.list(**page_kwargs)
        yield batch
        page_index = 1

        # Check for empty batch
        if not batch.items:
            consecutive_empty_batches += 1
        else:
            consecutive_empty_batches = 0

        while batch.next_page is not None or batch.next_cursor is not None:
            page_index += 1

            # Max pages check
            if page_index > effective_max_pages:
                raise InvalidRequestError(
                    f"Pagination limit exceeded: reached {page_index} pages "
                    f"(max: {effective_max_pages}). "
                    "This may indicate a bug in the provider API or an infinite pagination loop.",
                    provider=self._ref.provider,
                    dataset_id=self._ref.id,
                )

            # Cycle detection - check BEFORE making the request
            next_continuation: object = None
            if batch.next_cursor is not None:
                next_continuation = batch.next_cursor
                page_kwargs["cursor"] = batch.next_cursor
                _ = page_kwargs.pop("page", None)
                # Check if we've already used this cursor
                if batch.next_cursor in seen_cursors:
                    raise InvalidRequestError(
                        "Detected pagination cycle: a cursor that was already "
                        "requested was returned again. "
                        "This may indicate a bug in the provider API pagination logic.",
                        provider=self._ref.provider,
                        dataset_id=self._ref.id,
                    )
                seen_cursors.add(batch.next_cursor)
            else:
                next_continuation = batch.next_page
                page_kwargs["page"] = batch.next_page
                _ = page_kwargs.pop("cursor", None)
                # Check if we've already used this page
                if batch.next_page is not None and batch.next_page in seen_pages:
                    raise InvalidRequestError(
                        f"Detected pagination cycle: page {batch.next_page} was already requested. "
                        f"This may indicate a bug in the provider API pagination logic.",
                        provider=self._ref.provider,
                        dataset_id=self._ref.id,
                    )
                if batch.next_page is not None:
                    seen_pages.add(batch.next_page)

            logger.debug(
                "Dataset.list_all advancing",
                extra={
                    "dataset_id": self._ref.id,
                    "iteration": page_index,
                    "next_page": page_kwargs.get("page"),
                    "next_cursor": page_kwargs.get("cursor"),
                },
            )
            previous_items = batch.items
            try:
                batch = self.list(**page_kwargs)
            except PublicDataError as error:
                if not partial:
                    raise
                # The pages before this request have been yielded already (#876).
                raise IncompleteListError(
                    error,
                    pages=page_index - 1,
                    provider=self._ref.provider,
                    dataset_id=self._ref.id,
                ) from error

            # The same rows again under a new page number: the provider is not paging
            # (#837). Going on would repeat the request until the page limit.
            if batch.items and batch.items == previous_items:
                raise InvalidRequestError(
                    f"Detected repeated page: the page after {next_continuation!r} holds "
                    "the same records as the one before it. "
                    "This may indicate that the provider API ignores the page parameter.",
                    provider=self._ref.provider,
                    dataset_id=self._ref.id,
                )

            # Check for consecutive empty batches
            if not batch.items:
                consecutive_empty_batches += 1
                if consecutive_empty_batches >= MAX_CONSECUTIVE_EMPTY:
                    raise InvalidRequestError(
                        f"Received {MAX_CONSECUTIVE_EMPTY} consecutive empty batches "
                        f"with continuation token. "
                        f"Last continuation: {next_continuation}. "
                        "This may indicate a bug in the provider API pagination logic.",
                        provider=self._ref.provider,
                        dataset_id=self._ref.id,
                    )
            else:
                consecutive_empty_batches = 0

            yield batch

        logger.debug(
            "Dataset.list_all completed",
            extra={
                "dataset_id": self._ref.id,
                "iterations": page_index,
            },
        )

    def schema(self) -> SchemaDescriptor | None:
        """Return canonical schema metadata if the provider supplies it."""

        logger.debug(
            "Dataset.schema requested",
            extra={"dataset_id": self._ref.id, "provider": self._ref.provider},
        )
        return self._adapter.get_schema(self._ref)

    def parse_raw(self, payload: Mapping[str, object]) -> RecordBatch:
        """Parse an already-received payload into a RecordBatch, with no request.

        Applies the same envelope check, item extraction and field
        normalization that ``list()`` applies, so a provider error code raises
        the same canonical error it raises on a live query. A payload that is
        not a mapping, or whose envelope does not match the spec, raises
        ``ParseError``.

        Raises:
            UnsupportedCapabilityError: If this dataset is not spec-backed.
            ParseError: If the payload is not a mapping or does not match the
                spec's envelope structure.
        """

        parse = getattr(self._adapter, "parse_raw", None)
        logger.debug(
            "Dataset.parse_raw dispatching",
            extra={"dataset_id": self._ref.id, "provider": self._ref.provider},
        )
        if not callable(parse):
            raise UnsupportedCapabilityError(
                f"Dataset does not support parse_raw: {self._ref.id}",
                provider=self._ref.provider,
                dataset_id=self._ref.id,
                operation="parse_raw",
            )
        return cast(RecordBatch, parse(self._ref, payload))

    def call_raw(self, operation: str, **params: object) -> object:
        """Execute provider-specific operation without canonical normalization.

        Use this escape hatch for provider features not represented in the
        canonical model.
        """

        payload: dict[str, object] = {k: v for k, v in params.items()}
        logger.debug(
            "Dataset.call_raw dispatching",
            extra={
                "dataset_id": self._ref.id,
                "provider": self._ref.provider,
                "operation": operation,
                "param_keys": sorted(payload.keys()),
            },
        )
        return self._adapter.call_raw(self._ref, operation, payload)

    @override
    def __repr__(self) -> str:
        """Return a concise debug representation."""

        return f"Dataset({self._ref.id!r})"


__all__ = ["Dataset"]
