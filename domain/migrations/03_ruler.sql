CREATE TABLE markers (
    strip TEXT NOT NULL REFERENCES strips(strip),
    frame INTEGER NOT NULL,
    pixel INTEGER NOT NULL,
    PRIMARY KEY(strip,frame),
    UNIQUE(strip,pixel)
);
CREATE TABLE rulers (
    strip TEXT PRIMARY KEY REFERENCES strips(strip),
    slope REAL NOT NULL,
    intercept REAL NOT NULL,
    worst REAL NOT NULL CHECK(worst>=0),
    anchors INTEGER NOT NULL CHECK(anchors>=3),
    marker_digest TEXT NOT NULL,
    edition INTEGER NOT NULL DEFAULT 1,
    strip_revision INTEGER NOT NULL
);
