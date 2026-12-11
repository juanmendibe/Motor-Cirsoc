from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class Cita:
    reglamento: str  # "CIRSOC 201-2025"
    articulo: str  # "Tabla 9.3.1.1"
    nota: str = ""

    def __str__(self) -> str:
        return f"{self.reglamento}, {self.articulo}" + (f" ({self.nota})" if self.nota else "")

    def dict(self) -> dict:
        return asdict(self) | {"texto": str(self)}


CRITERIO = Cita("Criterio de predimensionado", "no es exigencia del reglamento")
