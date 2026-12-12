"""扫描条带登记。"""
from domain.reels import usable, verify_span

from domain.inputs import fail, integer, one, rows, text


def capture_strip(conn, body, role):
    strip = text(body, 'strip')
    callmark = text(body, 'callmark')
    first_frame = integer(body, 'first_frame')
    last_frame = integer(body, 'last_frame')
    pixels = integer(body, 'pixels', 81,500000)
    dpi = integer(body, 'dpi', 300,9600)
    run = text(body, 'run')
    direction = integer(body, 'direction', -1,1)
    reel = usable(conn, callmark)
    verify_span(conn, reel, first_frame, last_frame)
    if direction not in {-1,1} or last_frame == first_frame:
        fail('Strip needs two distinct frame ends and a known feed direction',400,'invalid_strip')
    batch_direction = conn.execute(
        'SELECT direction FROM strips WHERE callmark=? AND run=? LIMIT 1',
        (callmark,run),
    ).fetchone()
    if batch_direction and batch_direction['direction'] != direction:
        fail('Feed direction cannot change inside one run', code='reversed_strip')

    row_id = conn.execute(
        'INSERT INTO strips (strip, callmark, first_frame, last_frame, pixels, dpi, run, direction) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (strip, callmark, first_frame, last_frame, pixels, dpi, run, direction,),
    ).lastrowid

    recorded = one(
        conn,
        'SELECT strip, callmark, first_frame, last_frame, pixels, dpi, run, direction FROM strips WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}

def strip_history(conn, body, role):
    callmark = text(body, 'callmark')
    result = rows(
        conn,
        'SELECT strip, first_frame, last_frame, dpi, direction, disposition, revision FROM strips WHERE callmark=? ORDER BY run,first_frame LIMIT 100',
        (callmark,),
    )
    return {'count': len(result), 'records': result}

def reject_strip(conn, body, role):
    strip = text(body, 'strip')
    expected_revision = integer(body, 'revision', 1)
    previous = one(
        conn,
        'SELECT * FROM strips WHERE strip=?',
        (strip,),
    )
    if previous['disposition'] != 'retained':
        fail('Current business state does not support this change', code='wrong_state')
    if previous['revision'] != expected_revision:
        fail('A newer business revision is already present', code='stale_revision')

    conn.execute(
        'UPDATE strips SET disposition=?, revision=revision+1 WHERE strip=?',
        ('rejected', strip),
    )

    return dict(one(
        conn,
        'SELECT strip, disposition, revision FROM strips WHERE strip=?',
        (strip,),
    ))


def current(conn, strip_id):
    strip = one(conn, 'SELECT * FROM strips WHERE strip=?',(strip_id,), 'Unknown strip')
    reel = usable(conn, strip['callmark'])
    if strip['disposition'] != 'retained':
        fail('Scanner intake was rejected', code='rejected_strip')
    verify_span(conn, reel, strip['first_frame'], strip['last_frame'])
    return strip, reel


def candidates(conn, callmark, frame):
    reel = usable(conn, callmark)
    verify_span(conn, reel, frame, frame)
    return rows(
        conn,
        "SELECT * FROM strips WHERE callmark=? AND disposition='retained' "
        "AND first_frame<=? AND last_frame>=? ORDER BY dpi DESC, strip",
        (callmark, frame, frame),
    )


def regular_projection(strip, frame):
    width = strip['last_frame'] - strip['first_frame']
    shift = frame - strip['first_frame'] if strip['direction'] > 0 else strip['last_frame'] - frame
    return round(shift * strip['pixels'] / width)
def strip_record(conn, body, role):
    strip = text(body, 'strip')
    item = one(
        conn,
        'SELECT strip, callmark, run, disposition, revision FROM strips WHERE strip=?',
        (strip,),
        'Unknown strips reference',
    )

    return {
        **dict(item),
        'found': True,
    }

def strips_by_pass(conn, body, role):
    callmark = text(body, 'callmark')
    run = text(body, 'run')
    one(
                                 conn,
                                 'SELECT 1 FROM reels WHERE callmark=?',
                                 (callmark,),
                              )

    data = rows(
        conn,
        'SELECT strip, callmark, first_frame, last_frame, direction FROM strips WHERE callmark=? AND run=? ORDER BY first_frame LIMIT 100',
        (callmark, run,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }
