"""两名重扫员同时开班：至少十九班从提交到两人拿齐指令不超过三十毫秒。"""
from statistics import median
from threading import Barrier, Thread
from time import perf_counter

from runtime import storage
from tests.test_shift import ShiftCase, build


class LatencyTests(ShiftCase):
    def test_concurrent_shift_open_stays_under_30ms(self):
        build(self.db)
        # Mirror the serving process, which holds one WAL connection open so request
        # connections never pay to create and remove the log file.
        keeper = storage.keeper(self.db)
        self.addCleanup(keeper.close)
        shifts = 20
        timings = []
        for number in range(shifts):
            barrier = Barrier(2)
            durations = {}

            def submit(name, shift):
                barrier.wait()
                started = perf_counter()
                self.batch(shift)
                durations[name] = perf_counter() - started

            threads = [Thread(target=submit, args=(name, f's{number}')) for name in ('a', 'b')]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            timings.append(max(durations['a'], durations['b']))

        fast = sum(1 for elapsed in timings if elapsed <= 0.030)
        self.assertGreaterEqual(fast, shifts - 1, f'{fast}/{shifts} under 30ms, median {median(timings):.4f}s')
