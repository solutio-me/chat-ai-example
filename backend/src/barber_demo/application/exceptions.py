"""Exceções da camada de aplicação: condições que cruzam a fronteira de um port,
não específicas de um adaptador (`domain/exceptions.py` é só para o domínio puro).
"""

from __future__ import annotations


class ApplicationError(Exception):
    """Base de toda exceção levantada pela camada de aplicação."""


class AppointmentConflictError(ApplicationError):
    """Dois agendamentos disputaram o mesmo horário e só um pôde vencer.

    Levantada por `add()` de qualquer implementação de `AppointmentRepository`
    (`application/ports.py`) quando a garantia final de "nunca dois no mesmo
    horário" rejeita a sobreposição — no adaptador Postgres (B3), a constraint
    `EXCLUDE USING gist` da migration `001_core.sql`; numa implementação em memória
    (B1), a checagem equivalente feita no próprio `add()`. O caso de uso decide o que
    responder ao cliente (ex.: oferecer horários alternativos); este tipo só garante
    que toda implementação do port sinalize a mesma condição, para que o caso de uso
    não precise conhecer o adaptador por trás do port.
    """
