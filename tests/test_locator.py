from tests.base import ScenarioCase


class BusinessTests(ScenarioCase):
    def test_list_issue_pages(self):
        response = self.call('issue-pages', {'issue': 'News-1951-09'}, role='operator')
        self.assertEqual(response['count'], 3)

    def test_locate_calibrated_pixel(self):
        result = self.call('locate-page', {'issue':'News-1951-09','page':1})
        self.assertEqual((result['status'],result['strip'],result['pixel']),('verified','FINE',750))

    def test_degrade_unread_ruler(self):
        response = self.call('locate-page', {'issue': 'News-1951-09', 'page': 2}, role='operator')
        self.assertEqual(response['reason'], 'uncalibrated')

    def test_degrade_unscanned_frame(self):
        response = self.call('locate-page', {'issue': 'News-1951-09', 'page': 3}, role='operator')
        self.assertEqual(response['reason'], 'not_scanned')

    def test_reject_unindexed_issue(self):
        self.rejected(404, 'locate-page', {'issue': 'Missing', 'page': 1}, role='operator', code='missing_record')

    def test_degrade_after_repair_splice(self):
        response = self.call('record-break', {'callmark': 'N17', 'after_frame': 49, 'lost_frames': 3, 'detail': 'repair'}, role='operator')

        response = self.call('locate-page', {'issue': 'News-1951-09', 'page': 1}, role='viewer')
        self.assertEqual(response['reason'], 'splice_loss')

    def test_query_page_caption(self):
        response = self.call('caption-lookup', {'callmark': 'N17', 'phrase': 'weather'}, role='viewer')
        self.assertEqual(response['count'], 1)

    def test_retrieve_request_coordinate_and_editions(self):
        response = self.call('locate-page', {'issue': 'News-1951-09', 'page': 1}, role='viewer')

        response = self.call('inspect-locate', {'request': 1}, role='viewer')
        self.assertEqual(response['ruler_edition'], 1)
        self.assertEqual(response['reel_revision'], 1)
        self.assertEqual(response['pixel'], 750)
