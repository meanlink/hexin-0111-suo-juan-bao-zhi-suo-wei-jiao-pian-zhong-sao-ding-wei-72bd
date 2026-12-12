"""Provide a fresh seeded database for every unit test."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from app import seed
from runtime.dispatch import invoke
from runtime.errors import BusinessError


class ScenarioCase(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "test.sqlite3"
        seed(self.db)

    def call(self, command, body=None, role="operator", key=None):
        return invoke(command, body or {}, role, self.db, key)

    def rejected(self, status, command, body, role="operator", code=None):
        with self.assertRaises(BusinessError) as response:
            self.call(command, body, role)
        self.assertEqual(response.exception.status, status)
        if code is not None:
            self.assertEqual(response.exception.code, code)
