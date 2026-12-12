CREATE TABLE IF NOT EXISTS demo_manifest (
    fixture TEXT PRIMARY KEY,
    installed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE reels (
    callmark TEXT PRIMARY KEY,
    film_width INTEGER NOT NULL CHECK(film_width IN (16,35)),
    shelf TEXT NOT NULL,
    first_frame INTEGER NOT NULL CHECK(first_frame>=0),
    last_frame INTEGER NOT NULL,
    orientation INTEGER NOT NULL CHECK(orientation IN (-1,1)),
    condition TEXT NOT NULL DEFAULT 'available' CHECK(condition IN ('available','withdrawn')),
    revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>0),
    CHECK(first_frame<=last_frame)
);
CREATE TABLE breaks (
    callmark TEXT NOT NULL REFERENCES reels(callmark),
    after_frame INTEGER NOT NULL,
    lost_frames INTEGER NOT NULL CHECK(lost_frames>0),
    detail TEXT NOT NULL,
    PRIMARY KEY(callmark,after_frame)
);
CREATE INDEX reel_shelf ON reels(shelf, callmark);
CREATE INDEX reel_breaks ON breaks(callmark, after_frame);
