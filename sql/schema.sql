CREATE TABLE IF NOT EXISTS symptom_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL,
    description TEXT NOT NULL
        CHECK (length(trim(description)) BETWEEN 1 AND 500),
    severity INTEGER NOT NULL
        CHECK (
            typeof(severity) = 'integer'
            AND severity BETWEEN 1 AND 10
        ),
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_patient_timestamp
ON symptom_logs(patient_id, created_at, id);
