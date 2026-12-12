from tests.base import ScenarioCase


class BusinessTests(ScenarioCase):
    def test_enumerate_strips(self):
        response = self.call('strip-history', {'callmark': 'N17'}, role='operator')
        self.assertEqual(response['count'], 2)

    def test_reject_mixed_orientation(self):
        self.rejected(409, 'capture-strip', {'strip': 'MIX', 'callmark': 'N17', 'first_frame': 1, 'last_frame': 20, 'pixels': 1024, 'dpi': 600, 'run': 'PM', 'direction': 1}, role='operator', code='reversed_strip')

    def test_reject_zero_length(self):
        self.rejected(400, 'capture-strip', {'strip': 'ZERO', 'callmark': 'N17', 'first_frame': 20, 'last_frame': 20, 'pixels': 1024, 'dpi': 600, 'run': 'NEW', 'direction': 1}, role='operator', code='invalid_strip')

    def test_reject_outside_strip(self):
        self.rejected(409, 'capture-strip', {'strip': 'OUT', 'callmark': 'N17', 'first_frame': 20, 'last_frame': 130, 'pixels': 1024, 'dpi': 600, 'run': 'NEW', 'direction': 1}, role='operator', code='outside_reel')

    def test_reject_second_rejection(self):
        self.rejected(409, 'reject-strip', {'strip': 'FINE', 'revision': 3}, role='admin', code='stale_revision')

    def test_reject_scanner_intake(self):
        response = self.call('reject-strip', {'strip': 'FINE', 'revision': 1}, role='admin')
        self.assertEqual(response['disposition'], 'rejected')

    def test_reject_mixed_orientation_keeps_run_unchanged(self):
        start = self.call('strips-by-pass', {'callmark': 'N17', 'run': 'PM'}, 'viewer')

        self.assertEqual(start['count'], 1)
        self.rejected(409, 'capture-strip', {'strip': 'MIX', 'callmark': 'N17', 'first_frame': 1, 'last_frame': 20, 'pixels': 1024, 'dpi': 600, 'run': 'PM', 'direction': 1}, role='operator', code='reversed_strip')
        end = self.call('strips-by-pass', {'callmark': 'N17', 'run': 'PM'}, 'viewer')
        self.assertEqual(start, end)
