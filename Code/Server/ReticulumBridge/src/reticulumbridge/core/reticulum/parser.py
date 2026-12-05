from __future__ import annotations

from typing import TypeVar

from pydantic import BaseModel
T = TypeVar('T', bound=BaseModel)


def compress(data: BaseModel, T: type[T]) -> bytes:
    """Komprimiert ein Pydantic-Modell in ein Byte-Array."""
    if not isinstance(data, T):
        raise TypeError(f"Data must be of type {T.__name__}, got {type(data).__name__}")
    data_str = data.model_dump_json()
    return data_str.encode('utf-8')


def decompress(data: bytes, T: type[T]) -> T:
    data_str = data.decode('utf-8')
    return typeify(data_str, T)


def typeify(data: str, T: type[T]) -> T:
    """Parse a JSON message envelope into its corresponding Pydantic model."""
    message = T.model_validate_json(data)
    return message
