"""Basic regression tests for the shared IFC parser helpers."""

from pathlib import Path
import unittest

from ifc_viewer.core.parser import IFC_AVAILABLE, hex_to_rgb, load_ifc_file


class ParserTests(unittest.TestCase):
    def test_hex_to_rgb(self):
        self.assertEqual(hex_to_rgb("#FF0000"), (1.0, 0.0, 0.0))
        self.assertEqual(hex_to_rgb("#0000FF"), (0.0, 0.0, 1.0))

    @unittest.skipUnless(
        IFC_AVAILABLE, "ifcopenshell is required for IFC parsing tests"
    )
    def test_load_sample_ifc(self):
        repo_root = Path(__file__).resolve().parents[1]
        result = load_ifc_file(repo_root / "data" / "Building-Architecture.ifc")
        self.assertIn("stats", result)
        self.assertGreater(result["stats"]["totalElements"], 0)
        self.assertIn("elements", result)


if __name__ == "__main__":
    unittest.main()
