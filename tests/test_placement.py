"""
Tests for object placement and labels. They use Blender, but render nothing.

Skipped if bpy is not available.
Run from the project root with: python -m unittest discover tests
"""
import importlib
import random
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

try:
    import bpy
    from bpy_extras.object_utils import world_to_camera_view
except ImportError:
    raise unittest.SkipTest("bpy is not available")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# The utils package imports cv2 and tqdm, which these tests don't use.
# Stub them only if they are missing, and only while importing.
stubs = []
for name, attributes in (("cv2", {}), ("tqdm", {"tqdm": lambda items, **kwargs: items})):
    try:
        importlib.import_module(name)
    except ImportError:
        sys.modules[name] = types.ModuleType(name)
        sys.modules[name].__dict__.update(attributes)
        stubs.append(name)
try:
    from config import config
    from utils.bbox_utils import calculate_bounding_boxes
    from utils.camera_utils import create_camera
    from utils.logger_utils import logger
    from utils.object_utils import apply_transformations
    from utils.scene_utils import clear_scene
    image_utils = importlib.import_module("utils.image_utils")
finally:
    for name in stubs:
        del sys.modules[name]

SEED = 1234
TOLERANCE = 1e-5
DEFAULT_RESOLUTION = (1920, 1080, 100)
RESOLUTIONS = [
    (1920, 1080, 100),
    (1920, 1080, 50),
    (1080, 1920, 100),
    (1000, 1000, 100),
    (1080, 1920, 50),
]

# Box models as ((min x, max x), (min y, max y), (min z, max z)), Y-up like a
# Blender OBJ export, so y is the height
BOXES = {
    "long": ((-6, 6), (0, 1), (-1, 1)),
    "tall": ((-1, 1), (0, 12), (-1, 1)),
    "wide": ((-4, 4), (0, 2), (-4, 4)),
    "offset": ((5, 13), (3, 6), (-9, -5)),     # Origin is outside the box
}
FACES = ((1, 2, 4, 3), (5, 7, 8, 6), (1, 5, 6, 2), (3, 4, 8, 7), (1, 3, 7, 5), (2, 6, 8, 4))


def write_box(path, extents):
    xs, ys, zs = extents
    lines = [f"v {x} {y} {z}" for x in xs for y in ys for z in zs]
    lines += ["f " + " ".join(map(str, face)) for face in FACES]
    path.write_text("\n".join(lines) + "\n")


def world_vertices(obj):
    return [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]


def projected(scene, camera, obj):
    """Blender's own projection of the vertices: x and y from 0 to 1, y from the bottom."""
    points = [world_to_camera_view(scene, camera, v) for v in world_vertices(obj)]
    return [p.x for p in points], [p.y for p in points]


def expected_box(scene, camera, obj):
    """The label as (x_center, y_center, width, height), from Blender's projection."""
    xs, ys = projected(scene, camera, obj)
    min_x, max_x = (min(1.0, max(0.0, v)) for v in (min(xs), max(xs)))
    min_y, max_y = (min(1.0, max(0.0, v)) for v in (min(ys), max(ys)))
    # YOLO measures y from the top. The program enlarges the size by 1%.
    return ((min_x + max_x) / 2,
            1 - (min_y + max_y) / 2,
            min(1.0, (max_x - min_x) * 1.01),
            min(1.0, (max_y - min_y) * 1.01))


def label_values(boxes):
    return [(b["x_center"], b["y_center"], b["width"], b["height"]) for b in boxes]


class PlacementTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp_dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp_dir.cleanup)
        cls.models = {}
        for name, extents in BOXES.items():
            cls.models[name] = Path(temp_dir.name) / f"{name}.obj"
            write_box(cls.models[name], extents)

        render = bpy.context.scene.render
        for attribute in ("resolution_x", "resolution_y", "resolution_percentage"):
            cls.addClassCleanup(setattr, render, attribute, getattr(render, attribute))
        cls.addClassCleanup(clear_scene)

    def setUp(self):
        self.addCleanup(random.setstate, random.getstate())
        random.seed(SEED)
        quiet = mock.patch.object(logger, "disabled", True)
        quiet.start()
        self.addCleanup(quiet.stop)

    def layout(self, names, resolution=DEFAULT_RESOLUTION):
        """Place the named models in an empty scene, the way generate_image does.

        Doesn't update the view layer after the last placement, B3 relies on that.
        """
        clear_scene()
        scene = bpy.context.scene
        (scene.render.resolution_x,
         scene.render.resolution_y,
         scene.render.resolution_percentage) = resolution
        camera = create_camera()

        placed = []
        for name in names:
            bpy.ops.object.select_all(action='DESELECT')
            bpy.ops.wm.obj_import(filepath=str(self.models[name]),
                                  use_split_objects=False, use_split_groups=False)
            obj = bpy.context.selected_objects[0]
            if apply_transformations(obj, placed) is not None:
                placed.append(obj)
        return scene, camera, placed

    def random_layouts(self, count, size, names=tuple(BOXES), resolution=DEFAULT_RESOLUTION):
        for _ in range(count):
            yield self.layout(random.choices(names, k=size), resolution)

    def test_b1_objects_stand_on_the_ground(self):
        checked = 0
        for _, _, placed in self.random_layouts(20, 8):
            bpy.context.view_layer.update()
            for obj in placed:
                self.assertAlmostEqual(min(v.z for v in world_vertices(obj)), 0, delta=TOLERANCE)
                checked += 1
        self.assertGreater(checked, 100)

    def test_b2_footprints_do_not_overlap(self):
        total = 0
        overlaps = 0
        for _, _, placed in self.random_layouts(40, 15, names=("long", "long", "wide", "offset", "tall")):
            bpy.context.view_layer.update()
            footprints = []
            for obj in placed:
                vertices = world_vertices(obj)
                footprints.append((min(v.x for v in vertices), max(v.x for v in vertices),
                                   min(v.y for v in vertices), max(v.y for v in vertices)))
            for i, a in enumerate(footprints):
                for b in footprints[i + 1:]:
                    overlaps += a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3]
            total += len(placed)
        self.assertGreater(total, 400)     # Crowded enough for collisions to matter
        self.assertEqual(overlaps, 0)

    def test_b3_update_does_not_change_labels(self):
        # Only the last object can be stale, so use many small layouts
        for index in range(30):
            size = 1 + index % 4
            scene, camera, placed = self.layout(random.choices(tuple(BOXES), k=size))
            # A failed last placement would not test anything
            self.assertEqual(len(placed), size)
            before = label_values(calculate_bounding_boxes(scene, camera, placed))
            bpy.context.view_layer.update()
            after = label_values(calculate_bounding_boxes(scene, camera, placed))
            for old, new in zip(before, after):
                for a, b in zip(old, new):
                    self.assertAlmostEqual(a, b, delta=TOLERANCE, msg=f"layout {index}")

    def test_b4_objects_use_the_image_width(self):
        # Low boxes with a central origin, so perspective and offsets don't widen the range
        centres = []
        for scene, camera, placed in self.random_layouts(30, 8, names=("long", "wide")):
            bpy.context.view_layer.update()
            for obj in placed:
                xs, _ = projected(scene, camera, obj)
                centres.append((min(xs) + max(xs)) / 2)
        self.assertGreater(len(centres), 150)
        left = sum(x < 0.25 for x in centres) / len(centres)
        right = sum(x > 0.75 for x in centres) / len(centres)
        self.assertGreater(left, 0.1, "too few objects in the left quarter")
        self.assertGreater(right, 0.1, "too few objects in the right quarter")

    def test_b5_failed_placement_keeps_the_image(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)

        texture = root / "texture.blend"
        material = bpy.data.materials.new("Test_Texture")
        bpy.data.libraries.write(str(texture), {material})
        bpy.data.materials.remove(material)

        self.restore_setup_scene_changes()

        results = []

        def place(obj, placed):
            result = apply_transformations(obj, placed)
            results.append(result is not None)
            return result

        setup_lighting = image_utils.setup_lighting

        def seeded_lighting(seed):
            setup_lighting(seed=seed)
            random.seed(SEED + seed)     # setup_lighting reseeds from the system

        # Same bpy, except that nothing is rendered
        render = mock.Mock()
        no_render = types.SimpleNamespace(
            context=bpy.context,
            data=bpy.data,
            ops=types.SimpleNamespace(object=bpy.ops.object, wm=bpy.ops.wm,
                                      render=types.SimpleNamespace(render=render)))

        models = [(i, name, str(path)) for i, (name, path) in enumerate(self.models.items())]
        images = 8
        recovered = 0
        # Objects this large often don't fit, which forces failed placements
        with mock.patch.dict(config["object"], max_scale=30.0), \
                mock.patch.dict(config["paths"], images=str(root), labels=str(root)), \
                mock.patch.object(image_utils, "bpy", no_render), \
                mock.patch.object(image_utils, "apply_transformations", place), \
                mock.patch.object(image_utils, "setup_lighting", seeded_lighting):
            for index in range(images):
                results.clear()
                image_utils.generate_image(index, [str(texture)], models, False)
                lines = (root / f"image_{index:06d}.txt").read_text().splitlines()
                self.assertEqual(len(lines), sum(results), f"image {index}")
                # An attempt after a failed one is what used to crash
                recovered += False in results[:-1]
        self.assertEqual(render.call_count, images)
        self.assertGreater(recovered, 0, "no placement failed before another attempt")

    def restore_setup_scene_changes(self):
        """Undo at cleanup what setup_scene changes, apart from the resolution."""
        scene = bpy.context.scene
        preferences = bpy.context.preferences.addons['cycles'].preferences
        background = bpy.data.worlds['World']
        settings = [(scene.render, "engine"), (scene.render, "filepath"), (scene, "use_nodes"),
                    (preferences, "compute_device_type")]
        settings += [(scene.cycles, name) for name in (
            "device", "tile_size", "samples", "use_denoising", "use_adaptive_sampling",
            "adaptive_threshold", "adaptive_min_samples", "denoising_prefilter", "feature_set")]
        settings += [(scene.view_settings, name) for name in (
            "view_transform", "look", "exposure", "gamma")]
        settings.append((background, "use_nodes"))
        for owner, name in settings:
            if hasattr(owner, name):
                self.addCleanup(setattr, owner, name, getattr(owner, name))

    def test_b6_labels_match_blender(self):
        for resolution in RESOLUTIONS:
            with self.subTest(resolution=resolution):
                random.seed(SEED)
                errors = []
                for scene, camera, placed in self.random_layouts(8, 8, resolution=resolution):
                    bpy.context.view_layer.update()
                    boxes = label_values(calculate_bounding_boxes(scene, camera, placed))
                    self.assertEqual(len(boxes), len(placed))
                    for obj, box in zip(placed, boxes):
                        expected = expected_box(scene, camera, obj)
                        errors.append(max(abs(a - b) for a, b in zip(box, expected)))
                self.assertGreater(len(errors), 40)
                self.assertLessEqual(max(errors), TOLERANCE,
                                     "largest difference from Blender's projection")

    def test_b7_objects_are_inside_the_image(self):
        for resolution in RESOLUTIONS:
            with self.subTest(resolution=resolution):
                random.seed(SEED)
                total = 0
                outside = 0
                for scene, camera, placed in self.random_layouts(25, 8, resolution=resolution):
                    bpy.context.view_layer.update()
                    for obj in placed:
                        xs, ys = projected(scene, camera, obj)
                        outside += (min(xs + ys) < -TOLERANCE or max(xs + ys) > 1 + TOLERANCE)
                        total += 1
                self.assertGreater(total, 100)
                self.assertEqual(outside, 0, f"objects not fully in the image, of {total}")


if __name__ == "__main__":
    unittest.main()
