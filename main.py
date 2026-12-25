"""
Blender Bounding Box Generator - Main Driver

This script generates 3D objects in Blender, renders them from a top-down camera view,
calculates their 2D bounding boxes, and exports them in YOLO format.
"""

# Standard Library Imports
import re
import os
import sys
import math
import random
import argparse
from pathlib import Path
from contextlib import contextmanager

# Add the script's directory to Python's path
script_dir = os.path.dirname(os.path.abspath(__file__))
if script_dir not in sys.path:
    sys.path.append(script_dir)

from utils.logger_utils import create_logger, logger, add_run_separator
from utils.package_utils import ensure_packages

# Initialize logger
logger = create_logger()

# Add initial separator for this run
logger.info(add_run_separator())

# The imports below need these packages. Only a real run may install them, not an import of this file
if __name__ == "__main__":
    package_error = ensure_packages(requirements_file=os.path.join(script_dir, "packages.txt"))
    if package_error:
        logger.error(package_error)
        sys.exit(1)

# Third Party Imports
import bpy

# Local Imports
from utils.asset_utils import get_models_and_classes, get_classes, find_textures, check_directories
from utils.dataset_utils import build_dataset
from utils.image_utils import generate_image

from config import config

from utils.exceptions import (
    BlenderGeneratorError,
    ConfigError,
    AssetError,
    RenderingError,
    DatasetError,
    ValidationError
)

# The first version with the OBJ importer that the program uses
MIN_BLENDER_VERSION = (3, 3, 0)

def parse_starting_index(starting_filename: str) -> int:
    """
    Parse the starting index from a filename.
    
    Args:
        starting_filename (str): The filename to parse (e.g., 'image_000000')
        
    Returns:
        int: The parsed index number
    """
    match = re.search(r'image_(\d+)', starting_filename)
    if match:
        return int(match.group(1))
    raise ValueError(f"Invalid filename format: {starting_filename}. Expected format: image_XXXXXX")

def find_used_indices() -> set[int]:
    """
    Find the image indices which already have an image or a label.
    
    Returns:
        set[int]: The used indices
    """
    used = set()
    for path_name, extension in (("images", "png"), ("labels", "txt")):
        for path in Path(config["paths"][path_name]).glob(f"image_*.{extension}"):
            match = re.fullmatch(r'image_(\d+)', path.stem)
            if match:
                used.add(int(match.group(1)))
    return used

def get_start_index(num_images: int, starting_filename: str = None) -> int:
    """
    Get the index of the first image, so that no existing file is overwritten.
    
    Args:
        num_images (int): The number of images to generate
        starting_filename (str): Optional starting filename (e.g., 'image_000000')
        
    Returns:
        int: The given index, or the one after the highest used index
    """
    used = find_used_indices()
    if not starting_filename:
        return max(used, default=-1) + 1
    
    start_index = parse_starting_index(starting_filename)
    clashes = sorted(used.intersection(range(start_index, start_index + num_images)))
    if clashes:
        raise ValidationError(f"{len(clashes)} of the images to generate already exist, the first is image_{clashes[0]:06d}. "
                              "Remove their images and labels, or leave out --starting-filename to continue after the last image.")
    return start_index

@contextmanager
def blender_context():
    """Context manager for Blender operations with cleanup."""
    try:
        yield
    finally:
        # Cleanup Blender objects
        for obj in bpy.data.objects:
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception as e:
                logger.warning(f"Failed to remove object {obj.name}: {e}")

def validate_config():
    """Validate the configuration settings."""
    try:
        if bpy.app.version < MIN_BLENDER_VERSION:
            raise ConfigError(f"Blender {'.'.join(map(str, MIN_BLENDER_VERSION[:2]))} or newer is required, this is {bpy.app.version_string}")
        
        # Validate dataset ratios
        ratios = [
            config["dataset"]["train_ratio"],
            config["dataset"]["test_ratio"],
            config["dataset"]["val_ratio"]
        ]
        if not all(0 <= ratio <= 1 for ratio in ratios):
            raise ConfigError("Dataset ratios must be between 0 and 1")
        if not math.isclose(sum(ratios), 1):
            raise ConfigError("Dataset ratios must sum to 1")
            
    except Exception as e:
        raise ConfigError(f"Configuration validation failed: {str(e)}")

def validate_inputs(num_images: int, starting_filename: str = None):
    """Validate input parameters."""
    if num_images < 1:
        raise ValidationError("Number of images must be greater than 0")
    
    if starting_filename:
        try:
            parse_starting_index(starting_filename)
        except ValueError as e:
            raise ValidationError(f"Invalid starting filename: {str(e)}")

