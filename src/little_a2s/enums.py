"""Shared enum helpers."""


class _EnumReprMixin:
    def __repr__(self) -> str:
        name = self.name  # ty: ignore[missing-attribute]
        return f"{type(self).__name__}.{name}"
