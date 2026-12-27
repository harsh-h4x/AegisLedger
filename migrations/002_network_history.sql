-- Public provider cache/history (no tenant or case data). Run as migration owner.
CREATE TABLE IF NOT EXISTS aegis_network_samples (
    network text NOT NULL CHECK (network IN ('bitcoin','testnet4')),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    snapshot jsonb NOT NULL CHECK (jsonb_typeof(snapshot)='object'),
    PRIMARY KEY (network,recorded_at)
);
-- The restricted runtime needs SELECT, INSERT, DELETE only on this public table.
