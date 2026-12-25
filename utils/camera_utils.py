"""
Camera Utilities for Blender Bounding Box Generator

This module contains utility functions for camera setup and management in Blender.
"""
# Standard Library Imports
import bpy

# Configuration
from config import config

def create_camera():
    """Create a camera positioned above the scene looking down."""
    bpy.ops.object.camera_add(location=(0, 0, config["camera"]["position"]["z"]))
    camera = bpy.context.active_object
    
    # Point camera straight down (negative Z-axis)
    camera.rotation_euler = (0, 0, 0)
    
    # Set camera parameters
    camera_data = camera.data
    camera_data.lens = config["camera"]["focal_length"]  # Focal length in mm
    camera_data.clip_start = config["camera"]["clip_start"]
    camera_data.clip_end = config["camera"]["clip_end"]  # Set clip end to twice the camera height
    
    # Set this camera as the active/scene camera
    bpy.context.scene.camera = camera
    
    return camera

def get_view_slopes(scene, camera):
    """Get half of the visible width and height per unit of distance from the camera.
    
    Blender supplies the frame, so the image shape and the sensor settings are included.
    The resolution percentage doesn't affect it.
    
    Args:
        scene: The Blender scene
        camera: The camera object
        
    Returns:
        Tuple of (slope_x, slope_y)
    """
    corners = camera.data.view_frame(scene=scene)
    slope_x = max(corner.x / -corner.z for corner in corners)
    slope_y = max(corner.y / -corner.z for corner in corners)
    
    return (slope_x, slope_y)

def project_vertices(scene, camera, vertices):
    """Project world space vertices onto the image.
    
    Args:
        scene: The Blender scene
        camera: The camera object
        vertices: List of world space coordinates
        
    Returns:
        List of (x, y) tuples. (0, 0) is the bottom left and (1, 1) the top right corner of the image.
    """
    slope_x, slope_y = get_view_slopes(scene, camera)
    world_to_camera = camera.matrix_world.inverted()
    
    points = []
    for vertex in vertices:
        co_local = world_to_camera @ vertex
        
        # The camera looks along its negative z axis. Avoid division by zero
        distance = -co_local.z or 0.0001
        
        points.append((co_local.x / distance / slope_x / 2 + 0.5,
                       co_local.y / distance / slope_y / 2 + 0.5))
    
    return points
