import os
import sys
import importlib
import importlib.metadata
import subprocess
from typing import List, Optional

from .logger_utils import logger

# The modules of packages which are imported under another name
MODULE_NAMES = {"opencv-python-headless": "cv2"}

def read_package_requirements(file_path: str = "packages.txt") -> List[str]:
    """
    Read package requirements from a file.
    
    Args:
        file_path (str): Path to the requirements file
        
    Returns:
        List[str]: List of package names
    """
    try:
        with open(file_path, 'r') as f:
            return [line.strip() for line in f if line.strip() and not line.startswith('#')]
    except FileNotFoundError:
        logger.error(f"Requirements file not found: {file_path}")
        return []

def check_package(package_name: str) -> bool:
    """
    Check if a package is installed.
    
    Args:
        package_name (str): Name of the package to check
        
    Returns:
        bool: True if package is installed, False otherwise
    """
    try:
        importlib.import_module(MODULE_NAMES.get(package_name, package_name))
        return True
    except ImportError:
        return False

def get_install_arguments(package_name: str) -> List[str]:
    """
    Get the arguments for pip which install a package without changing the installed numpy.
    
    Blender is built for the version of numpy that it includes. Another version, which new
    versions of OpenCV would install, can break it.
    
    Args:
        package_name (str): Name of the package to install
        
    Returns:
        List[str]: The arguments, starting with 'install'
    """
    arguments = ["install", package_name]
    try:
        arguments.append(f"numpy=={importlib.metadata.version('numpy')}")
    except importlib.metadata.PackageNotFoundError:
        pass
    return arguments

def install_package(package_name: str) -> bool:
    """
    Install a package using pip.
    
    Args:
        package_name (str): Name of the package to install
        
    Returns:
        bool: True if installation was successful, False otherwise
    """
    # Without its own Python, Blender could be started here instead
    if "python" not in os.path.basename(sys.executable or "").lower():
        logger.error(f"Can't install {package_name}, Blender's Python wasn't found")
        return False
    
    try:
        # Use sys.executable which points to the current Python interpreter
        # In Blender, this will be Blender's Python
        subprocess.check_call([sys.executable, "-m", "pip", *get_install_arguments(package_name)])
        logger.info(f"Successfully installed {package_name}")
        return True
    except subprocess.CalledProcessError as e:
        logger.error(f"Failed to install {package_name}: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error installing {package_name}: {str(e)}")
        return False

def ensure_packages(auto_install: bool = True, requirements_file: str = "packages.txt") -> Optional[str]:
    """
    Check if required packages are installed and optionally install missing ones.
    
    Args:
        auto_install (bool): Whether to automatically install missing packages
        requirements_file (str): Path to the requirements file
        
    Returns:
        Optional[str]: Error message if any package couldn't be installed, None if all packages are available
    """
    requirements = read_package_requirements(requirements_file)
    if not requirements:
        return "No package requirements found or error reading requirements file"
    
    missing_packages = []
    
    for package in requirements:
        if not check_package(package):
            missing_packages.append(package)
    
    if not missing_packages:
        return None
        
    if not auto_install:
        return f"Missing required packages: {', '.join(missing_packages)}"
    
    for package in missing_packages:
        logger.info(f"Installing missing package: {package}")
        installed = install_package(package)
        importlib.invalidate_caches()
        if not installed or not check_package(package):
            return (f"Could not install the required package '{package}', see the errors above. "
                    f"Install it for the Python that Blender uses: {sys.executable or 'python'} -m pip {' '.join(get_install_arguments(package))}. "
                    "If your system manages that Python, use the system's package manager instead.")
    
    return None
