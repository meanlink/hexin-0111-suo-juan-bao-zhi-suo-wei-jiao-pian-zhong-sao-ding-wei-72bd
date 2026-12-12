"""校尺锚点与残差。"""
from hashlib import sha256
from statistics import median
from domain.strip import current
from domain.inputs import fail, integer, number, one, rows, text


def read_marker(conn, body, role):
    strip = text(body, 'strip')
    frame = integer(body, 'frame')
    pixel = integer(body, 'pixel')
    capture, _ = current(conn, strip)
    if not capture['first_frame'] <= frame <= capture['last_frame'] or pixel > capture['pixels']:
        fail('Calibration point does not belong to strip image', code='marker_outside')

    row_id = conn.execute(
        'INSERT INTO markers (strip, frame, pixel) VALUES (?, ?, ?)',
        (strip, frame, pixel,),
    ).lastrowid

    recorded = one(
        conn,
        'SELECT strip, frame, pixel FROM markers WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}

def marker_list(conn, body, role):
    strip = text(body, 'strip')
    result = rows(
        conn,
        'SELECT frame, pixel FROM markers WHERE strip=? ORDER BY frame LIMIT 100',
        (strip,),
    )
    return {'count': len(result), 'records': result}


def measurements(conn, strip):
    return [(row['frame'],row['pixel']) for row in rows(conn,
        'SELECT frame,pixel FROM markers WHERE strip=? ORDER BY frame',(strip,))]


def digest(points):
    return sha256(repr(points).encode()).hexdigest()


def fit_ruler(conn, body, role):
    key = text(body, 'strip')
    limit = number(body, 'max_error', 0.05, 100)
    capture, _ = current(conn, key)
    points = measurements(conn, key)
    if len(points) < 3:
        fail('Read at least three different target corners', code='too_few_markers')
    if len(points) > 60:
        fail('Choose at most sixty calibration corners', code='too_many_markers')
    slopes = [
        (y-other_y)/(x-other_x)
        for i,(x,y) in enumerate(points)
        for other_x,other_y in points[:i]
    ]
    slope = median(slopes)
    intercept = median(y-slope*x for x,y in points)
    residuals = [abs(y-slope*x-intercept) for x,y in points]
    worst = max(residuals)
    if slope * capture['direction'] <= 0 or worst > limit:
        fail('Inspect reversed target or inconsistent marker readings', code='uncalibrated_strip')
    conn.execute("""
        INSERT INTO rulers VALUES (?,?,?,?,?,?,1,?)
        ON CONFLICT(strip) DO UPDATE SET slope=excluded.slope, intercept=excluded.intercept,
            worst=excluded.worst, anchors=excluded.anchors, marker_digest=excluded.marker_digest,
            edition=rulers.edition+1, strip_revision=excluded.strip_revision
        """, (key,slope,intercept,worst,len(points),digest(points),capture['revision']))
    return inspect_ruler(conn, {'strip':key}, role)


def inspect_ruler(conn, body, role):
    key = text(body, 'strip')
    capture, _ = current(conn, key)
    ruler = get_live(conn, capture)
    if ruler is None:
        return {'available': False, 'strip': key, 'reason': 'needs_target_read'}
    return {'available':True, 'strip':key, 'edition':ruler['edition'],
            'anchors':ruler['anchors'], 'worst':ruler['worst'], 'slope':ruler['slope']}


def get_live(conn, capture):
    result = conn.execute('SELECT * FROM rulers WHERE strip=?',(capture['strip'],)).fetchone()
    if result and result['strip_revision'] == capture['revision'] and (
        result['marker_digest'] == digest(measurements(conn,capture['strip']))
    ):
        return result
    return None
def ruler_variants(conn, body, role):
    callmark = text(body, 'callmark')
    one(
                                 conn,
                                 'SELECT 1 FROM reels WHERE callmark=?',
                                 (callmark,),
                              )

    data = rows(
        conn,
        'SELECT r.strip,r.edition,r.worst,r.anchors,s.disposition FROM rulers r JOIN strips s ON s.strip=r.strip WHERE s.callmark=? ORDER BY r.edition DESC,r.strip LIMIT 100',
        (callmark,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }

def ruler_audit(conn, body, role):
    strip = text(body, 'strip')
    item = one(
        conn,
        'SELECT strip, edition, slope, intercept, marker_digest, worst FROM rulers WHERE strip=?',
        (strip,),
        'Unknown rulers reference',
    )

    return {
        **dict(item),
        'found': True,
    }
