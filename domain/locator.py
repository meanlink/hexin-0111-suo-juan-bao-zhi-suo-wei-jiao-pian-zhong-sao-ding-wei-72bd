"""版面检索与定位历史。"""
from domain.reels import usable, verify_span, break_at
from domain.strip import candidates, regular_projection
from domain.ruler import get_live
from domain.inputs import integer, one, rows, text


def catalog_page(conn, body, role):
    issue = text(body, 'issue')
    page = integer(body, 'page', 1,500)
    callmark = text(body, 'callmark')
    frame = integer(body, 'frame')
    caption = text(body, 'caption')
    reel = usable(conn, callmark)
    verify_span(conn, reel, frame, frame)

    row_id = conn.execute(
        'INSERT INTO imprints (issue, page, callmark, frame, caption) VALUES (?, ?, ?, ?, ?)',
        (issue, page, callmark, frame, caption,),
    ).lastrowid

    recorded = one(
        conn,
        'SELECT issue, page, callmark, frame, caption FROM imprints WHERE rowid=?',
        (row_id,),
    )
    return {**dict(recorded), 'row_id': row_id}

def issue_pages(conn, body, role):
    issue = text(body, 'issue')
    result = rows(
        conn,
        'SELECT page, callmark, frame, caption FROM imprints WHERE issue=? ORDER BY page LIMIT 100',
        (issue,),
    )
    return {'count': len(result), 'records': result}

def locate_log(conn, body, role):
    issue = text(body, 'issue')
    result = rows(
        conn,
        'SELECT request, strip, ruler_edition, pixel, status FROM locates WHERE issue=? ORDER BY request DESC LIMIT 100',
        (issue,),
    )
    return {'count': len(result), 'records': result}


def resolve(conn, issue, page):
    imprint = one(conn,'SELECT * FROM imprints WHERE issue=? AND page=?',(issue,page),'Page not indexed')
    callmark, frame = imprint['callmark'], imprint['frame']
    reel = usable(conn, callmark)
    if break_at(conn,callmark,frame):
        return {'status':'manual','reason':'splice_loss','strip':None,'pixel':None,'reel_revision':reel['revision']}
    alternatives = candidates(conn, callmark, frame)
    for strip in alternatives:
        ruler = get_live(conn,strip)
        if ruler is None:
            continue
        start = strip['first_frame']; stop = strip['last_frame']
        if not start <= frame <= stop:
            continue
        at = round(ruler['intercept'] + ruler['slope']*frame)
        if 0 <= at <= strip['pixels']:
            return {'status':'verified','pixel':at,'strip':strip['strip'],
                    'edition':ruler['edition'],'strip_revision':strip['revision'],
                    'reel_revision':reel['revision']}
    reason = 'uncalibrated' if alternatives else 'not_scanned'
    match = alternatives[0] if alternatives else None
    return {'status':'manual','reason':reason, 'strip':match['strip'] if match else None,
            'reel_revision':reel['revision'], 'rough_pixel':regular_projection(match,frame) if match else None}


def locate_page(conn, body, role):
    issue = text(body, 'issue')
    page = integer(body, 'page',1,500)
    decision = resolve(conn, issue, page)
    request = conn.execute(
        'INSERT INTO locates(issue,page,strip,strip_revision,reel_revision,ruler_edition,pixel,status) '
        'VALUES (?,?,?,?,?,?,?,?)',
        (issue,page,decision['strip'],decision.get('strip_revision'),decision['reel_revision'],
         decision.get('edition'),decision.get('pixel'),decision['status']),
    ).lastrowid
    return {'issue':issue,'page':page,'request':request,**decision}
def caption_lookup(conn, body, role):
    callmark = text(body, 'callmark')
    phrase = text(body, 'phrase')
    one(
                                 conn,
                                 'SELECT 1 FROM reels WHERE callmark=?',
                                 (callmark,),
                              )

    data = rows(
        conn,
        'SELECT issue,page,caption,frame FROM imprints WHERE callmark=? AND instr(lower(caption),lower(?))>0 ORDER BY issue,page LIMIT 100',
        (callmark, phrase,),
    )
    return {
        'records': data,
        'count': len(data),
        'truncated': len(data) == 100,
    }

def inspect_locate(conn, body, role):
    request = integer(body, 'request')
    item = one(
        conn,
        'SELECT issue, page, strip, ruler_edition, reel_revision, pixel, status FROM locates WHERE request=?',
        (request,),
        'Unknown locates reference',
    )

    return {
        **dict(item),
        'found': True,
    }
