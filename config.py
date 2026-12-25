"""
Config file for the Blender Object Generator.

The config is split into these sections:
- camera_config: The camera.
- light_config: The brightness and the lighting styles.
- scene_config: The image, the ground and the rendering.
- object_config: The size and the placement of the objects.
- paths_config: The folders.
- dataset_config: The class list and the split.

They are merged into a single config dictionary, which the program uses.
"""

# Camera config. The camera is above the centre of the scene and looks straight down
camera_height = 100
camera_config = {
    "height": camera_height,                # The height of the camera above the ground
    "focal_length": 50,                     # The focal length of the camera
    "clip_start": 0.1,                      # The near clipping plane of the camera
    "clip_end": camera_height * 2           # The far clipping plane of the camera (Twice the camera height)
}

# Light config
light_config = {
    # The total light on the ground. White surfaces start to lose detail at about 1.25
    "brightness_range": (0.6, 1.1),
    # One style is picked at random for each image. The background and the lamps share the brightness:
    # - ambient_range: The share of the background, which fills in the shadows
    # - lamps: The lamps, which are spread evenly around the scene
    #   - weight: The share of the lamp in the light of all lamps
    #   - tilt_range: The angle from vertical in degrees. Higher values give longer shadows
    #   - softness_range: The angular size of the lamp in degrees. Higher values give softer shadows
    "styles": {
        "three_point": {
            "ambient_range": (0.3, 0.5),
            "lamps": [
                {"weight": 0.6, "tilt_range": (30, 50), "softness_range": (5, 15)},
                {"weight": 0.25, "tilt_range": (40, 60), "softness_range": (15, 30)},
                {"weight": 0.15, "tilt_range": (40, 60), "softness_range": (5, 15)}
            ]
        },
        "studio": {
            "ambient_range": (0.5, 0.7),
            "lamps": [{"weight": 1, "tilt_range": (0, 20), "softness_range": (45, 90)}]
        },
        "outdoor": {
            "ambient_range": (0.3, 0.5),
            "lamps": [{"weight": 1, "tilt_range": (10, 55), "softness_range": (0.5, 2)}]
        },
        "dramatic": {
            "ambient_range": (0.1, 0.25),
            "lamps": [{"weight": 1, "tilt_range": (45, 65), "softness_range": (0.5, 3)}]
        }
    }
}

# Scene config
scene_config = {
    "resolution": {
        "x": 1920,                          # The width of the image
        "y": 1080,                          # The height of the image
        "percentage": 100                   # The percentage of the resolution to render at
    },
    "background_colour": (1, 1, 1, 1),      # The colour of the background light
    "compute_types": ["CUDA", "OPTIX", "HIP", "METAL", "ONEAPI"],  # GPU types to try, in order. The CPU is used if none is available
    "ground": {
        "plane_size": 40,                   # The size of each of the 3x3 ground planes
        "default_colour": (0.8, 0.8, 0.8, 1)  # The colour of the ground if there is no texture
    },
    "cycles": {
        "tile_size": 256,                   # The tile size of the rendering
        "sample_count": 128,                # The number of samples to use
        "use_adaptive_sampling": True,      # Whether to use adaptive sampling
        "adaptive_threshold": 0.02,         # The adaptive threshold
        "adaptive_min_samples": 64,         # Minimum samples before adaptive sampling kicks in
        "use_denoising": True               # Whether to use denoising
    }
}

# Object config
object_config = {
    "max_scale": 5.0,                       # The largest dimension of an object, before the variation below
    "scale_variation_range": (0.5, 1.5),    # Random multiplier on the object size (largest dimension is max_scale * this)
    "max_collision_check_amount": 100,      # The number of positions to try before an object is skipped
    "placement_gap": 0.5                    # Minimum gap between object footprints and to the frame edge
}

# Paths config. Missing folders are created on startup
paths_config = {
    "models":   "./models",                 # The path to the models
    "images":   "./images",                 # The path to the images
    "labels":   "./labels",                 # The path to the labels
    "vis":      "./visualisations",         # The path to the visualisations
    "textures": "./textures"                # The path to the textures
}

# Dataset config
dataset_config = {
    "train_ratio": 0.8,
    "test_ratio": 0.1,
    "val_ratio": 0.1,
    "class_file": "./classes.txt"           # Ordered class list, line position = class ID
}

# Merge the config dictionaries into a single config dictionary
config = {
    "camera": camera_config,
    "light": light_config,
    "scene": scene_config,
    "object": object_config,
    "paths": paths_config,
    "dataset": dataset_config
}
