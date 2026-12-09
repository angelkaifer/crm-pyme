"""Punto de entrada: ``crm-pyme`` o ``python -m crm_pymes.main``."""

from __future__ import annotations

import uvicorn

from .api import crear_app
from .config import ajustes


def main() -> None:
    """Arranca el servidor de desarrollo en el puerto configurado."""
    uvicorn.run(crear_app(), host="0.0.0.0", port=ajustes.puerto)


if __name__ == "__main__":
    main()
