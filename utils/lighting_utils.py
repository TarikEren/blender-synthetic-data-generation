"""
Lighting Utilities for Blender Bounding Box Generator

This module contains utility functions for lighting setup and management in Blender.
"""
# Standard Library Imports
import math
import random

# Third Party Imports
import bpy

# Local Imports
from .logger_utils import logger

# Configuration
from config import config

def setup_lighting(scene):
    """Create a randomized lighting setup for the scene.
    
    Only sun lamps are used. They light every position equally, so the centre of the image
    isn't brighter than the edges.
    
    Args:
        scene: The Blender scene, with its background already set up
    """
    style_name = random.choice(list(config["light"]["styles"]))
    style = config["light"]["styles"][style_name]
    
    # Divide the total brightness between the background and the lamps
    brightness = random.uniform(*config["light"]["brightness_range"])
    ambient = brightness * random.uniform(*style["ambient_range"])
    scene.world.node_tree.nodes['Background'].inputs[1].default_value = ambient
    logger.info(f"Using lighting style: {style_name}")
    
    lamps = style["lamps"]
    total_weight = sum(lamp["weight"] for lamp in lamps)
    first_direction = random.uniform(0, 2 * math.pi)
    
    for i, lamp in enumerate(lamps):
        tilt = math.radians(random.uniform(*lamp["tilt_range"]))
        direction = first_direction + 2 * math.pi * i / len(lamps)
        share = (brightness - ambient) * lamp["weight"] / total_weight
        
        light = bpy.data.lights.new(name=f"Sun_{i}", type='SUN')
        # A background of strength 1 lights the ground as much as a vertical sun of strength pi.
        # A tilted sun spreads its light over a larger area.
        light.energy = share * math.pi / math.cos(tilt)
        light.angle = math.radians(random.uniform(*lamp["softness_range"]))
        
        obj = bpy.data.objects.new(name=light.name, object_data=light)
        obj.rotation_euler = (tilt, 0, direction)
        scene.collection.objects.link(obj)