def main(num_images: int, visualise: bool, starting_filename: str = None, split: bool = False, seed: int = None):
    """
    Main function to run the entire pipeline.

    Args:
        num_images (int): The number of images to generate.
        visualise (bool): Whether to visualise the bounding boxes.
        starting_filename (str): Optional starting filename (e.g., 'image_xxxxxx')
        split (bool): Whether to split the dataset into train, test and val splits.
        seed (int): Seed for the randomiser. A random one is used if it isn't given.
    """
    try:
        # Validate inputs
        validate_inputs(num_images, starting_filename)
        
        # Validate configuration
        validate_config()

        # Create the directories which don't exist yet
        try:
            check_directories()
        except OSError as e:
            raise ConfigError(f"Could not create the directories: {str(e)}")

        # Set the paths
        images_dir = os.path.join(config["paths"]["images"])
        labels_dir = os.path.join(config["paths"]["labels"])
        logger.info(f"{'='*40} Directories {'='*40}")
        logger.info(f"Images Directory: {images_dir}")
        logger.info(f"Labels Directory: {labels_dir}")
        
        try:
            all_models = get_models_and_classes()
        except Exception as e:
            raise AssetError(f"Failed to load models: {str(e)}")

        if not all_models:
            raise AssetError(f"No models found in {config['paths']['models']}")

        classes = get_classes()
        logger.info(f"{'='*40} Classes {'='*40}")
        for class_idx, class_name in enumerate(classes):
            logger.info(f"Class {class_idx}: {class_name}")
            
        logger.info(f"{'='*40} Models {'='*40}")
        for model in all_models:
            logger.info("Model:")
            logger.info(f"\tClass Index: {model[0]}")
            logger.info(f"\tClass Name: {model[1]}")
            logger.info(f"\tModel Path: {model[2]}")

        try:
            all_textures = find_textures()
        except Exception as e:
            raise AssetError(f"Failed to load textures: {str(e)}")

        logger.info(f"{'='*40} Textures {'='*40}")
        for texture in all_textures:
            logger.info(f"Path: {texture}")
        if not all_textures:
            logger.warning(f"No textures found in {config['paths']['textures']}, using a plain ground")

        # Determine starting index
        start_index = get_start_index(num_images, starting_filename)
        logger.info(f"Starting from index: {start_index}")

        # Always log the seed, so that any run can be repeated
        if seed is None:
            seed = random.SystemRandom().randrange(2**32)
        logger.info(f"Using seed: {seed}")

        # Generate the specified number of images
        failed = []
        with blender_context():
            for i in range(start_index, start_index + num_images):
                try:
                    generate_image(index=i,
                                textures=all_textures,
                                models=all_models,
                                visualise=visualise,
                                seed=seed)
                except Exception as e:
                    # generate_image clears the scene, so the next image isn't affected
                    logger.error(f"Error generating image {i}: {e}")
                    failed.append(i)
        
        if len(failed) == num_images:
            raise RenderingError(f"All {num_images} images failed, see the errors above")
        
        logger.info(f"Generation completed. Generated {num_images - len(failed)} of {num_images} images in {images_dir}")
        logger.info(f"Labels saved to {labels_dir}")

        if split:
            try:
                logger.info(f"{'='*40} Splitting Dataset {'='*40}")
                logger.info(f"Train Ratio: {config['dataset']['train_ratio']}")
                logger.info(f"Test Ratio: {config['dataset']['test_ratio']}")
                logger.info(f"Val Ratio: {config['dataset']['val_ratio']}")
                
                splits = build_dataset(train_ratio=config["dataset"]["train_ratio"],
                                       test_ratio=config["dataset"]["test_ratio"],
                                       val_ratio=config["dataset"]["val_ratio"],
                                       images_path=Path(images_dir),
                                       labels_path=Path(labels_dir),
                                       classes=classes)
                logger.info(f"Dataset split completed. Train: {len(splits['train'])}, Test: {len(splits['test'])}, Val: {len(splits['val'])}")
            except Exception as e:
                raise DatasetError(f"Failed to split dataset: {str(e)}")
        
        if failed:
            raise RenderingError(f"{len(failed)} of {num_images} images failed: {', '.join(map(str, failed))}")
        
    except BlenderGeneratorError as e:
        logger.error(f"Blender Generator Error: {str(e)}")
        raise
    except Exception as e:
        logger.error(f"Unexpected error in main: {str(e)}")
        raise

if __name__ == "__main__":
    # Handle Blender's argument passing
    argv = sys.argv
    
    if "--" in argv:
        # Get arguments after --
        argv = argv[argv.index("--") + 1:]
        logger.info(f"Command line arguments received: {argv}")
    else:
        # No script arguments provided
        argv = []
    
    # Add command line argument support
    parser = argparse.ArgumentParser(description='Generate Blender scenes with bounding boxes in YOLO format')
    parser.add_argument('--num-images', type=int, default=1, 
                        help='Number of images to generate (default: 1)')
    parser.add_argument('--visualise', action=argparse.BooleanOptionalAction, default=False,
                        help='Visualise the bounding boxes (default: False)')
    parser.add_argument('--starting-filename', type=str,
                        help='Starting filename (e.g., image_XXXXXX)')
    parser.add_argument('--split', action=argparse.BooleanOptionalAction, default=False,
                        help='Split the dataset into train, test and val splits (default: False)')
    parser.add_argument('--seed', type=int,
                        help='Seed to repeat an earlier run with (default: random, see the log)')

    args = parser.parse_args(argv)
    logger.info(f"Parsed arguments: {args}")
    
    try:
        main(args.num_images, args.visualise, args.starting_filename, args.split, args.seed)
    except Exception:
        # main has already logged the error
        sys.exit(1)
