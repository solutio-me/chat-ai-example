-- Migration 001: núcleo do domínio (serviços, agenda, handoffs).
-- `kb_chunks` fica na migration 002 (R3) — RAG não é escopo deste ticket (B3).
--
-- "Nunca dois no mesmo horário" é garantido AQUI, pelo banco, não pela aplicação: a
-- EXCLUDE USING gist em `appointments` rejeita qualquer INSERT/UPDATE cujo intervalo
-- [start_at, end_at) se sobreponha a outro agendamento ainda `booked`. O modelo é uma
-- única cadeira (sem coluna de recurso), por isso a exclusão é só sobre o intervalo —
-- não precisa de `btree_gist` (essa extensão, já criada por D1, só seria necessária
-- para combinar uma coluna escalar COM o tstzrange na mesma constraint).

CREATE TABLE IF NOT EXISTS services (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    price_cents INTEGER NOT NULL CHECK (price_cents > 0),
    duration_minutes INTEGER NOT NULL CHECK (duration_minutes > 0)
);

CREATE TABLE IF NOT EXISTS appointments (
    id TEXT PRIMARY KEY,
    customer_name TEXT NOT NULL,
    service_id TEXT NOT NULL REFERENCES services (id),
    start_at TIMESTAMPTZ NOT NULL,
    end_at TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('booked', 'cancelled')),
    CONSTRAINT appointments_end_after_start CHECK (end_at > start_at),
    CONSTRAINT appointments_no_overlap_booked
        EXCLUDE USING gist (tstzrange(start_at, end_at) WITH &&) WHERE (status = 'booked')
);

CREATE INDEX IF NOT EXISTS idx_appointments_customer_name ON appointments (customer_name);

CREATE TABLE IF NOT EXISTS handoffs (
    id TEXT PRIMARY KEY,
    -- Chave de deduplicação do caso de uso (B2) é session_id, nunca customer_name:
    -- texto livre que duas sessões diferentes podem compartilhar (domain/handoff.py).
    session_id TEXT NOT NULL,
    customer_name TEXT NOT NULL,
    reason TEXT NOT NULL
        CHECK (reason IN ('refund', 'complaint', 'cancellation_out_of_policy', 'other')),
    -- reason_raw e context nunca aparecem no HandoffCard da API (contrato A0), só no
    -- registro interno — ver docstring de Handoff (domain/handoff.py).
    reason_raw TEXT NOT NULL,
    summary TEXT NOT NULL,
    context TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('open', 'resolved'))
);

CREATE INDEX IF NOT EXISTS idx_handoffs_session_status ON handoffs (session_id, status);
