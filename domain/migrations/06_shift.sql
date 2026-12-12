CREATE TABLE shift_batches (
    station TEXT NOT NULL,
    shift TEXT NOT NULL,
    seed TEXT NOT NULL,
    ticket_total INTEGER NOT NULL CHECK(ticket_total>=0),
    selected INTEGER NOT NULL CHECK(selected>=0),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(station,shift)
);
CREATE TABLE shift_batch_jobs (
    station TEXT NOT NULL,
    shift TEXT NOT NULL,
    position INTEGER NOT NULL CHECK(position>=0),
    job TEXT NOT NULL REFERENCES rescan_tickets(job),
    callmark TEXT NOT NULL REFERENCES reels(callmark),
    frame INTEGER NOT NULL CHECK(frame>=0),
    PRIMARY KEY(station,shift,position),
    UNIQUE(station,shift,job),
    FOREIGN KEY(station,shift) REFERENCES shift_batches(station,shift)
);
CREATE INDEX shift_job_position ON shift_batch_jobs(station,shift,position);
