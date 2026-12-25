"""
Tests for the generation run as a whole. They use Blender and render very small images.

Skipped if bpy is not available.
Run from the project root with: python -m unittest discover tests
"""
import logging
import os
import random
import shutil
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import test_placement     # Loads the utils package, or skips this module without bpy

import bpy
from config import config
from utils import image_utils, scene_utils
from utils.exceptions import AssetError, ConfigError, RenderingError, ValidationError

# main opens its log file in the working directory while it is imported
with tempfile.TemporaryDirectory() as log_dir:
    previous_dir = os.getcwd()
    previous_handlers = list(logging.root.handlers)
    os.chdir(log_dir)
    try:
        import main as program
    finally:
        os.chdir(previous_dir)
        for handler in list(logging.root.handlers):
            if handler not in previous_handlers:
                logging.root.removeHandler(handler)
                if isinstance(handler, logging.FileHandler):
                    handler.close()


def file_content(path):
    """The content of a file, without the metadata of PNG images. That includes the current time."""
    data = path.read_bytes()
    if path.suffix != ".png":
        return data
    pixels = b""
    position = 8     # After the signature
    while position < len(data):
        size = int.from_bytes(data[position:position + 4], "big")
        if data[position + 4:position + 8] == b"IDAT":
            pixels += data[position + 8:position + 8 + size]
        position += size + 12     # Size, type and checksum
    return pixels


