from tests.base import ScenarioCase


class BusinessTests(ScenarioCase):
    def test_inspect_scanner_idle(self):
        response = self.call('rescan-queue', {'scanner': 'table-03'}, role='operator')
        self.assertEqual(response['count'], 0)

    def test_reject_missing_locate(self):
        self.rejected(404, 'plan-rescan', {'job': 'J1', 'request': 556, 'scanner': 'table-03'}, role='operator', code='missing_record')

    def test_reject_rough_pixel(self):
        response = self.call('locate-page', {'issue': 'News-1951-09', 'page': 2}, role='viewer')

        self.rejected(409, 'plan-rescan', {'job': 'J1', 'request': 1, 'scanner': 'table-03'}, role='operator', code='unverified_request')

    def test_issue_binds_ruler(self):
        response = self.call('locate-page', {'issue': 'News-1951-09', 'page': 1}, role='viewer')

        response = self.call('plan-rescan', {'job': 'J1', 'request': 1, 'scanner': 'table-03'}, role='operator')

        response = self.call('issue-rescan', {'job': 'J1', 'revision': 1}, role='admin')
        self.assertEqual(response['state'], 'issued')

    def test_stale_job_after_calibration_edit(self):
        response = self.call('locate-page', {'issue': 'News-1951-09', 'page': 1}, role='viewer')

        response = self.call('plan-rescan', {'job': 'J1', 'request': 1, 'scanner': 'table-03'}, role='operator')

        response = self.call('read-marker', {'strip': 'FINE', 'frame': 45, 'pixel': 625}, role='operator')

        response = self.call('reconcile-rescans', {}, role='admin')
        self.assertEqual(response['stale'], ['J1'])

    def test_reject_unauthorized_queue(self):
        self.rejected(403, 'reconcile-rescans', {}, role='viewer', code='forbidden')

    def test_degrade_station_instructions_after_ruler_revision(self):
        response = self.call('locate-page', {'issue': 'News-1951-09', 'page': 1}, role='viewer')

        response = self.call('plan-rescan', {'job': 'J1', 'request': 1, 'scanner': 'table-03'}, role='operator')

        response = self.call('issue-rescan', {'job': 'J1', 'revision': 1}, role='admin')
        self.assertEqual(response['state'], 'issued')
        response = self.call('station-instructions', {'station': 'table-03'}, role='viewer')
        self.assertEqual(response['count'], 1)
        response = self.call('fit-ruler', {'strip': 'FINE', 'max_error': 2}, role='admin')
        self.assertEqual(response['edition'], 2)
        response = self.call('reconcile-rescans', {}, role='admin')
        self.assertEqual(response['stale'], ['J1'])
        response = self.call('station-instructions', {'station': 'table-03'}, role='viewer')
        self.assertEqual(response['count'], 0)
        response = self.call('rescan-record', {'job': 'J1'}, role='viewer')
        self.assertEqual(response['state'], 'stale')
        self.assertEqual(response['revision'], 3)
