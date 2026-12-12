"""开班抽检：每班取满一百张，至多三卷，每卷连续帧，结果可复现且不随撤架补位。"""
from hashlib import sha256
from threading import Barrier, Thread
from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory

from app import seed
from runtime.dispatch import invoke
from runtime.storage import transaction

REELS = [('R-A', 40), ('R-B', 60), ('R-C', 40), ('R-D', 60)]


def build(path, reels=REELS, station='table-03'):
    """Seed four reels with one issued ticket per frame, all at one station."""
    seed(path)
    with transaction(path) as conn:
        request = 0
        for callmark, size in reels:
            conn.execute(
                "INSERT INTO reels(callmark,film_width,shelf,first_frame,last_frame,orientation) "
                "VALUES(?,35,'F1',1,?,1)", (callmark, size),
            )
            strip = 'S-' + callmark
            conn.execute(
                "INSERT INTO strips(strip,callmark,first_frame,last_frame,pixels,dpi,run,direction) "
                "VALUES(?,?,1,?,?,1200,'AM',1)", (strip, callmark, size, 100 * size),
            )
            points = [(1, 0), (size // 2, (size // 2 - 1) * 100), (size, (size - 1) * 100)]
            for frame, pixel in points:
                conn.execute("INSERT INTO markers(strip,frame,pixel) VALUES(?,?,?)", (strip, frame, pixel))
            conn.execute(
                "INSERT INTO rulers VALUES(?,100.0,-100.0,0.0,3,?,1,1)",
                (strip, sha256(repr(points).encode()).hexdigest()),
            )
            for frame in range(1, size + 1):
                request += 1
                pixel = round(-100.0 + 100.0 * frame)
                conn.execute(
                    "INSERT INTO imprints(issue,page,callmark,frame,caption) VALUES(?,?,?,?,'page')",
                    (callmark, frame, callmark, frame),
                )
                conn.execute(
                    "INSERT INTO locates(request,issue,page,strip,strip_revision,reel_revision,"
                    "ruler_edition,pixel,status) VALUES(?,?,?,?,1,1,1,?,'verified')",
                    (request, callmark, frame, strip, pixel),
                )
                job = f'J{request:04d}'
                conn.execute(
                    "INSERT INTO rescan_tickets(job,request,scanner,state,revision) "
                    "VALUES(?,?,?,'issued',1)", (job, request, station),
                )
                conn.execute(
                    "INSERT INTO rescan_results VALUES(?,1,1,?,?)", (job, pixel, station),
                )


class ShiftCase(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'shift.sqlite3'

    def batch(self, shift, station='table-03'):
        return invoke('station-instructions', {'station': station, 'shift': shift}, 'operator', self.db)


class SamplingTests(ShiftCase):
    def test_two_reels_exactly_fill_a_shift(self):
        build(self.db, reels=[('R-A', 40), ('R-B', 60)])
        response = self.batch('s1')
        self.assertEqual(response['selected_count'], 100)
        self.assertEqual({record['callmark'] for record in response['records']}, {'R-A', 'R-B'})

    def test_each_ticket_is_drawn_half_the_time(self):
        build(self.db)
        counts = {}
        shifts = 400
        for number in range(shifts):
            for job in self.batch(f's{number}')['selected']:
                counts[job] = counts.get(job, 0) + 1
        self.assertEqual(len(counts), 200)
        rates = [count / shifts for count in counts.values()]
        self.assertGreater(min(rates), 0.4)
        self.assertLess(max(rates), 0.6)

    def test_draw_is_three_unbroken_frame_runs(self):
        build(self.db)
        for number in range(50):
            response = self.batch(f's{number}')
            self.assertEqual(response['count'], 100)
            runs = {}
            for record in response['records']:
                runs.setdefault(record['callmark'], []).append(record['frame'])
            self.assertLessEqual(len(runs), 3)
            for frames in runs.values():
                frames.sort()
                self.assertEqual(frames, list(range(frames[0], frames[0] + len(frames))))

    def test_late_sorted_reels_are_not_excluded(self):
        # The two reels whose job numbers sort last must be drawn like any other.
        build(self.db)
        drawn = set()
        for number in range(200):
            drawn.update(record['callmark'] for record in self.batch(f's{number}')['records'])
        self.assertEqual(drawn, {callmark for callmark, _ in REELS})


class StabilityTests(ShiftCase):
    def test_retry_keeps_the_same_jobs(self):
        build(self.db)
        first = self.batch('s1')
        for _ in range(3):
            self.assertEqual(self.batch('s1')['selected'], first['selected'])

    def test_station_and_shift_are_independent(self):
        build(self.db)
        first = self.batch('s1')
        second = self.batch('s2')
        self.assertNotEqual(first['selected'], second['selected'])

    def test_concurrent_submissions_share_one_batch(self):
        build(self.db)
        outcomes = {}
        barrier = Barrier(2)

        def submit(name):
            barrier.wait()
            outcomes[name] = self.batch('s1')

        threads = [Thread(target=submit, args=(name,)) for name in ('a', 'b')]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(outcomes['a']['selected'], outcomes['b']['selected'])
        self.assertEqual(len(outcomes['a']['selected']), 100)

    def test_withdrawn_reel_stops_without_backfill(self):
        build(self.db)
        opened = self.batch('s1')
        victim = next(record['callmark'] for record in opened['records'])
        invoke('withdraw-reel', {'callmark': victim, 'revision': 1}, 'admin', self.db)

        response = self.batch('s1')
        self.assertEqual(response['selected'], opened['selected'])
        remaining = [record for record in response['records'] if record['callmark'] == victim]
        self.assertEqual(remaining, [])
        kept = len([record for record in opened['records'] if record['callmark'] != victim])
        self.assertEqual(response['count'], kept)
        self.assertLess(response['count'], 100)

    def test_handover_reconciles_every_original_job(self):
        build(self.db)
        opened = self.batch('s1')
        victim = next(record['callmark'] for record in opened['records'])
        invoke('withdraw-reel', {'callmark': victim, 'revision': 1}, 'admin', self.db)

        handover = invoke('station-instructions', {'station': 'table-03', 'shift': 's1'}, 'viewer', self.db)
        self.assertEqual(handover['selected'], opened['selected'])
        for job in handover['selected']:
            self.assertEqual(invoke('rescan-record', {'job': job}, 'viewer', self.db)['job'], job)
