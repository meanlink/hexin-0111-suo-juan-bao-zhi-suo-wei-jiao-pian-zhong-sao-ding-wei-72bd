from tests.base import ScenarioCase


class BusinessTests(ScenarioCase):
    def test_map_shelf(self):
        response = self.call('reels-on-shelf', {'shelf': 'F2'}, role='operator')
        self.assertEqual(response['count'], 1)

    def test_reject_obsolete_reel_width(self):
        self.rejected(400, 'register-reel', {'callmark': 'P', 'film_width': 24, 'shelf': 'F2', 'first_frame': 0, 'last_frame': 10, 'orientation': 1}, role='admin', code='invalid_reel')

    def test_reject_break_outside(self):
        self.rejected(409, 'record-break', {'callmark': 'N17', 'after_frame': 121, 'lost_frames': 2, 'detail': 'tear'}, role='operator', code='outside_reel')

    def test_place_break(self):
        response = self.call('record-break', {'callmark': 'N17', 'after_frame': 80, 'lost_frames': 2, 'detail': 'tear'}, role='operator')
        self.assertEqual(response['after_frame'], 80)

    def test_reject_stale_withdrawal(self):
        self.rejected(409, 'withdraw-reel', {'callmark': 'N17', 'revision': 2}, role='admin', code='stale_revision')

    def test_withdraw_reel(self):
        response = self.call('withdraw-reel', {'callmark': 'N17', 'revision': 1}, role='admin')
        self.assertEqual(response['condition'], 'withdrawn')

    def test_reject_gap_outside_without_changing_reel(self):
        start = self.call('reel-record', {'callmark': 'N17'}, 'viewer')

        self.assertEqual(start['revision'], 1)
        self.rejected(409, 'record-break', {'callmark': 'N17', 'after_frame': 121, 'lost_frames': 2, 'detail': 'tear'}, role='operator', code='outside_reel')
        end = self.call('reel-record', {'callmark': 'N17'}, 'viewer')
        self.assertEqual(start, end)

    def test_gap_catalog_tracks_splice(self):
        response = self.call('record-break', {'callmark': 'N17', 'after_frame': 80, 'lost_frames': 2, 'detail': 'tear'}, role='operator')

        response = self.call('reel-gaps', {'callmark': 'N17'}, role='viewer')
        self.assertEqual(response['count'], 1)
        response = self.call('reel-record', {'callmark': 'N17'}, role='viewer')
        self.assertEqual(response['revision'], 2)
