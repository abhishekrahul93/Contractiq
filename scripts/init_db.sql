-- ═══════════════════════════════════════════════════════════
-- ContractIQ Database Schema
-- Revenue Leakage Detection Platform
-- ═══════════════════════════════════════════════════════════

-- Extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";       -- fuzzy text search

-- ── Customers ─────────────────────────────────────────────
CREATE TABLE customers (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name            VARCHAR(255) NOT NULL,
    external_id     VARCHAR(100) UNIQUE,          -- ERP/CRM customer ID
    industry        VARCHAR(100),
    tier            VARCHAR(50) DEFAULT 'standard',
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_customers_name_trgm ON customers USING gin (name gin_trgm_ops);

-- ── Contracts ─────────────────────────────────────────────
CREATE TABLE contracts (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    customer_id     UUID REFERENCES customers(id),
    title           VARCHAR(500) NOT NULL,
    contract_type   VARCHAR(100),                  -- MSA, SaaS, Supply, etc.
    status          VARCHAR(50) DEFAULT 'active',  -- active, expired, terminated
    effective_date  DATE,
    expiration_date DATE,
    total_value     DECIMAL(15, 2),
    currency        VARCHAR(3) DEFAULT 'USD',
    file_path       VARCHAR(1000),                 -- S3 path to original doc
    file_hash       VARCHAR(64),                   -- SHA-256 for dedup
    page_count      INTEGER,
    processing_status VARCHAR(50) DEFAULT 'pending', -- pending, processing, completed, failed
    health_score    DECIMAL(5, 2),                 -- 0-100 composite score
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_contracts_customer ON contracts(customer_id);
CREATE INDEX idx_contracts_status ON contracts(status);
CREATE INDEX idx_contracts_expiration ON contracts(expiration_date);

-- ── Extracted Clauses ─────────────────────────────────────
CREATE TABLE clauses (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contract_id     UUID REFERENCES contracts(id) ON DELETE CASCADE,
    clause_type     VARCHAR(100) NOT NULL,         -- pricing, escalation, penalty, renewal, etc.
    raw_text        TEXT NOT NULL,                  -- original text from contract
    page_number     INTEGER,
    start_offset    INTEGER,                       -- character offset in document
    end_offset      INTEGER,
    -- Structured extracted values
    extracted_data  JSONB DEFAULT '{}',            -- {rate: 3.0, unit: "percent", period: "annual", ...}
    confidence      DECIMAL(5, 4),                 -- model confidence 0.0-1.0
    -- LLM explanation cache
    plain_english   TEXT,                          -- cached LLM explanation
    explanation_model VARCHAR(100),                -- which model generated it
    explained_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_clauses_contract ON clauses(contract_id);
CREATE INDEX idx_clauses_type ON clauses(clause_type);
CREATE INDEX idx_clauses_extracted ON clauses USING gin (extracted_data);

-- ── Billing Records ───────────────────────────────────────
CREATE TABLE billing_records (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    customer_id     UUID REFERENCES customers(id),
    contract_id     UUID REFERENCES contracts(id),
    invoice_number  VARCHAR(100),
    invoice_date    DATE NOT NULL,
    due_date        DATE,
    line_item       VARCHAR(500),
    product_code    VARCHAR(100),
    quantity        DECIMAL(12, 4),
    unit_price      DECIMAL(12, 4),
    total_amount    DECIMAL(15, 2),
    currency        VARCHAR(3) DEFAULT 'USD',
    payment_status  VARCHAR(50) DEFAULT 'pending', -- pending, paid, overdue
    source_system   VARCHAR(100),                  -- which ERP/CRM
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_billing_customer ON billing_records(customer_id);
CREATE INDEX idx_billing_contract ON billing_records(contract_id);
CREATE INDEX idx_billing_date ON billing_records(invoice_date);
CREATE INDEX idx_billing_product ON billing_records(product_code);

-- ── Leakage Alerts ────────────────────────────────────────
CREATE TABLE leakage_alerts (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contract_id     UUID REFERENCES contracts(id),
    customer_id     UUID REFERENCES customers(id),
    clause_id       UUID REFERENCES clauses(id),
    alert_type      VARCHAR(100) NOT NULL,         -- pricing_drift, missed_escalation, penalty_gap, etc.
    severity        VARCHAR(20) NOT NULL,          -- critical, high, medium, low
    title           VARCHAR(500) NOT NULL,
    description     TEXT,
    -- Financial impact
    expected_amount DECIMAL(15, 2),
    actual_amount   DECIMAL(15, 2),
    leakage_amount  DECIMAL(15, 2),                -- expected - actual
    annualized_impact DECIMAL(15, 2),
    recovery_probability DECIMAL(5, 4),            -- ML-predicted probability
    -- Status tracking
    status          VARCHAR(50) DEFAULT 'open',    -- open, investigating, confirmed, dismissed, recovered
    assigned_to     VARCHAR(255),
    resolved_at     TIMESTAMPTZ,
    resolution_note TEXT,
    -- AI recommendation
    recommended_action TEXT,
    -- Detection metadata
    detection_method VARCHAR(50),                  -- rule_based, ml_anomaly, hybrid
    model_version   VARCHAR(50),
    confidence      DECIMAL(5, 4),
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_alerts_contract ON leakage_alerts(contract_id);
CREATE INDEX idx_alerts_severity ON leakage_alerts(severity);
CREATE INDEX idx_alerts_status ON leakage_alerts(status);
CREATE INDEX idx_alerts_type ON leakage_alerts(alert_type);
CREATE INDEX idx_alerts_impact ON leakage_alerts(annualized_impact DESC);

-- ── Contract Embeddings (for similarity search) ───────────
CREATE TABLE contract_embeddings (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    contract_id     UUID REFERENCES contracts(id) ON DELETE CASCADE,
    chunk_index     INTEGER NOT NULL,
    chunk_text      TEXT NOT NULL,
    embedding       VECTOR(384),                   -- sentence-transformers dimension
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(contract_id, chunk_index)
);

-- ── Audit Log ─────────────────────────────────────────────
CREATE TABLE audit_log (
    id              UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    entity_type     VARCHAR(50) NOT NULL,          -- contract, alert, clause
    entity_id       UUID NOT NULL,
    action          VARCHAR(50) NOT NULL,          -- created, updated, status_changed
    actor           VARCHAR(255),
    old_values      JSONB,
    new_values      JSONB,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_audit_entity ON audit_log(entity_type, entity_id);
CREATE INDEX idx_audit_time ON audit_log(created_at DESC);

-- ── Analytics Materialized Views ──────────────────────────
CREATE MATERIALIZED VIEW mv_leakage_summary AS
SELECT
    c.customer_id,
    cu.name AS customer_name,
    la.alert_type,
    la.severity,
    COUNT(*)                        AS alert_count,
    SUM(la.leakage_amount)          AS total_leakage,
    SUM(la.annualized_impact)       AS total_annual_impact,
    AVG(la.recovery_probability)    AS avg_recovery_prob,
    DATE_TRUNC('month', la.created_at) AS month
FROM leakage_alerts la
JOIN contracts c ON la.contract_id = c.id
JOIN customers cu ON c.customer_id = cu.id
WHERE la.status != 'dismissed'
GROUP BY c.customer_id, cu.name, la.alert_type, la.severity,
         DATE_TRUNC('month', la.created_at);

CREATE MATERIALIZED VIEW mv_contract_health AS
SELECT
    c.id AS contract_id,
    c.title,
    c.customer_id,
    cu.name AS customer_name,
    c.status,
    c.expiration_date,
    c.total_value,
    COUNT(DISTINCT cl.id)           AS clause_count,
    COUNT(DISTINCT la.id)           AS open_alerts,
    COALESCE(SUM(la.leakage_amount), 0) AS total_leakage,
    CASE
        WHEN c.expiration_date < NOW() + INTERVAL '30 days' THEN 'expiring_soon'
        WHEN COUNT(DISTINCT la.id) FILTER (WHERE la.severity = 'critical') > 0 THEN 'at_risk'
        WHEN COUNT(DISTINCT la.id) > 3 THEN 'needs_review'
        ELSE 'healthy'
    END AS health_status
FROM contracts c
LEFT JOIN customers cu ON c.customer_id = cu.id
LEFT JOIN clauses cl ON cl.contract_id = c.id
LEFT JOIN leakage_alerts la ON la.contract_id = c.id AND la.status = 'open'
GROUP BY c.id, c.title, c.customer_id, cu.name, c.status, c.expiration_date, c.total_value;
