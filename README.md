# Blender Bounding Box Generator

This project generates 3D objects in Blender, renders them from a top-down camera view, calculates their 2D bounding boxes, and exports them in YOLO format.

## Features

- Runs Blender in headless mode
- Creates random 3D scenes with varied objects
- Positions objects without collisions
- Uses different lighting setups for visual variety
- Calculates accurate 2D bounding boxes for each object
- Exports bounding boxes in YOLO format
- Creates visualization images to verify bounding box accuracy

## Project Structure

The project has been organized into separate files for better maintainability:

- **main.py**: Driver script that handles command-line arguments and orchestrates the generation process
- **config.py**: Settings for the camera, lighting, scene, objects, folders and dataset split
- **packages.txt**: Python packages that the program needs. Missing ones are installed on startup
- **/utils**: Contains the utility functions
   - ***asset_utils.py***: Finds the models, classes and textures, and creates missing folders
   - ***bbox_utils.py***: Calculates the bounding boxes, saves them in YOLO format and visualises them
   - ***camera_utils.py***: Creates the camera and projects 3D coordinates onto the image
   - ***dataset_utils.py***: Splits the images into a dataset for YOLO
   - ***exceptions.py***: The error types of the program
   - ***image_utils.py***: Generates a single image
   - ***lighting_utils.py***: Creates the lighting
   - ***logger_utils.py***: Creates the logger
   - ***object_utils.py***: Scales objects and places them without collisions
   - ***package_utils.py***: Checks and installs the packages
   - ***scene_utils.py***: Sets up and clears the scene, and creates the ground
- **/tests**: Automated tests
- **/models**: Directory containing .obj models. It has to conform to the format of:
```
    models/
        class1/
            model_name/
                model_name.obj
        class2/
            model_name/
                model_name.obj
            ...
```
   - The models should have their up axis set as Z and front axis X.
   - Each folder directly under `models/` is a class; any names can be used.
- **classes.txt**: Generated class list, one name per line. The line position is the class ID (starting at 0). New class folders are appended to the end and existing entries are never reordered or removed. Keep this file together with your labels.

- **/textures**: Directory containing .blend textures
- **/images**: Directory containing the output images
- **/labels**: Directory containing the output labels
- **/visualisations**: Directory containing the label visualisations

The folders for models, textures, images, labels and visualisations are created on startup if they don't exist.

## Requirements

- Blender 3.3 or newer (tested with 4.5, 5.0 and 5.3). It includes the necessary Python version.
- A GPU is optional. The order in which GPU types are tried is `compute_types` in `config.py`.
- The packages in `packages.txt`

## Installation

1. Make sure Blender is installed on your system
2. Run the program once. It installs missing packages for the Python that Blender uses, and creates the folders. It then stops, because there are no models yet.
   - If the packages can't be installed, the error shows the command to use. On Linux, a Blender from the system's package manager often uses the system's Python. In that case, install `tqdm`, `numpy` and OpenCV with the package manager.
3. Add your models to `models/`, and optionally textures to `textures/`

## Usage

### Running Headlessly

To run the program with default settings (Renders a single image):

```bash
blender --background --python main.py
```

Or you can provide a count with the following command

```bash
blender --background --python main.py -- --num-images 20
```

### Command-line Arguments

- `--num-images`        : Number of images to generate (default: 1)
- `--visualise`         : Visualise the bounding boxes (default: False)
- `--starting-filename` : Starting filename of the images and labels. In the format of `image_xxxx`. The program increments the index count by one after each image. By default, the program continues after the last existing image. It never overwrites images: if one of the files already exists, it stops before generating anything. (default: None)
- `--split`             : Whether a train, test, validation split should be created from the images (default: False)
   - The ratio of the splits can be found at `config.py`. Default values are `0.8, 0.1, 0.1` for `train, test and val` respectively
   - The result is written to `./dataset`, with a `data.yaml` for YOLO. The previous `./dataset` is replaced, unless it contains files that the generator didn't create.
   - At least 10 images are needed with the default ratios, as YOLO requires a `val` split.

- `--seed`              : Seed for the randomiser. An image is the same again if the seed, its number, the models, the textures and `config.py` are the same. (default: random, the log shows it)

### Output

The script generates the following output:

- **./images/image_XXX.png**: Rendered scenes
- **./labels/image_XXX.txt**: YOLO format bounding box coordinates
- **./visualisations/vis_XXX.png**: Visualization images with bounding boxes

The exit code is 1 if any image failed. The images that succeeded are kept, and `--split` still uses them.

### YOLO Format

The bounding box format used is:
```
<class_id> <x_center> <y_center> <width> <height>
```

Where:
- `class_id` is an integer representing the object type, see `classes.txt`
- All other values are normalized to [0,1]
- (0,0) is the top-left corner of the image

## Customization

Change the settings in `config.py`, for example:

- `camera_config`: Height and focal length of the camera
- `light_config`: Brightness and lighting styles
- `scene_config`: Resolution, render quality and GPU types
- `object_config`: Size of the objects and the gap between them
- `dataset_config`: Ratios of the splits

The number of objects per image (1 to 15) is set in `generate_image` in `utils/image_utils.py`.

## Tests

The first command skips the tests which need Blender:

```bash
python -m unittest discover tests
blender --background --python-expr "import unittest; unittest.main(module=None, argv=['tests', 'discover', 'tests'])"
```

## Known Issues
- Magenta parts on a model mean that a texture file is missing. The log names the model and the file. Restore the file, or correct its path in the model's `.mtl` file.
- The rendered models can have a acute or obtuse rotation. In that case, check your model's axes. Try rotating the model so that it stands upright (Forward axis x, up axis z) and exporting it using Blender.
- In case of `Error in main 'model_name' is not in list`, make sure that the files of the model `model_name` conforms to the directory requirements listed at the top under [Project Structure](#project-structure).
