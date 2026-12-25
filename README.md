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
- **/blender_utils**: Contains the utility functions
   - ***asset_utils.py*** Asset utility functions for:
      - Finding textures
      - Importing models
      - Finding models
   - ***bbox_utils.py***: Bounding box utilty functions for:
      - Bounding box calculations
      - Transforming labels into YOLO format
      - Visualising the labels for verification
   - ***camera_utils.py***: Camera utilty functions for:
      - Camera creation
      - Converting 3D world coordinates to 2D pixel coordinates
   - ***image_utils.py*** Image generation utility functions for:
      - Generating a single image
   - ***lighting_utils.py*** Lighting utility functions for:
      - Creating lighting
   - ***logger_utils.py*** Logger utility functions for:
      - Creatting a logger
   - ***object_utils.py*** Object utility functions for:
      - Object creation
      - Collision checks
      - Finding valid positions for objects
   - ***scene_utils.py***: Scene utility functions for:
      - Scene creation
      - Clearing the scene
      - Creating a textured plane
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

## Requirements

- Blender 3.3 or newer (tested with 4.5, 5.0 and 5.3). It includes the necessary Python version.
- A GPU is optional. The order in which GPU types are tried is `compute_types` in `config.py`.
- OpenCV (`cv2`) for visualization

## Installation

1. Make sure Blender is installed on your system
2. Install OpenCV (if not already installed with Blender):
   ```
   pip install opencv-python
   ```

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

You can modify various aspects of the generator:

- Edit `utils.py` to change object types, materials, lighting setups, etc.
- Adjust the number of objects per scene in `create_objects` function (default: 7)
- Change render settings in `setup_scene` function
- Modify camera position and field of view in `create_camera` function


## Known Issues
- The rendered models can have a acute or obtuse rotation. In that case, check your model's axes. Try rotating the model so that it stands upright (Forward axis x, up axis z) and exporting it using Blender.
- In case of `Error in main 'model_name' is not in list`, make sure that the files of the model `model_name` conforms to the directory requirements listed at the top under [Project Structure](#project-structure).