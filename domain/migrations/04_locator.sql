CREATE TABLE imprints (
    issue TEXT NOT NULL,
    page INTEGER NOT NULL CHECK(page>0),
    callmark TEXT NOT NULL REFERENCES reels(callmark),
    frame INTEGER NOT NULL CHECK(frame>=0),
    caption TEXT NOT NULL,
    PRIMARY KEY(issue,page),
    UNIQUE(callmark,frame)
);
CREATE TABLE locates (
    request INTEGER PRIMARY KEY,
    issue TEXT NOT NULL,
    page INTEGER NOT NULL,
    strip TEXT REFERENCES strips(strip),
    strip_revision INTEGER,
    reel_revision INTEGER NOT NULL,
    ruler_edition INTEGER,
    pixel INTEGER,
    status TEXT NOT NULL CHECK(status IN ('verified','manual')),
    FOREIGN KEY(issue,page) REFERENCES imprints(issue,page)
);
CREATE INDEX locate_issue ON locates(issue,page,request);
