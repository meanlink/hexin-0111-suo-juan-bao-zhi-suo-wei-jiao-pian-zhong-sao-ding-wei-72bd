"""重扫签派与存量复检。"""
from domain.locator import resolve
from runtime.errors import BusinessError
from domain.inputs import fail, integer, one, rows, text


def plan_rescan(conn, body, role):
    job = text(body, 'job')
    request = integer(body, 'request', 1)
    scanner = text(body, 'scanner')
    locate = one(conn, 'SELECT * FROM locates WHERE request=?',(request,), 'Unknown locate request')
    if locate['status'] != 'verified':
        fail('Rough pixels cannot become scan inputs', code='unverified_request')
    if not still_valid(conn,locate):
        fail('Locate page again before planning a rescan',code='stale_locate')

    row_id = conn.execute(
        'INSERT INTO rescan_tickets (job, request, scanner) VALUES (?, ?, ?)',
        (job, request, scanner,),
    ).lastrowid

    recorded = one(
        conn,
        'SELECT job, request, scanner FROM rescan_tickets WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}

def rescan_queue(conn, body, role):
    scanner = text(body, 'scanner')
    result = rows(
        conn,
        'SELECT job, request, scanner, state, revision, stale_reason FROM rescan_tickets WHERE scanner=? ORDER BY created_at,job LIMIT 100',
        (scanner,),
    )
    return {'count': len(result), 'records': result}

def issue_rescan(conn, body, role):
    job = text(body, 'job')
    expected_revision = integer(body, 'revision', 1)
    previous = one(
        conn,
        'SELECT * FROM rescan_tickets WHERE job=?',
        (job,),
    )
    if previous['state'] != 'planned':
        fail('Current business state does not support this change', code='wrong_state')
    if previous['revision'] != expected_revision:
        fail('A newer business revision is already present', code='stale_revision')
    locate = one(conn, 'SELECT * FROM locates WHERE request=?',(previous['request'],))
    if not still_valid(conn,locate):
        fail('This rescanning ticket references an outdated calibration', code='stale_locate')
    conn.execute(
        'UPDATE rescan_tickets SET state=?, revision=revision+1 WHERE job=?',
        ('issued', job),
    )
    conn.execute(
        'INSERT INTO rescan_results VALUES (?,?,?,?,?)',
        (job,locate['ruler_edition'],locate['reel_revision'],locate['pixel'],previous['scanner']),
    )
    return dict(one(
        conn,
        'SELECT job, state, revision FROM rescan_tickets WHERE job=?',
        (job,),
    ))


def still_valid(conn, locate):
    try:
        now = resolve(conn,locate['issue'],locate['page'])
    except BusinessError:
        return False
    return all(now.get(field) == locate[old] for field,old in (
        ('status','status'),('strip','strip'),('pixel','pixel'),('edition','ruler_edition'),
        ('strip_revision','strip_revision'),('reel_revision','reel_revision'),
    ))


def expire(conn):
    planned = rows(conn,
        "SELECT t.job, l.* FROM rescan_tickets t JOIN locates l ON t.request=l.request "
        "WHERE t.state IN ('planned','issued') ORDER BY t.job")
    stale = []
    for found in planned:
        if still_valid(conn,found):
            continue
        conn.execute(
            "UPDATE rescan_tickets SET state='stale',revision=revision+1,stale_reason='calibration_changed' WHERE job=?",
            (found['job'],),
        )
        stale.append(found['job'])
    return stale


def reconcile_rescans(conn, body, role):
    return {'stale':expire(conn)}
def rescan_record(conn, body, role):
    job = text(body, 'job')
    item = one(
        conn,
        'SELECT job, request, scanner, state, revision, stale_reason FROM rescan_tickets WHERE job=?',
        (job,),
        'Unknown rescan tickets reference',
    )

    return {
        **dict(item),
        'found': True,
    }

def station_instructions(conn, body, role):
    station = text(body, 'station')

    data = rows(
        conn,
        "SELECT r.job,r.pixel,r.ruler_edition,r.reel_revision FROM rescan_results r JOIN rescan_tickets t ON r.job=t.job WHERE r.station=? AND t.state='issued' ORDER BY r.job LIMIT 100",
        (station,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }
