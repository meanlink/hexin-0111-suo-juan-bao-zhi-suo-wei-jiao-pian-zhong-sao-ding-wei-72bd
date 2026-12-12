"""业务命令和角色边界。"""
from domain import reels, strip, ruler, locator, rescan

OPERATIONS = {
    'register-reel': (reels.register_reel, ('admin',)),
    'record-break': (reels.record_break, ('operator', 'admin')),
    'reels-on-shelf': (reels.reels_on_shelf, ('viewer', 'operator', 'admin')),
    'withdraw-reel': (reels.withdraw_reel, ('admin',)),
    'reel-record': (reels.reel_record, ('viewer', 'operator', 'admin')),
    'reel-gaps': (reels.reel_gaps, ('viewer', 'operator', 'admin')),
    'capture-strip': (strip.capture_strip, ('operator', 'admin')),
    'strip-history': (strip.strip_history, ('viewer', 'operator', 'admin')),
    'reject-strip': (strip.reject_strip, ('admin',)),
    'strip-record': (strip.strip_record, ('viewer', 'operator', 'admin')),
    'strips-by-pass': (strip.strips_by_pass, ('viewer', 'operator', 'admin')),
    'read-marker': (ruler.read_marker, ('operator', 'admin')),
    'marker-list': (ruler.marker_list, ('viewer', 'operator', 'admin')),
    'fit-ruler': (ruler.fit_ruler, ('admin',)),
    'inspect-ruler': (ruler.inspect_ruler, ('viewer', 'operator', 'admin')),
    'ruler-variants': (ruler.ruler_variants, ('operator', 'admin')),
    'ruler-audit': (ruler.ruler_audit, ('operator', 'admin')),
    'catalog-page': (locator.catalog_page, ('operator', 'admin')),
    'issue-pages': (locator.issue_pages, ('viewer', 'operator', 'admin')),
    'locate-log': (locator.locate_log, ('operator', 'admin')),
    'locate-page': (locator.locate_page, ('viewer', 'operator', 'admin')),
    'caption-lookup': (locator.caption_lookup, ('viewer', 'operator', 'admin')),
    'inspect-locate': (locator.inspect_locate, ('viewer', 'operator', 'admin')),
    'plan-rescan': (rescan.plan_rescan, ('operator', 'admin')),
    'rescan-queue': (rescan.rescan_queue, ('viewer', 'operator', 'admin')),
    'issue-rescan': (rescan.issue_rescan, ('admin',)),
    'reconcile-rescans': (rescan.reconcile_rescans, ('admin',)),
    'rescan-record': (rescan.rescan_record, ('viewer', 'operator', 'admin')),
    'station-instructions': (rescan.station_instructions, ('viewer', 'operator', 'admin')),
}

# Business decisions must be recomputed against current revisions and controls.
NO_REPLAY = frozenset(OPERATIONS)


def worker_once(conn):
    rescan.expire(conn)
