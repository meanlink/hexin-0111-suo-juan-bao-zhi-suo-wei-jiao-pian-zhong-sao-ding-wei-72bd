CREATE TABLE rescan_tickets (
    job TEXT PRIMARY KEY,
    request INTEGER NOT NULL UNIQUE REFERENCES locates(request),
    scanner TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'planned' CHECK(state IN ('planned','issued','stale')),
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    stale_reason TEXT
);
CREATE TABLE rescan_results (
    job TEXT PRIMARY KEY REFERENCES rescan_tickets(job),
    ruler_edition INTEGER NOT NULL,
    reel_revision INTEGER NOT NULL,
    pixel INTEGER NOT NULL,
    station TEXT NOT NULL
);
CREATE INDEX work_state ON rescan_tickets(state, created_at);
