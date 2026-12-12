"""卷盘和帧轨。"""
from domain.inputs import fail, integer, one, rows, text


def register_reel(conn, body, role):
    callmark = text(body, 'callmark')
    film_width = integer(body, 'film_width', 16,35)
    shelf = text(body, 'shelf')
    first_frame = integer(body, 'first_frame')
    last_frame = integer(body, 'last_frame')
    orientation = integer(body, 'orientation', -1,1)
    if first_frame > last_frame or film_width not in {16,35} or orientation == 0:
        fail('Check film gauge, frame order and feed direction', 400, 'invalid_reel')

    row_id = conn.execute(
        'INSERT INTO reels (callmark, film_width, shelf, first_frame, last_frame, orientation) VALUES (?, ?, ?, ?, ?, ?)',
        (callmark, film_width, shelf, first_frame, last_frame, orientation,),
    ).lastrowid

    recorded = one(
        conn,
        'SELECT callmark, film_width, shelf, first_frame, last_frame, orientation FROM reels WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}

def record_break(conn, body, role):
    callmark = text(body, 'callmark')
    after_frame = integer(body, 'after_frame')
    lost_frames = integer(body, 'lost_frames', 1,999)
    detail = text(body, 'detail')
    reel = usable(conn, callmark)
    if not reel['first_frame'] <= after_frame < reel['last_frame']:
        fail('Splice must land inside the physical reel', code='outside_reel')

    row_id = conn.execute(
        'INSERT INTO breaks (callmark, after_frame, lost_frames, detail) VALUES (?, ?, ?, ?)',
        (callmark, after_frame, lost_frames, detail,),
    ).lastrowid
    conn.execute('UPDATE reels SET revision=revision+1 WHERE callmark=?', (callmark,))
    recorded = one(
        conn,
        'SELECT callmark, after_frame, lost_frames, detail FROM breaks WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}

def reels_on_shelf(conn, body, role):
    shelf = text(body, 'shelf')
    result = rows(
        conn,
        "SELECT callmark, film_width, first_frame, last_frame, orientation, revision FROM reels WHERE shelf=? AND condition='available' ORDER BY callmark LIMIT 100",
        (shelf,),
    )
    return {'count': len(result), 'records': result}

def withdraw_reel(conn, body, role):
    callmark = text(body, 'callmark')
    expected_revision = integer(body, 'revision', 1)
    previous = one(
        conn,
        'SELECT * FROM reels WHERE callmark=?',
        (callmark,),
    )
    if previous['condition'] != 'available':
        fail('Current business state does not support this change', code='wrong_state')
    if previous['revision'] != expected_revision:
        fail('A newer business revision is already present', code='stale_revision')

    conn.execute(
        'UPDATE reels SET condition=?, revision=revision+1 WHERE callmark=?',
        ('withdrawn', callmark),
    )

    return dict(one(
        conn,
        'SELECT callmark, condition, revision FROM reels WHERE callmark=?',
        (callmark,),
    ))


def usable(conn, callmark):
    reel = one(conn, 'SELECT * FROM reels WHERE callmark=?',(callmark,), 'Unknown reel callmark')
    if reel['condition'] != 'available':
        fail('Requested film is withdrawn', code='withdrawn_reel')
    return reel


def break_at(conn, callmark, frame):
    return conn.execute(
        'SELECT * FROM breaks WHERE callmark=? AND after_frame<? AND after_frame+lost_frames>=?',
        (callmark, frame, frame),
    ).fetchone()


def verify_span(conn, reel, first, last):
    if first < reel['first_frame'] or last > reel['last_frame'] or first > last:
        fail('Frame span extends beyond the stored reel', code='outside_reel')
    if conn.execute(
        'SELECT 1 FROM breaks WHERE callmark=? AND after_frame<? AND after_frame+lost_frames>=?',
        (reel['callmark'],last,first),
    ).fetchone():
        fail('Frame span crosses a loss at a repair splice', code='lost_frames')
def reel_record(conn, body, role):
    callmark = text(body, 'callmark')
    item = one(
        conn,
        'SELECT callmark, film_width, first_frame, last_frame, orientation, condition, revision FROM reels WHERE callmark=?',
        (callmark,),
        'Unknown reels reference',
    )

    return {
        **dict(item),
        'found': True,
    }

def reel_gaps(conn, body, role):
    callmark = text(body, 'callmark')
    one(
                                 conn,
                                 'SELECT 1 FROM reels WHERE callmark=?',
                                 (callmark,),
                              )

    data = rows(
        conn,
        'SELECT after_frame,lost_frames,detail FROM breaks WHERE callmark=? ORDER BY after_frame LIMIT 100',
        (callmark,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }
