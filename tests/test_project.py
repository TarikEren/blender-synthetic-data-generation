"""
Tests for the packages and the config. They don't need Blender.

Run from the project root with: python -m unittest discover tests
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import config
from utils import package_utils


class PackageTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.requirements = Path(temp_dir.name) / "packages.txt"
        self.requirements.write_text("json\nmissing-package\n")
        quiet = mock.patch.object(package_utils.logger, "disabled", True)
        quiet.start()
        self.addCleanup(quiet.stop)

        self.installed = {"json"}
        check = mock.patch.object(package_utils, "check_package", lambda name: name in self.installed)
        check.start()
        self.addCleanup(check.stop)

        # Another numpy than the one Blender is built for would break it
        version = mock.patch.object(package_utils.importlib.metadata, "version", return_value="1.2.3")
        version.start()
        self.addCleanup(version.stop)

    def ensure(self):
        return package_utils.ensure_packages(requirements_file=str(self.requirements))

    def test_missing_package_is_installed(self):
        def pip(command):
            self.assertEqual(command, [sys.executable, "-m", "pip", "install", "missing-package", "numpy==1.2.3"])
            self.installed.add("missing-package")

        with mock.patch.object(subprocess, "check_call", side_effect=pip) as check_call:
            self.assertIsNone(self.ensure())
            self.assertIsNone(self.ensure())
        self.assertEqual(check_call.call_count, 1)

    def test_failed_install_is_explained(self):
        for effect in (subprocess.CalledProcessError(1, "pip"), None):     # None: pip works, the import doesn't
            with self.subTest(effect), mock.patch.object(subprocess, "check_call", side_effect=effect):
                self.assertIn("-m pip install missing-package", self.ensure())

    def test_blender_is_not_started_as_python(self):
        for executable in ("/usr/bin/blender", "", None):
            with self.subTest(executable), mock.patch.object(sys, "executable", executable), \
                    mock.patch.object(subprocess, "check_call") as check_call:
                self.assertIn("missing-package", self.ensure())
                check_call.assert_not_called()

    def test_opencv_is_checked_by_its_module_name(self):
        self.assertIn("opencv-python-headless", package_utils.read_package_requirements(str(ROOT / "packages.txt")))
        self.assertEqual(package_utils.MODULE_NAMES["opencv-python-headless"], "cv2")


class ConfigTest(unittest.TestCase):
    def test_all_settings_are_used(self):
        source = "\n".join(path.read_text(encoding="utf-8")
                           for path in [ROOT / "main.py", *(ROOT / "utils").glob("*.py")])

        def check(settings, name):
            for key, value in settings.items():
                path = f"{name}[{key!r}]"
                # The styles and the paths are also used by looping over them
                if name not in ("config['light']['styles']", "config['paths']"):
                    self.assertTrue(re.search(rf"""\[["']{key}["']\]""", source), f"{path} has no effect")
                if isinstance(value, dict):
                    check(value, path)
                elif isinstance(value, list) and value and isinstance(value[0], dict):
                    for item in value:
                        check(item, path)

        check(config, "config")


if __name__ == "__main__":
    unittest.main()
