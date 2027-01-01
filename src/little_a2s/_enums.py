"""Shared enum helpers."""

__all__ = ("EnumReprMixin",)


class EnumReprMixin:
    def __repr__(self) -> str:
        name = self.name  # ty: ignore[missing-attribute]
        return f"{type(self).__name__}.{name}"
