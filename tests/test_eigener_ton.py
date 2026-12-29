import tempfile
import unittest
from pathlib import Path

from vdmail import todespost


class EigenerTon(unittest.TestCase):
    def test_eigene_datei_zaehlt_nur_solange_sie_da_ist(self):
        with tempfile.TemporaryDirectory() as d:
            eigener = Path(d) / "post.mp3"
            eigener.write_bytes(b"x")
            self.assertEqual(todespost.ton_datei(str(eigener)), eigener)
            eigener.unlink()
            self.assertEqual(todespost.ton_datei(str(eigener)), todespost.TON)
        self.assertEqual(todespost.ton_datei(""), todespost.TON)


if __name__ == "__main__":
    unittest.main()
