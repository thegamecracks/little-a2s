"""Multipart response buffering and assembly."""

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

from little_a2s.errors import (
    CompressionMismatchError,
    DecompressionError,
    DuplicateResponsePartError,
    NonPositiveResponseTotalError,
    PacketSizeMismatchError,
    PayloadChecksumMismatchError,
    PayloadIndicesOutOfRangeError,
    PayloadSizeMismatchError,
    ResponseIDMismatchError,
    ResponsePartIndexRangeError,
    ResponseTotalMismatchError,
)
from little_a2s.headers import Compression, MultiGoldsourceHeader, MultiHeader

__all__ = (
    "MultiAnyHeader",
    "MultiPartResponse",
)

MultiAnyHeader = MultiHeader | MultiGoldsourceHeader
"""A Source or Goldsource multipart response header."""
T = TypeVar("T")

log = logging.getLogger(__name__)


@dataclass(kw_only=True, slots=True)
class MultiPartResponse:
    """A multi-part response waiting to be assembled.

    Keyword-only and slotted, with mutable public state. This stateful utility
    is excluded from the frozen value-object contract.

    For validation and assembly rules, see
    :doc:`/reference/protocol-behaviour`.

    .. versionchanged:: 1.0.0

        Made slotted. :meth:`add` and :meth:`assemble` now validate response
        metadata, packet indices, compression, decompressed size, and checksum.

    .. versionchanged:: 0.2.0

        Removed the ``current`` attribute.
    """

    id: int
    """Unique raw response ID assigned by the server per answer, including the compression bit."""
    total: int
    """The total number of packets in the response."""
    compressed: Compression | None
    """An optional compression header. Mostly present in ~2006-era engines."""
    payloads: dict[int, bytes] = field(default_factory=dict)
    """A mapping of zero-based packet indices to payload bytes to be assembled."""

    def add(self, header: MultiAnyHeader, payload: bytes) -> None:
        """Add a payload with the given header to the response.

        See :doc:`/reference/protocol-behaviour` for the validation checks and the
        :class:`PayloadError` subclasses raised on failure.

        .. versionchanged:: 1.0.0

            Added validation of nonpositive totals, duplicate or out-of-range
            indices, and Source compression metadata, raising specific
            ``PayloadError`` subclasses without mutating ``payloads`` on failure.

        :raises NonPositiveResponseTotalError: ``total`` is not positive.
        :raises ResponseIDMismatchError: The header ID does not match ``id``.
        :raises ResponseTotalMismatchError: The header total does not match ``total``.
        :raises ResponsePartIndexRangeError: ``header.current`` is out of range.
        :raises DuplicateResponsePartError: The packet index was already received.
        :raises CompressionMismatchError: Source compression metadata differs.
        """
        if self.total <= 0:
            raise NonPositiveResponseTotalError(self.total)
        if header.id != self.id:
            raise ResponseIDMismatchError(self.id, header.id)
        if header.total != self.total:
            raise ResponseTotalMismatchError(self.total, header.total)
        if not 0 <= header.current < self.total:
            raise ResponsePartIndexRangeError(self.total, header.current)
        if header.current in self.payloads:
            raise DuplicateResponsePartError(header.current)
        if isinstance(header, MultiHeader) and header.compressed != self.compressed:
            raise CompressionMismatchError(self.compressed, header.compressed)

        self.payloads[header.current] = payload

    def assemble(self) -> bytes | None:
        """Assemble the payload together if all parts have been received.

        See :doc:`/reference/protocol-behaviour` for completeness, decompression,
        idempotency, and validation rules.

        .. versionchanged:: 1.0.0

            Added total and index validation, bz2 decompression validation,
            and specific ``PayloadError`` subclasses.

        :raises NonPositiveResponseTotalError: ``total`` is not positive.
        :raises PayloadIndicesOutOfRangeError: A stored index is out of range.
        :raises DecompressionError: The compressed payload could not be decompressed.
        :raises PayloadSizeMismatchError: The decompressed size does not match.
        :raises PayloadChecksumMismatchError: The decompressed CRC32 does not match.
        """
        if self.total <= 0:
            raise NonPositiveResponseTotalError(self.total)
        invalid_indices = tuple(
            index
            for index in self.payloads
            if not isinstance(index, int) or not 0 <= index < self.total
        )
        if invalid_indices:
            raise PayloadIndicesOutOfRangeError(self.total, invalid_indices)
        if len(self.payloads) < self.total:
            return None

        payload = b"".join(self.payloads[i] for i in range(self.total))
        if not self.compressed:
            return payload

        return self._decompress_payload(payload)

    def _decompress_payload(self, payload: bytes) -> bytes:
        import bz2  # noqa: PLC0415
        import zlib  # noqa: PLC0415

        assert self.compressed is not None
        size = self.compressed.size
        checksum = self.compressed.checksum

        log.debug("Decompressing bz2 payload")
        try:
            payload = bz2.decompress(payload)
        except (EOFError, OSError, ValueError) as e:
            raise DecompressionError from e

        if len(payload) != size:
            raise PayloadSizeMismatchError(size, len(payload))
        checksum_actual = zlib.crc32(payload)
        if checksum_actual != checksum:
            raise PayloadChecksumMismatchError(checksum, checksum_actual)

        return payload


@dataclass(kw_only=True, slots=True, frozen=True)
class _BufferedResponse:
    response: MultiPartResponse
    source_size: int | None


class _MultipartBuffer:
    """Own in-progress multipart responses and their atomic acceptance."""

    def __init__(self) -> None:
        self._responses: dict[int, _BufferedResponse] = {}

    def receive_part(
        self,
        header: MultiAnyHeader,
        payload: bytes,
        parse: Callable[[bytes], T],
    ) -> T | None:
        record = self._responses.get(header.id)
        if record is None:
            log.debug("Creating new response %d", header.id)
            response = MultiPartResponse(
                id=header.id,
                total=header.total,
                compressed=header.compressed if isinstance(header, MultiHeader) else None,
            )
            source_size = header.size if isinstance(header, MultiHeader) else None
        else:
            log.debug("Found previous response %d", record.response.id)
            if isinstance(header, MultiHeader) and record.source_size != header.size:
                raise PacketSizeMismatchError(record.source_size, header.size)

            response = MultiPartResponse(
                id=record.response.id,
                total=record.response.total,
                compressed=record.response.compressed,
                payloads=record.response.payloads.copy(),
            )
            source_size = record.source_size

        log.debug("Adding payload part %d of %d", header.current + 1, header.total)
        response.add(header, payload)
        assembled = response.assemble()

        if assembled is None:
            self._responses[header.id] = _BufferedResponse(
                response=response,
                source_size=source_size,
            )
            return None

        log.debug("Successfully assembled payload")
        event = parse(assembled)
        previous = self._responses.pop(header.id, None)
        if previous is not None:
            log.debug("Invalidated response %d", previous.response.id)

        return event

    def invalidate(self, response_id: int) -> MultiPartResponse | None:
        record = self._responses.pop(response_id, None)
        if record is None:
            return None

        log.debug("Invalidated response %d", record.response.id)
        return record.response
