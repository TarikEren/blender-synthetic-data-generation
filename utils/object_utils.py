"""
Object Utilities for Blender Bounding Box Generator

This module contains utility functions for object creation and management in Blender.
"""
# Standard Library Imports
import math
import random

# Third Party Imports
import bpy

# Configuration
from config import config
from .logger_utils import logger

def is_colliding(footprint, existing_objects):
    """Check if a footprint would collide with existing objects.
    
    Args:
        footprint: World space XY rectangle as (min_x, max_x, min_y, max_y)
        existing_objects: List of already placed objects
        
    Returns:
        True if collision would occur, False otherwise
    """
    gap = config["object"]["placement_gap"]
    min_x, max_x, min_y, max_y = footprint

    for obj in existing_objects:
        other_min_x, other_max_x, other_min_y, other_max_y = obj["footprint"]

        if (min_x < other_max_x + gap and other_min_x < max_x + gap and
                min_y < other_max_y + gap and other_min_y < max_y + gap):
            return True
    return False

def get_position_bounds(vertices):
    """Get the positions at which every vertex of an object is inside the camera frame.

    Assumes the camera is above the origin, looking straight down, and that the
    resolution is wider than it is tall.

    Args:
        vertices: World space vertices of the object when its origin is at (0, 0)
            and its lowest vertex is at z = 0

    Returns:
        Tuple of (x_min, x_max, y_min, y_max) for the object's origin
    """
    scene = bpy.context.scene
    camera = scene.camera
    camera_height = camera.location.z

    # Half of the visible width and height per unit of distance from the camera
    slope_x = camera.data.sensor_width / (2 * camera.data.lens)
    slope_y = slope_x * scene.render.resolution_y / scene.render.resolution_x

    gap = config["object"]["placement_gap"]

    # Higher vertices are closer to the camera, so they have less room
    x_min = max(-(camera_height - v.z) * slope_x - v.x for v in vertices) + gap
    x_max = min((camera_height - v.z) * slope_x - v.x for v in vertices) - gap
    y_min = max(-(camera_height - v.z) * slope_y - v.y for v in vertices) + gap
    y_max = min((camera_height - v.z) * slope_y - v.y for v in vertices) - gap

    return (x_min, x_max, y_min, y_max)

def find_valid_position(vertices, existing_objects):
    """Find a valid position that doesn't collide with existing objects.
    
    Args:
        vertices: World space vertices of the new object, see get_position_bounds
        existing_objects: List of already placed objects
        
    Returns:
        Tuple of ((x, y), footprint) if valid position found, None otherwise
    """
    x_min, x_max, y_min, y_max = get_position_bounds(vertices)
    if x_min > x_max or y_min > y_max:
        return None  # Object is larger than the visible area

    # Footprint of the object relative to its origin
    left = min(v.x for v in vertices)
    right = max(v.x for v in vertices)
    bottom = min(v.y for v in vertices)
    top = max(v.y for v in vertices)

    for _ in range(config["object"]["max_collision_check_amount"]):
        # Try a random position within the visible area
        x = random.uniform(x_min, x_max)
        y = random.uniform(y_min, y_max)
        footprint = (x + left, x + right, y + bottom, y + top)

        if not is_colliding(footprint, existing_objects):
            return (x, y), footprint

    return None

def apply_transformations(obj, imported_objects):
    """Scale, rotate and place an imported object on the ground.

    Args:
        obj: The newly imported object
        imported_objects: List of already placed objects

    Returns:
        The object if it was placed. None if it couldn't be, in which case it is removed.
    """
    # Local dimensions, so the size doesn't depend on the random rotation
    max_dim = max(obj.dimensions)
    if max_dim <= 0:
        logger.warning(f"Object {obj.name} has no size, skipping...")
        bpy.data.objects.remove(obj)
        return None

    # Base scale factor
    base_scale = config["object"]["max_scale"] / max_dim
    # Random scale variation
    scale_variation = random.uniform(config["object"]["scale_variation_range"][0],
                                     config["object"]["scale_variation_range"][1])

    # Apply random scale
    scale_factor = base_scale * scale_variation
    obj.scale = (scale_factor, scale_factor, scale_factor)

    # Rotate the object so that it stands upright
    obj.rotation_euler = (
        math.radians(90),                   # x rotation
        0,                                  # y rotation
        random.uniform(0, 2 * math.pi)      # z rotation for random orientation
    )
    obj.location = (0, 0, 0)

    # Update the scene to apply transformations
    bpy.context.view_layer.update()

    # Measure the transformed geometry, with the lowest vertex moved to z = 0
    vertices = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
    lowest_z = min(v.z for v in vertices)
    for v in vertices:
        v.z -= lowest_z

    # Find a valid position that doesn't collide with existing objects
    result = find_valid_position(vertices, imported_objects)
    if result is None:
        logger.warning(f"Could not find valid position for object {obj.name}, skipping...")
        bpy.data.objects.remove(obj)
        return None

    (x, y), footprint = result
    obj.location = (x, y, -lowest_z)
    obj["footprint"] = footprint

    # Keep matrix_world current for the bounding box calculation
    bpy.context.view_layer.update()

    return obj
