from tests.base import ScenarioCase


class BusinessTests(ScenarioCase):
    def test_inspect_installed_calibration(self):
        response = self.call('inspect-ruler', {'strip': 'FINE'}, role='operator')
        self.assertEqual(response['available'], True)
        self.assertEqual(response['anchors'], 3)
        self.assertEqual(response['worst'], 0.0)

    def test_reject_unread_calibration(self):
        self.rejected(409, 'fit-ruler', {'strip': 'OLD', 'max_error': 2}, role='admin', code='too_few_markers')

    def test_reject_marker_outside(self):
        self.rejected(409, 'read-marker', {'strip': 'FINE', 'frame': 130, 'pixel': 300}, role='operator', code='marker_outside')

    def test_stale_calibration_replaced_corner(self):
        response = self.call('read-marker', {'strip': 'FINE', 'frame': 45, 'pixel': 625}, role='operator')

        response = self.call('inspect-ruler', {'strip': 'FINE'}, role='viewer')
        self.assertEqual(response['available'], False)

    def test_reject_outlying_corner(self):
        response = self.call('read-marker', {'strip': 'FINE', 'frame': 45, 'pixel': 815}, role='operator')

        self.rejected(409, 'fit-ruler', {'strip': 'FINE', 'max_error': 3}, role='admin', code='uncalibrated_strip')

    def test_refit_increments_version(self):
        response = self.call('fit-ruler', {'strip': 'FINE', 'max_error': 2}, role='admin')
        self.assertEqual(response['edition'], 2)

    def test_reject_second_reference_corner_keeps_certificate(self):
        start = self.call('ruler-audit', {'strip': 'FINE'}, 'operator')

        self.assertEqual(start['edition'], 1)
        self.rejected(409, 'read-marker', {'strip': 'FINE', 'frame': 32, 'pixel': 500}, role='operator', code='constraint')
        end = self.call('ruler-audit', {'strip': 'FINE'}, 'operator')
        self.assertEqual(start, end)

    def test_audit_reports_calibration_coverage(self):
        response = self.call('ruler-variants', {'callmark': 'N17'}, role='operator')
        self.assertEqual(response['count'], 1)
