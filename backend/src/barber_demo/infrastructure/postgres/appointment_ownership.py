"""Quem (`session_id`) criou, de verdade, cada agendamento via `book_appointment`.

Correção de segurança pedida na revisão do G4 (#6, Revisor Python): `cancel_appointment`
(B1) só confere posse comparando `customer_name`, texto que o próprio cliente declara
na conversa (`interfaces/cli/identity.py`) — uma sessão nova que se declarar com o nome
de outro cliente herdava a posse de qualquer agendamento daquele nome. `session_id` é a
única identidade que a conversa não deixa o cliente escolher; gravar aqui quem criou a
reserva é o que permite `interfaces/cli/tool_executor.py` recusar um cancelamento
entre sessões diferentes, antes mesmo de chamar o caso de uso de B1 (ver migration
`003_appointment_sessions.sql`).
"""

from __future__ import annotations

from psycopg_pool import ConnectionPool


class PostgresAppointmentOwnership:
    """Implementa `interfaces.cli.tool_executor.AppointmentOwnershipStore`."""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool

    def record(self, appointment_id: str, session_id: str) -> None:
        """Grava quem criou `appointment_id`. Upsert por `appointment_id`, mas NUNCA
        troca o dono de um registro já existente (`DO NOTHING`): uma vez gravado, só a
        própria sessão original é dona — mesmo que, por algum bug, este método seja
        chamado de novo para o mesmo id."""
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO appointment_sessions (appointment_id, session_id)
                VALUES (%s, %s)
                ON CONFLICT (appointment_id) DO NOTHING
                """,
                (appointment_id, session_id),
            )

    def session_id_for(self, appointment_id: str) -> str | None:
        """`None` quando não há registro (ex.: agendamento semeado fora do chat,
        `seed.py`) — nesse caso quem chama decide o que fazer (hoje, cair de volta na
        checagem por nome de B1)."""
        with self._pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT session_id FROM appointment_sessions WHERE appointment_id = %s",
                (appointment_id,),
            )
            row = cur.fetchone()
        return row[0] if row is not None else None
