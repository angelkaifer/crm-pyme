"""Validación centralizada. Ninguna otra clase repite estas comprobaciones."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _is_str(valor: object, campo: str) -> str:
    """Devuelve ``valor`` como texto no vacío o lanza TypeError/ValueError."""
    if not isinstance(valor, str):
        raise TypeError(f"{campo} debe ser texto, no {type(valor).__name__}")
    texto = valor.strip()
    if not texto:
        raise ValueError(f"{campo} no puede estar vacío")
    return texto


def validar_texto(valor: object, campo: str) -> str:
    return _is_str(valor, campo)


def validar_opcional_texto(valor: object, campo: str) -> str | None:
    if valor is None:
        return None
    texto = _is_str(valor, campo)
    return texto


def validar_email(valor: object, campo: str = "email") -> str:
    texto = _is_str(valor, campo)
    if not _EMAIL.match(texto):
        raise ValueError(f"{campo} no tiene un formato válido: {texto!r}")
    return texto.lower()


def validar_entero(valor: object, campo: str, minimo: int | None = None) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise TypeError(f"{campo} debe ser un entero, no {type(valor).__name__}")
    if minimo is not None and valor < minimo:
        raise ValueError(f"{campo} debe ser mayor o igual que {minimo}, no {valor}")
    return valor


def validar_decimal(valor: object, campo: str, minimo: Decimal | None = None) -> Decimal:
    if isinstance(valor, bool) or not isinstance(valor, (int, float, Decimal, str)):
        raise TypeError(f"{campo} debe ser un número, no {type(valor).__name__}")
    try:
        numero = Decimal(str(valor))
    except Exception as exc:  # noqa: BLE001 - el mensaje debe indicar campo y valor
        raise ValueError(f"{campo} no es un número válido: {valor!r}") from exc
    if numero.is_nan() or numero.is_infinite():
        raise ValueError(f"{campo} debe ser un número finito")
    if minimo is not None and numero < minimo:
        raise ValueError(f"{campo} debe ser mayor o igual que {minimo}, no {valor}")
    return numero


def validar_opcional_fecha(valor: object, campo: str) -> date | None:
    """Devuelve ``valor`` como fecha (o ``None``); acepta ``date`` o texto ISO."""
    if valor is None:
        return None
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str):
        try:
            return date.fromisoformat(valor.strip())
        except ValueError as exc:
            raise ValueError(f"{campo} debe ser una fecha ISO (AAAA-MM-DD), no {valor!r}") from exc
    raise TypeError(f"{campo} debe ser una fecha o texto ISO, no {type(valor).__name__}")


def validar_en(valor: object, campo: str, permitidos: frozenset[str]) -> str:
    texto = _is_str(valor, campo)
    if texto not in permitidos:
        raise ValueError(f"{campo} debe ser uno de {sorted(permitidos)}, no {texto!r}")
    return texto
