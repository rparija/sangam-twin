CREATE TABLE IF NOT EXISTS experiment_result (
    query_key text PRIMARY KEY,
    result jsonb NOT NULL,
    refreshed_at timestamptz NOT NULL DEFAULT now()
);
