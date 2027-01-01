"""Client implementations for the A2S protocol.

This package exports the synchronous :class:`~little_a2s.A2S` and
:class:`~little_a2s.A2SGoldsource` clients, the asynchronous
:class:`~little_a2s.AsyncA2S` and :class:`~little_a2s.AsyncA2SGoldsource`
clients, and the event filtering helpers :func:`~little_a2s.filter_type`,
:func:`~little_a2s.first`, and :func:`~little_a2s.last`.
"""

from .async_ import AsyncA2S as AsyncA2S, AsyncA2SGoldsource as AsyncA2SGoldsource
from .sync import A2S as A2S, A2SGoldsource as A2SGoldsource
from .types import (
    Address as Address,
    filter_type as filter_type,
    first as first,
    last as last,
)

__all__ = (
    "A2S",
    "A2SGoldsource",
    "Address",
    "AsyncA2S",
    "AsyncA2SGoldsource",
    "filter_type",
    "first",
    "last",
)
