# Standard Library Imports
import os
from pathlib import Path

# Local Imports
from .logger_utils import logger
from .exceptions import AssetError

# Configuration
from config import config

def check_directories():
    """
    Create the directories in the config which don't exist yet.
    """
    for path in config["paths"].values():
        if not os.path.isdir(path):
            os.makedirs(path)
            logger.info(f"Created directory: {path}")

def find_textures() -> list[str]:
    """
    Find all texture files in the given directory and its subdirectories.
    
    Args:
        path: Root directory to search for textures
        
    Returns:
        List of paths to texture files
    """
    texture_files = []
    texture_extensions = ['.blend']  # Focus on .blend files for now
    
    # Walk through the directory and its subdirectories
    for root, dirs, files in os.walk(config["paths"]["textures"]):
        for file in files:
            # Check if file has a texture extension
            if any(file.lower().endswith(ext) for ext in texture_extensions):
                # Get the full path to the texture file
                texture_path = os.path.join(root, file)
                # Convert to absolute path
                texture_path = os.path.abspath(texture_path)
                texture_files.append(texture_path)
    
    # The folder order varies, which would make the seed useless
    return sorted(texture_files)

def get_models_and_classes():
    """
    Find all model files in the given directory and its subdirectories.
    
    Returns:
        (List[(int, str, str)]) List of tuples containing the class index, class name and the model path

        For example: [(0, 'class0', 'models/class0/model_name.obj')]
    """
    # All accepted model extensions
    model_extensions = ['.obj']

    # Get all classes
    classes = get_classes()

    # Get all model files
    model_files = []
    for root, dirs, files in os.walk(config["paths"]["models"]):
        for file in files:
            if any(file.lower().endswith(ext) for ext in model_extensions):
                # Get the model path
                model_path = os.path.join(root, file)

                # Get the class name and index
                class_name = Path(model_path).parent.parent.name
                class_idx = classes.index(class_name)

                # Get the absolute path
                model_path = os.path.abspath(model_path)

                # Add the model to the list
                model_files.append((class_idx, class_name, model_path))
    # The folder order varies, which would make the seed useless
    return sorted(model_files)

def get_classes() -> list[str]:
    """
    Get the ordered class list. The position of a name in the list is its class ID.

    The list is stored in config["dataset"]["class_file"], one name per line.
    Class folders under the models folder which are not listed yet are appended
    to the end in sorted order. Listed classes are never reordered or removed.

    The models folder is structured as follows:
    ```
    models/
        class1/
            model_name/
                model_name.obj
        class2/
            ...
    ```

    Raises:
        AssetError: If the class file lists a name more than once.
    """
    class_file = Path(config["dataset"]["class_file"])
    file_exists = class_file.exists()

    classes = []
    if file_exists:
        lines = class_file.read_text(encoding="utf-8-sig").splitlines()
        classes = [line.strip() for line in lines if line.strip()]

    duplicates = sorted({name for name in classes if classes.count(name) > 1})
    if duplicates:
        raise AssetError(f"Duplicate class names in {class_file}: {', '.join(duplicates)}")

    models_path = Path(config["paths"]["models"])
    new_classes = sorted(path.name for path in models_path.glob('*')
                         if path.is_dir() and path.name not in classes)

    if new_classes:
        if not file_exists and any(Path(config["paths"]["labels"]).glob("*.txt")):
            logger.warning(f"{class_file} does not exist but the labels folder already has label files. "
                           "THOSE LABELS MAY USE DIFFERENT CLASS IDS. Check them before mixing them with new ones.")

        classes.extend(new_classes)
        class_file.write_text("".join(f"{name}\n" for name in classes), encoding="utf-8")
        logger.info(f"Added classes to {class_file}: {', '.join(new_classes)}")

    return classes