class GenerationTest(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = Path(temp_dir.name)
        for name in ("images", "labels", "visualisations", "textures"):
            (self.root / name).mkdir()
        for name in ("long", "wide"):
            path = self.root / "models" / name / "model" / "model.obj"
            path.parent.mkdir(parents=True)
            test_placement.write_box(path, test_placement.BOXES[name])

        # The paths in the config are relative to the working directory
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.root)

        self.addCleanup(random.setstate, random.getstate())
        scene = config["scene"]
        for target, values in (
                (scene["resolution"], {"x": 64, "y": 36, "percentage": 100}),
                (scene["cycles"], {"sample_count": 1, "adaptive_min_samples": 1, "use_denoising": False}),
                (scene, {"compute_types": []})):     # The CPU, which every computer has
            patch = mock.patch.dict(target, values)
            patch.start()
            self.addCleanup(patch.stop)
        quiet = mock.patch.object(program.logger, "disabled", True)
        quiet.start()
        self.addCleanup(quiet.stop)

    def add_texture(self):
        image = bpy.data.images.new("Test_Image", 8, 8)
        image.pack()
        material = bpy.data.materials.new("Test_Material")
        material.use_nodes = True
        material.node_tree.nodes.new("ShaderNodeTexImage").image = image
        path = self.root / "textures" / "texture.blend"
        bpy.data.libraries.write(str(path), {material})
        bpy.data.materials.remove(material)
        bpy.data.images.remove(image)
        return str(path)

    def fail_renders(self, *indices):
        """Make the renders of these images fail, or all of them if none are given."""
        render_image = image_utils.render_image

        def render(path):
            if not indices or int(Path(path).stem.split("_")[1]) in indices:
                raise RenderingError("test failure")
            render_image(path)

        patch = mock.patch.object(image_utils, "render_image", render)
        patch.start()
        self.addCleanup(patch.stop)

    def names(self, folder):
        return sorted(path.stem for path in (self.root / folder).iterdir())

    def test_c1_no_textures(self):
        program.main(2, False)
        self.assertEqual(self.names("images"), ["image_000000", "image_000001"])
        self.assertEqual(self.names("labels"), self.names("images"))
        for path in (self.root / "labels").iterdir():
            self.assertTrue(path.read_text().strip(), "no objects in the image")

    def test_c2_no_models(self):
        for path in (self.root / "models").rglob("*.obj"):
            path.unlink()
        with self.assertRaisesRegex(AssetError, "No models found"):
            program.main(1, False)
        self.assertEqual(self.names("images"), [])

    def test_c3_one_failure(self):
        self.fail_renders(3)
        with self.assertRaisesRegex(RenderingError, "1 of 12 images failed: 3"):
            program.main(12, False, split=True)
        self.assertEqual(len(self.names("images")), 11)
        self.assertEqual(self.names("labels"), self.names("images"))
        self.assertEqual(len(list((self.root / "dataset").glob("images/*/*.png"))), 11)

    def test_c3_failed_label_removes_image(self):
        with mock.patch.object(image_utils, "save_yolo_format", side_effect=OSError("disk full")):
            with self.assertRaises(RenderingError):
                program.main(1, False)
        self.assertEqual(self.names("images"), [])
        self.assertEqual(self.names("labels"), [])

    def test_c4_all_fail(self):
        self.fail_renders()
        with self.assertRaisesRegex(RenderingError, "All 10 images failed"):
            program.main(10, False, split=True)
        self.assertEqual(self.names("labels"), [])
        self.assertFalse((self.root / "dataset").exists())

    def test_render_error_is_reported(self):
        scene_utils.clear_scene()
        scene_utils.setup_scene()
        image_utils.create_camera()
        blocked = self.root / "file"
        blocked.write_text("")
        with self.assertRaises(RenderingError):
            image_utils.render_image(str(blocked / "image.png"))

    def test_c5_memory_is_constant(self):
        self.add_texture()

        def blocks():
            return {name: len(value) for name in dir(bpy.data)
                    if isinstance(value := getattr(bpy.data, name), bpy.types.bpy_prop_collection)}

        program.main(1, False)
        first = blocks()
        program.main(4, False)
        self.assertEqual(blocks(), first)

    def test_texture_is_used_on_all_planes(self):
        path = self.add_texture()
        scene_utils.clear_scene()
        planes = scene_utils.create_textured_plane(path)
        self.assertEqual(len(planes), 9)
        self.assertEqual({plane.active_material.name for plane in planes}, {"Test_Material"})
        self.assertEqual(sum(image.name.startswith("Test_Image") for image in bpy.data.images), 1)

    def test_c6_second_run_continues(self):
        program.main(2, False)
        before = {path: path.read_bytes() for path in (self.root / "images").iterdir()}
        # A label without an image also counts as used
        (self.root / "labels" / "image_000004.txt").write_text("")
        program.main(1, False)
        self.assertEqual(self.names("images"), ["image_000000", "image_000001", "image_000005"])
        for path, content in before.items():
            self.assertEqual(path.read_bytes(), content)

    def test_c7_used_number_stops(self):
        used = self.root / "images" / "image_000005.png"
        used.write_text("old")
        with self.assertRaisesRegex(ValidationError, "image_000005"):
            program.main(3, False, starting_filename="image_000003")
        self.assertEqual(self.names("images"), ["image_000005"])
        self.assertEqual(used.read_text(), "old")

        program.main(1, False, starting_filename="image_000003")
        self.assertEqual(self.names("images"), ["image_000003", "image_000005"])

    def test_missing_texture_is_reported_once(self):
        folder = self.root / "models" / "long" / "model"
        model = folder / "model.obj"
        lines = model.read_text().splitlines()
        lines.insert(0, "mtllib model.mtl")
        lines.insert(lines.index("f 1 2 4 3"), "usemtl paint")
        model.write_text("\n".join(lines) + "\n")
        (folder / "model.mtl").write_text("newmtl paint\nKd 1 1 1\nmap_Kd skin.png\n")
        models = [(0, "long", str(model))]

        def warnings():
            image_utils.checked_models.clear()
            with mock.patch.object(image_utils.logger, "warning") as warning:
                for index in range(3):
                    image_utils.generate_image(index, [], models, False, seed=1)
            return [call.args[0] for call in warning.call_args_list if "Missing textures" in call.args[0]]

        messages = warnings()
        self.assertEqual(len(messages), 1)
        self.assertIn(str(model), messages[0])
        self.assertIn("skin.png", messages[0])

        image = bpy.data.images.new("skin", 4, 4)
        image.filepath_raw = str(folder / "skin.png")
        image.file_format = 'PNG'
        image.save()
        bpy.data.images.remove(image)
        self.assertEqual(warnings(), [])

    def test_d1_light_is_even(self):
        # Without a texture or objects, only the light can make a difference
        config["scene"]["cycles"]["sample_count"] = 64
        for style in config["light"]["styles"]:
            for brightness in (0.6, 1.1):
                light = {"styles": {style: config["light"]["styles"][style]},
                         "brightness_range": (brightness, brightness)}
                with self.subTest(style=style, brightness=brightness), mock.patch.dict(config["light"], light):
                    random.seed(test_placement.SEED)
                    scene_utils.clear_scene()
                    scene = scene_utils.setup_scene()
                    image_utils.create_camera()
                    image_utils.setup_lighting(scene)
                    scene_utils.create_textured_plane()
                    path = self.root / "light.png"
                    image_utils.render_image(str(path))
                    image = bpy.data.images.load(str(path))
                    values = list(image.pixels)[::4]     # Red, the light is grey
                    bpy.data.images.remove(image)

                    # The ground reflects 80%. Convert the linear value to sRGB, as in the image
                    expected = 1.055 * (0.8 * brightness) ** (1 / 2.4) - 0.055
                    self.assertAlmostEqual(sum(values) / len(values), expected, delta=0.03)
                    self.assertLess(max(values), 1)
                    rows = [values[i:i + 64] for i in range(0, len(values), 64)]
                    centre = [v for row in rows[12:24] for v in row[22:42]]
                    corners = [v for row in rows[:8] + rows[-8:] for v in row[:12] + row[-12:]]
                    self.assertAlmostEqual(sum(centre) / len(centre), sum(corners) / len(corners), delta=0.02)

    def test_d2_directories_are_created(self):
        shutil.rmtree(self.root / "images")
        shutil.rmtree(self.root / "models")
        with self.assertRaisesRegex(AssetError, "No models found in ./models"):
            program.main(1, False)
        for path in config["paths"].values():
            self.assertTrue(Path(path).is_dir(), path)

    def run_with_seed(self, name, count, seed):
        """Generate images in new folders and return the content of all files."""
        folders = {key: str(self.root / name / key) for key in ("images", "labels")}
        with mock.patch.dict(config["paths"], folders):
            try:
                program.main(count, False, seed=seed)
            except RenderingError:
                pass     # Expected if the test makes a render fail
        return {f"{key}/{path.name}": file_content(path)
                for key, folder in folders.items() for path in Path(folder).iterdir()}

    def test_d4_same_seed_gives_same_images(self):
        self.add_texture()
        first = self.run_with_seed("first", 3, 7)
        self.assertEqual(len(first), 6)
        self.assertEqual(self.run_with_seed("second", 3, 7), first)

        other = self.run_with_seed("other", 3, 8)
        random_seeds = [self.run_with_seed(name, 3, None) for name in ("random_1", "random_2")]
        for files in (other, *random_seeds):
            self.assertNotEqual(files["labels/image_000000.txt"], first["labels/image_000000.txt"])
        self.assertNotEqual(*random_seeds)
        self.assertEqual(len({first[f"labels/image_{i:06d}.txt"] for i in range(3)}), 3)

    def test_d5_failure_does_not_change_other_images(self):
        first = self.run_with_seed("first", 3, 7)
        self.fail_renders(1)
        second = self.run_with_seed("second", 3, 7)
        self.assertEqual(len(second), 4)
        self.assertEqual(second, {name: content for name, content in first.items() if "000001" not in name})

    def test_c8_ratios(self):
        for ratios, valid in (((0.7, 0.2, 0.1), True), ((0.6, 0.3, 0.1), True),
                              ((0.7, 0.2, 0.2), False), ((0.8, 0.1, 0.09), False)):
            values = dict(zip(("train_ratio", "test_ratio", "val_ratio"), ratios))
            with self.subTest(ratios), mock.patch.dict(config["dataset"], values):
                if valid:
                    program.validate_config()
                else:
                    with self.assertRaisesRegex(ConfigError, "sum to 1"):
                        program.validate_config()

    def test_c9_device(self):
        class Preferences:
            """Cycles preferences on a build without METAL, with the given devices."""
            def __init__(self, *types_):
                self.devices = [types.SimpleNamespace(name=t, type=t, use=False) for t in types_]

            def __setattr__(self, name, value):
                if value == "METAL":
                    raise TypeError("enum not found")
                super().__setattr__(name, value)

            def refresh_devices(self):
                pass

        order = ["METAL", "CUDA", "HIP"]
        for available, compute_type, device in ((("CPU", "HIP"), "HIP", "GPU"),
                                                (("CPU", "HIP", "CUDA"), "CUDA", "GPU"),
                                                (("CPU",), "NONE", "CPU")):
            with self.subTest(available), mock.patch.dict(config["scene"], compute_types=order):
                preferences = Preferences(*available)
                scene = types.SimpleNamespace(cycles=types.SimpleNamespace(device=None))
                scene_utils.setup_device(scene, preferences)
                self.assertEqual(preferences.compute_device_type, compute_type)
                self.assertEqual(scene.cycles.device, device)
                self.assertEqual([d.type for d in preferences.devices if d.use],
                                 [compute_type] if device == "GPU" else [])

    def test_old_blender_is_refused(self):
        with mock.patch.object(program, "MIN_BLENDER_VERSION", (99, 0, 0)):
            with self.assertRaisesRegex(ConfigError, "99.0 or newer"):
                program.main(1, False)


if __name__ == "__main__":
    unittest.main()
