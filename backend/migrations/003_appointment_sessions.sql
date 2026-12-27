-- Migration 003: appointment_sessions (ticket G4, #6 — correção de segurança pedida
-- pelo Revisor Python na revisão do G4).
--
-- Achado: `cancel_appointment` (B1) prova posse comparando só `customer_name`, um
-- nome que o PRÓPRIO cliente declara em texto livre na conversa ("my name is X",
-- `interfaces/cli/identity.py`). Como `GET /appointments` (H1, sem auth, decisão do
-- PM) expõe nome e confirmation_id de qualquer agendamento, uma sessão nova podia se
-- declarar com o nome de outro cliente e cancelar uma reserva que não é dela.
--
-- Esta tabela guarda qual `session_id` de verdade criou cada agendamento via
-- `book_appointment` (a única identidade que o chat não deixa o cliente escolher).
-- `interfaces/cli/tool_executor.py` grava uma linha aqui a cada `book_appointment`
-- bem-sucedido, e recusa `cancel_appointment` se existe uma linha para aquele
-- `appointment_id` com outro `session_id` — antes mesmo de chamar o caso de uso de B1.
--
-- De propósito, sem FK para `appointments.id`: um agendamento semeado fora do chat
-- (`seed.py`, B3) nunca tem linha aqui, e nesse caso o comportamento cai de volta no
-- que já existia (checagem por nome) — esta tabela só FECHA o buraco para reservas
-- criadas pela própria composição do G4, não substitui a checagem de B1.
CREATE TABLE IF NOT EXISTS appointment_sessions (
    appointment_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
