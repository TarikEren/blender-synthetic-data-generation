"""
Tests for the dataset utilities. They don't need Blender.

Run from the project root with: python -m unittest discover tests
"""
import importlib
import os
import random
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent

# Load dataset_utils without running utils/__init__.py, which imports bpy
package = types.ModuleType("utils")
package.__path__ = [str(ROOT / "utils")]
stubs = {"utils": package}
try:
    import tqdm
except ImportError:
    stubs["tqdm"] = types.SimpleNamespace(tqdm=lambda items, **kwargs: items)
with mock.patch.dict(sys.modules, stubs):
    dataset_utils = importlib.import_module("utils.dataset_utils")

try:
    import yaml
except ImportError:
    yaml = None

CLASSES = ["tank", "no", "1", "it's: \"odd\" # ğ"]


class DatasetTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = Path(temp_dir.name)
        self.images = self.root / "images"
        self.labels = self.root / "labels"
        self.dataset = self.root / "dataset"
        self.images.mkdir()
        self.labels.mkdir()

    def generate(self, start, end):
        for i in range(start, end):
            (self.images / f"image_{i:06d}.png").write_text(f"image {i}")
            (self.labels / f"image_{i:06d}.txt").write_text(f"{i % len(CLASSES)} 0.5 0.5 0.1 0.1\n")

    def build(self):
        return dataset_utils.build_dataset(0.8, 0.1, 0.1, self.images, self.labels, CLASSES, self.dataset)

    def contents(self):
        return {str(p.relative_to(self.dataset)): p.read_bytes() for p in self.dataset.rglob("*") if p.is_file()}

    def assert_rejected(self, message):
        """The build must fail and leave the current dataset as it was."""
        before = self.contents()
        with self.assertRaisesRegex(ValueError, message):
            self.build()
        self.assertEqual(self.contents(), before)

    @unittest.skipIf(yaml is None, "PyYAML is not installed")
    def test_yaml_names_and_paths(self):
        self.generate(0, 20)
        self.build()
        moved = self.root / "elsewhere" / "moved"
        moved.parent.mkdir()
        shutil.move(self.dataset, moved)

        data = yaml.safe_load((moved / "data.yaml").read_text(encoding="utf-8"))
        self.assertEqual(data["names"], dict(enumerate(CLASSES)))
        self.assertNotIn("path", data)
        for split in ("train", "val", "test"):
            self.assertTrue(any((moved / data[split]).iterdir()))

    def test_growing_dataset_does_not_leak(self):
        self.generate(0, 100)
        self.build()
        self.generate(100, 200)
        self.build()

        names = [p.name for p in self.dataset.glob("images/*/*")]
        self.assertEqual(len(names), 200)
        self.assertEqual(len(set(names)), 200)
        self.assertEqual(len(list(self.dataset.glob("labels/*/*"))), 200)
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["dataset", "images", "labels"])

    def test_split_is_repeatable(self):
        self.generate(0, 50)
        state = random.getstate()
        first = self.build()
        self.assertEqual(random.getstate(), state)

        original_glob = Path.glob

        def reversed_glob(*args, **kwargs):
            return reversed(list(original_glob(*args, **kwargs)))

        with mock.patch.object(Path, "glob", reversed_glob):
            second = self.build()
        self.assertEqual(first, second)

    def test_mismatched_names(self):
        self.generate(0, 20)
        self.build()
        os.rename(self.labels / "image_000003.txt", self.labels / "image_000099.txt")
        # The current dataset holds the old label, so remove it to reach the name check
        shutil.rmtree(self.dataset)
        with self.assertRaisesRegex(ValueError, "without a label: image_000003.*without an image: image_000099"):
            self.build()

    def test_empty_val_split(self):
        self.generate(0, 9)
        with self.assertRaisesRegex(ValueError, "val split would be empty"):
            self.build()
        self.assertFalse(self.dataset.exists())

    def test_failed_copy_keeps_old_dataset(self):
        self.generate(0, 20)
        self.build()
        before = self.contents()
        with mock.patch.object(dataset_utils.shutil, "copy2", side_effect=OSError("disk full")):
            with self.assertRaisesRegex(OSError, "disk full"):
                self.build()
        self.assertEqual(self.contents(), before)

        # The leftover temporary folder must not get in the way
        self.build()
        self.assertFalse((self.root / "dataset.tmp").exists())

    def test_failed_swap_restores_old_dataset(self):
        self.generate(0, 20)
        self.build()
        before = self.contents()
        original_rename = Path.rename

        def rename(path, target):
            if path.name == "dataset.tmp":
                raise OSError("locked")
            return original_rename(path, target)

        with mock.patch.object(Path, "rename", rename):
            with self.assertRaisesRegex(OSError, "locked"):
                self.build()
        self.assertEqual(self.contents(), before)
        self.assertFalse((self.root / "dataset.old").exists())

    def test_unknown_files_are_kept(self):
        self.generate(0, 20)
        self.build()
        for name in ("images/train/photo.jpg", "labels/train/photo.txt", "notes.md", "runs/best.pt"):
            path = self.dataset / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("mine")
            with self.subTest(name):
                self.assert_rejected(path.name)
            path.unlink()

    def test_yolo_cache_is_allowed(self):
        self.generate(0, 20)
        self.build()
        (self.dataset / "labels" / "train.cache").write_text("cache")
        self.build()
        self.assertFalse((self.dataset / "labels" / "train.cache").exists())

    def test_leftover_old_dataset_stops(self):
        self.generate(0, 20)
        self.build()
        (self.root / "dataset.old").mkdir()
        self.assert_rejected("may be the only good copy")
        self.assertTrue((self.root / "dataset.old").exists())

    def test_unknown_class_id(self):
        self.generate(0, 20)
        self.build()
        for class_id in (str(len(CLASSES)), "-1", "tank"):
            (self.labels / "image_000005.txt").write_text(f"{class_id} 0.5 0.5 0.1 0.1\n")
            with self.subTest(class_id):
                self.assert_rejected("class ID")


if __name__ == "__main__":
    unittest.main()
