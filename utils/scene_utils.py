"""
Scene Utilities for Blender Bounding Box Generator

This module contains utility functions for scene setup and management in Blender.
"""

# Third Party Imports
import bpy

# Local Imports
from .logger_utils import logger

# Configuration
from config import config

def clear_scene():
    """Remove all objects, materials, meshes and lights from the scene."""
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    
    # Clear all materials
    for material in bpy.data.materials:
        bpy.data.materials.remove(material)
    
    # Clear all meshes
    for mesh in bpy.data.meshes:
        bpy.data.meshes.remove(mesh)
        
    # Clear all lights
    for light in bpy.data.lights:
        bpy.data.lights.remove(light)
    
    # Clear everything left without a user, such as the textures and cameras
    bpy.data.orphans_purge(do_recursive=True)

def setup_device(scene, preferences):
    """Render on the first type of GPU in the config which is available, or else on the CPU.
    
    Args:
        scene: The Blender scene
        preferences: The preferences of the Cycles add-on
    """
    for compute_type in config["scene"]["compute_types"]:
        try:
            preferences.compute_device_type = compute_type
        except TypeError:
            continue  # Not supported by this build of Blender
        
        preferences.refresh_devices()
        if any(device.type == compute_type for device in preferences.devices):
            for device in preferences.devices:
                if device.type == compute_type:
                    device.use = True
                    logger.debug(f"Enabled {compute_type} device: {device.name}")
            scene.cycles.device = 'GPU'
            return
    
    logger.warning("No supported GPU found, rendering on the CPU")
    preferences.compute_device_type = 'NONE'
    scene.cycles.device = 'CPU'

def setup_scene():
    """Configure scene settings for rendering."""
    # Create a new scene with all default settings
    scene = bpy.context.scene
    
    # Configure render settings
    scene.render.engine = 'CYCLES'  # Use Cycles renderer
    
    # Select the rendering device
    setup_device(scene, bpy.context.preferences.addons['cycles'].preferences)
    
    # Set render settings for faster preview
    scene.render.resolution_x = config["scene"]["resolution"]["x"]
    scene.render.resolution_y = config["scene"]["resolution"]["y"]
    scene.render.resolution_percentage = config["scene"]["resolution"]["percentage"]
    scene.render.filepath = '//rendered_image.png'
    
    # Optimize render settings for GPU
    scene.cycles.tile_size = config["scene"]["cycles"]["tile_size"]            # Larger tile size for GPU
    scene.cycles.samples = config["scene"]["cycles"]["sample_count"]           # Reduced samples for faster preview
    scene.cycles.use_denoising = config["scene"]["cycles"]["use_denoising"]    # Enable denoising for cleaner results
    
    # Additional GPU optimizations
    scene.cycles.use_adaptive_sampling = config["scene"]["cycles"]["use_adaptive_sampling"]
    scene.cycles.adaptive_threshold = config["scene"]["cycles"]["adaptive_threshold"]
    scene.cycles.adaptive_min_samples = config["scene"]["cycles"]["adaptive_min_samples"]
    
    # Configure view settings
    scene.view_settings.view_transform = 'Standard'  # Use standard view transform
    scene.view_settings.look = 'None'  # No color look
    scene.view_settings.exposure = 0.0  # No exposure adjustment
    scene.view_settings.gamma = 1.0  # No gamma adjustment
    
    # Log render settings for verification
    logger.debug("==== Render Settings ====")
    logger.debug(f"Device: {scene.cycles.device}")
    logger.debug(f"Tile Size: {scene.cycles.tile_size}")
    logger.debug(f"Samples: {scene.cycles.samples}")
    logger.debug(f"Denoising: {scene.cycles.use_denoising}")
    
    # Adjust world settings (simple white background)
    world = bpy.data.worlds['World']
    world.use_nodes = True
    bg_node = world.node_tree.nodes['Background']
    bg_node.inputs[0].default_value = config["scene"]["default_background"]
    bg_node.inputs[1].default_value = config["scene"]["default_background_strength"]
    
    return scene

def load_ground_material(texture_path=None):
    """Load the first material of a .blend file, or create a plain one if that isn't possible.
    
    Args:
        texture_path: Path to the texture file (.blend)
        
    Returns:
        The material
    """
    if texture_path:
        try:
            with bpy.data.libraries.load(texture_path) as (data_from, data_to):
                data_to.materials = data_from.materials[:1]
            
            if data_to.materials and data_to.materials[0] is not None:
                logger.info(f"Successfully loaded material from: {texture_path}")
                return data_to.materials[0]
            
            raise ValueError("No valid materials found in the .blend file")
        except Exception as e:
            logger.error(f"Error loading material from .blend file: {str(e)}")
    
    # Fallback to a plain material
    material = bpy.data.materials.new(name="Ground_Material")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    nodes.clear()
    
    material_output = nodes.new('ShaderNodeOutputMaterial')
    principled_bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    principled_bsdf.inputs[0].default_value = config["object"]["default_colour"]
    material.node_tree.links.new(principled_bsdf.outputs['BSDF'], material_output.inputs['Surface'])
    
    return material

def create_textured_plane(texture_path=None):
    """Create a 3x3 grid of planes with optional texture.
    
    Args:
        texture_path: Path to the texture file (.blend)
    """
    planes = []
    plane_size = config["scene"]["grid"]["size"] # Size of each individual plane
    spacing = plane_size  # Planes will touch perfectly
    
    # Load the material once and share it between the planes
    material = load_ground_material(texture_path)
    
    # Create a plane grid
    for i in range(3):
        for j in range(3):
            # Calculate position for this plane
            x = (i - 1) * spacing  # -1, 0, 1
            y = (j - 1) * spacing  # -1, 0, 1
            
            # Create the plane
            bpy.ops.mesh.primitive_plane_add(size=plane_size, location=(x, y, 0))
            plane = bpy.context.active_object
            
            # Set plane name for easy identification
            plane.name = f"Background_Plane_{i}_{j}"
            
            plane.data.materials.append(material)
            planes.append(plane)
    
    return planes
