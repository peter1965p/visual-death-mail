"""Ein Programm aus einem Systempaket (unter /usr) aktualisiert sich nie selbst; das macht pacman."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from vdmail import update  # noqa: E402


class Paketverwaltet(unittest.TestCase):
    def test_unter_usr_aktualisiert_pacman(self):
        with mock.patch.object(update, "ORT", Path("/usr/lib/visual-death-mail")):
            self.assertTrue(update.paketverwaltet())
        with mock.patch.object(update, "ORT", Path("/home/peter/Programme/visual-death-mail")):
            self.assertFalse(update.paketverwaltet())


if __name__ == "__main__":
    unittest.main()
