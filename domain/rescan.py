"""重扫签派与存量复检。"""
from hashlib import sha256
from random import Random

from domain.locator import resolve
from runtime.errors import BusinessError
from domain.inputs import fail, integer, one, optional_text, rows, text

# 开班抽检：每班 100 张，抽检台最多三卷，每卷抽中的帧须连成一段。
BATCH_LIMIT = 100
MAX_REELS = 3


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
    shift = optional_text(body, 'shift', 'day')
    open_batch(conn, station, shift)
    return batch_instructions(conn, station, shift)


def batch_instructions(conn, station, shift):
    batch = one(
        conn,
        'SELECT * FROM shift_batches WHERE station=? AND shift=?',
        (station, shift),
    )
    selected = rows(
        conn,
        'SELECT job, position, callmark, frame FROM shift_batch_jobs '
        'WHERE station=? AND shift=? ORDER BY position',
        (station, shift),
    )
    live = rows(
        conn,
        "SELECT b.job, r.pixel, r.ruler_edition, r.reel_revision, b.callmark, b.frame, b.position "
        "FROM shift_batch_jobs b "
        "JOIN rescan_tickets t ON t.job=b.job "
        "JOIN rescan_results r ON r.job=b.job "
        "JOIN reels re ON re.callmark=b.callmark "
        "WHERE b.station=? AND b.shift=? AND t.state='issued' AND re.condition='available' "
        "ORDER BY b.position",
        (station, shift),
    )
    return {
        'station': station,
        'shift': shift,
        'selected': [item['job'] for item in selected],
        'selected_count': len(selected),
        'records': live,
        'count': len(live),
        'truncated': len(live) == BATCH_LIMIT,
        'created_at': batch['created_at'],
    }


def open_batch(conn, station, shift):
    """Return the stable spot-check batch for one station and shift, creating it once."""
    batch = conn.execute(
        'SELECT * FROM shift_batches WHERE station=? AND shift=?',
        (station, shift),
    ).fetchone()
    if batch is not None:
        return batch
    pool = valid_pool(conn, station)
    chosen = sample_tickets(pool, station, shift)
    conn.execute(
        'INSERT OR IGNORE INTO shift_batches(station, shift, seed, ticket_total, selected) VALUES (?, ?, ?, ?, ?)',
        (station, shift, batch_seed(station, shift), len(pool), len(chosen)),
    )
    conn.executemany(
        'INSERT OR IGNORE INTO shift_batch_jobs(station, shift, position, job, callmark, frame) '
        'VALUES (?, ?, ?, ?, ?, ?)',
        [
            (station, shift, position, ticket['job'], ticket['callmark'], ticket['frame'])
            for position, ticket in enumerate(chosen)
        ],
    )
    return one(
        conn,
        'SELECT * FROM shift_batches WHERE station=? AND shift=?',
        (station, shift),
    )


def valid_pool(conn, station):
    """Issued tickets at one station whose reel is still on the shelf.

    ``reconcile-rescans`` owns calibration staleness; a spot-check batch only considers
    tickets that were issued and whose film has not been withdrawn before the shift opens.
    """
    return rows(
        conn,
        "SELECT t.job, t.request, l.issue, l.page, i.callmark, i.frame "
        "FROM rescan_results r "
        "JOIN rescan_tickets t ON t.job=r.job "
        "JOIN locates l ON l.request=t.request "
        "JOIN imprints i ON i.issue=l.issue AND i.page=l.page "
        "JOIN reels re ON re.callmark=i.callmark "
        "WHERE r.station=? AND t.state='issued' AND re.condition='available' "
        "ORDER BY i.callmark, i.frame, t.job",
        (station,),
    )


def batch_seed(station, shift):
    return sha256(f"shift\x00{station}\x00{shift}".encode()).hexdigest()


def sample_tickets(pool, station, shift):
    """Draw one shift's worth of tickets with a per-reel contiguous frame run.

    A cyclic window of ``BATCH_LIMIT`` tickets over a random rotation keeps the draw
    unbiased: when two shifts' worth are on offer every ticket lands in the window with
    probability one half, including tickets on reels whose job numbers sort last.  The
    window is validated so it touches at most three reels and selects consecutive frames
    from each, which is what keeps the refocus cost bounded.
    """
    if len(pool) <= BATCH_LIMIT:
        return sorted(pool, key=ticket_order)

    groups = {}
    for ticket in sorted(pool, key=ticket_order):
        groups.setdefault(ticket['callmark'], []).append(ticket)
    flat, position = [], {}
    for callmark in sorted(groups):
        for offset, ticket in enumerate(groups[callmark]):
            position[ticket['job']] = (callmark, offset, len(groups[callmark]))
            flat.append(ticket)

    rng = Random(int(batch_seed(station, shift)[:16], 16))
    total = len(flat)
    start = rng.randrange(total)
    for attempt in range(min(total, 256)):
        candidate = (start + attempt * 7919) % total
        picked = [flat[(candidate + step) % total] for step in range(BATCH_LIMIT)]
        if window_fits(picked, position, groups):
            return sorted(picked, key=ticket_order)
    return sorted(fallback_selection(groups, BATCH_LIMIT, rng), key=ticket_order)


def ticket_order(ticket):
    return (ticket['callmark'], ticket['frame'], ticket['job'])


def window_fits(picked, position, groups):
    """True when the window spans at most three reels, each as one consecutive frame run."""
    spans = {}
    for ticket in picked:
        callmark, offset, _ = position[ticket['job']]
        spans.setdefault(callmark, []).append(offset)
    if len(spans) > MAX_REELS:
        return False
    for callmark, offsets in spans.items():
        offsets.sort()
        if offsets != list(range(offsets[0], offsets[0] + len(offsets))):
            return False
        frames = [groups[callmark][index]['frame'] for index in offsets]
        if any(later != earlier + 1 for earlier, later in zip(frames, frames[1:])):
            return False
    return True


def fallback_selection(groups, size, rng):
    """Choose at most three reels and one contiguous run per reel when no window fits."""
    runs = {}
    for callmark, tickets in groups.items():
        current = [tickets[0]]
        for earlier, later in zip(tickets, tickets[1:]):
            if later['frame'] == earlier['frame'] + 1:
                current.append(later)
            else:
                runs.setdefault(callmark, []).append(current)
                current = [later]
        runs.setdefault(callmark, []).append(current)
    capacity = {callmark: max(len(run) for run in parts) for callmark, parts in runs.items()}

    reels = list(groups)
    rng.shuffle(reels)
    chosen, total = [], 0
    for callmark in reels:
        if total >= size or len(chosen) == MAX_REELS:
            break
        chosen.append(callmark)
        total += capacity[callmark]
    if total < size:
        chosen = sorted(capacity, key=lambda callmark: (-capacity[callmark], callmark))[:MAX_REELS]
        total = sum(capacity[callmark] for callmark in chosen)

    wanted = {callmark: 0 for callmark in chosen}
    remaining = min(size, total)
    while remaining:
        open_reels = [callmark for callmark in chosen if wanted[callmark] < capacity[callmark]]
        callmark = open_reels[rng.randrange(len(open_reels))]
        wanted[callmark] += 1
        remaining -= 1

    picked = []
    for callmark in chosen:
        length = wanted[callmark]
        if not length:
            continue
        parts = [run for run in runs[callmark] if len(run) >= length]
        run = parts[rng.randrange(len(parts))]
        offset = rng.randrange(len(run) - length + 1)
        picked.extend(run[offset:offset + length])
    return picked
