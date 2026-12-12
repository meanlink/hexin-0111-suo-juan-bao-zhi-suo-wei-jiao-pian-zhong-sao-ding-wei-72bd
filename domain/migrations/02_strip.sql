CREATE TABLE strips (
    strip TEXT PRIMARY KEY,
    callmark TEXT NOT NULL REFERENCES reels(callmark),
    first_frame INTEGER NOT NULL,
    last_frame INTEGER NOT NULL CHECK(last_frame>first_frame),
    pixels INTEGER NOT NULL CHECK(pixels>80),
    dpi INTEGER NOT NULL CHECK(dpi>=300),
    run TEXT NOT NULL,
    direction INTEGER NOT NULL CHECK(direction IN (-1,1)),
    disposition TEXT NOT NULL DEFAULT 'retained' CHECK(disposition IN ('retained','rejected')),
    revision INTEGER NOT NULL DEFAULT 1,
    UNIQUE(callmark,run,first_frame)
);
CREATE INDEX strips_coverage ON strips(callmark,first_frame,last_frame);
