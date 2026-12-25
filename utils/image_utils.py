"""
Image Generation Utilities for Blender Bounding Box Generator

This module contains the main image generation function and related utilities.
"""
# Standard Library Imports
import os
import random

# Third Party Imports
import bpy

# Local Imports
from .logger_utils import logger
from .exceptions import RenderingError
from .camera_utils import create_camera
from .lighting_utils import setup_lighting
from .object_utils import apply_transformations
from .scene_utils import clear_scene, setup_scene, create_textured_plane
from .bbox_utils import calculate_bounding_boxes, save_yolo_format, visualize_bounding_boxes

# Configuration
from config import config

# Models which were already checked for missing textures, so that each one is reported once
checked_models = set()

def warn_about_missing_textures(obj, model_path: str) -> None:
    """
    Log a warning if a texture file of an imported model doesn't exist. Blender renders such parts in magenta.

    Args:
        obj: The imported object
        model_path (str): The path of its model
    """
    if model_path in checked_models:
        return
    checked_models.add(model_path)

    missing = set()
    for slot in obj.material_slots:
        if slot.material is None or slot.material.node_tree is None:
            continue
        for node in slot.material.node_tree.nodes:
            image = getattr(node, "image", None)
            if image is None or image.source != 'FILE' or image.packed_file:
                continue
            path = os.path.normpath(bpy.path.abspath(image.filepath))
            if not os.path.isfile(path):
                missing.add(path)

    if missing:
        logger.warning(f"Missing textures, parts of this model will be magenta: {model_path}\n\t"
                       + "\n\t".join(sorted(missing))
                       + "\n\tRestore the files or correct their paths in the model's .mtl file")

def render_image(output_path: str) -> None:
    """
    Render the current scene to a file.

    Args:
        output_path (str): The path of the image to write.

    Raises:
        RenderingError: If the image couldn't be rendered or written.
    """
    bpy.context.scene.render.filepath = output_path
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError as e:
        raise RenderingError(f"Render failed: {str(e).strip()}")
    if not os.path.exists(output_path):
        raise RenderingError(f"Render finished without writing {output_path}")

def generate_image(index: int,
                   textures: list[str],
                   models: list[tuple[int, str, str]],
                   visualise: bool,
                   seed: int = None) -> None:
    """
    Generate a single image with bounding boxes.

    Args:
        index (int): The index of the image to generate.
        textures (list[str]): The list of texture paths to use.
        models (list[str]): The list of model paths to use.
        visualise (bool): Whether to visualise the labels on the image.
        seed (int): Seed for the randomiser. Without it, the current random state is used.
    """
    # Convert relative paths to absolute paths
    images_dir_abs = os.path.abspath(config["paths"]["images"])
    labels_dir_abs = os.path.abspath(config["paths"]["labels"])

    # Set up filenames for this image
    image_filename = f"image_{index:06d}.png"
    label_filename = f"image_{index:06d}.txt"

    logger.info(f"Generating image: {image_filename} and label: {label_filename}")
    
    render_path = os.path.join(images_dir_abs, image_filename)
    label_path = os.path.join(labels_dir_abs, label_filename)
    
    # Combine the seed with the index, so that an image doesn't depend on the ones before it
    if seed is not None:
        random.seed(f"{seed}-{index}")

    try:
        # Clear the scene
        clear_scene()
        
        # Setup scene
        scene = setup_scene()
        
        # Create camera
        camera = create_camera()
        
        # Setup randomized lighting
        setup_lighting(scene)
        
        # Randomly select a texture if available
        texture_path = None
        if textures:
            texture_path = random.choice(textures)
            logger.info(f"Using texture: {texture_path}")

        # Create the ground, which is plain if there is no texture
        create_textured_plane(texture_path)

        # Randomly determine number of objects to generate (1-15)
        num_objects = random.randint(1, 15)
        logger.info(f"Generating {num_objects} objects for this image")

        imported_objects = []
        
        # Generate the specified number of objects
        for obj_idx in range(num_objects):
            if models:
                model = random.choice(models)
                model_class_idx = model[0]
                model_class_name = model[1]
                model_path = model[2]
                logger.info(f"Object {obj_idx + 1}/{num_objects} using model:\n\tpath: {model_path}\n\tclass name: {model_class_name}\n\tclass index: {model_class_idx}")
            else:
                logger.error("No models provided")
                raise ValueError("No models provided")
            
            # Import models
            # Deselect all objects to merge the newly imported objects
            bpy.ops.object.select_all(action='DESELECT')
            bpy.ops.wm.obj_import(
                filepath=model_path,
                use_split_objects=False,
                use_split_groups=False,
            )
            object_to_merge = [o for o in bpy.context.selected_objects if o.type == 'MESH']
        
            # Check if they need merging, merge if necessary
            if len(object_to_merge) > 1:
                bpy.context.view_layer.objects.active = object_to_merge[0]
                bpy.ops.object.join()
            else:
                object_to_merge = bpy.context.selected_objects

            obj = object_to_merge[0]

            warn_about_missing_textures(obj, model_path)

            # Set the class index
            obj["class_idx"] = model_class_idx
            obj["class_name"] = model_class_name

            # Apply transformations
            if apply_transformations(obj, imported_objects) is not None:
                imported_objects.append(obj)

        # Get fresh list of objects for bounding box calculation
        current_objects = [obj for obj in bpy.data.objects if obj.type == 'MESH']
        if not current_objects:
            raise ValueError("No valid objects found for bounding box calculation")
                
        # Calculate bounding boxes
        bounding_boxes = calculate_bounding_boxes(scene, camera, current_objects)

        # Render the scene
        render_image(render_path)
        logger.info(f"Image {index+1} rendered to: {render_path}")

        # Save the bounding boxes last, so that a failed render doesn't leave a label without an image
        try:
            save_yolo_format(bounding_boxes, label_path)
        except Exception:
            for path in (render_path, label_path):
                if os.path.exists(path):
                    os.remove(path)
            raise

        if visualise:
            visualization_path = os.path.join(config["paths"]["vis"], f"vis_{index:06d}.png")
            visualize_bounding_boxes(render_path, label_path, visualization_path)
            logger.info(f"Visualization saved to: {visualization_path}")
        else:
            logger.info("Skipped visualisation")

    finally:
        # Always try to clean up
        try:
            clear_scene()
        except Exception as e:
            logger.error(f"Error in cleanup: {e}")

