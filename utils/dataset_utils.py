import json
import random
import shutil
from pathlib import Path

from tqdm import tqdm

from .logger_utils import logger

# The names of the splits
SPLIT_NAMES = ("train", "test", "val")

def _format_names(names: list, limit: int = 10) -> str:
    """Join names for an error message, shortening long lists."""
    text = ", ".join(str(name) for name in names[:limit])
    if len(names) > limit:
        text += f" and {len(names) - limit} more"
    return text

def split_images(train_ratio: float,
                 test_ratio: float,
                 val_ratio: float,
                 images_path: Path,
                 labels_path: Path,
                 seed: int = 59) -> dict[str, list[Path]]:
    """
    Calculates the size of the train, test and validation splits

    Args:
        train_ratio (float): Ratio of the train split (Between 0 and 1)
        test_ratio (float): Ratio of the train split (Between 0 and 1)
        val_ratio (float): Ratio of the train split (Between 0 and 1)
        images_path (Path): Path to the images
        labels_path (Path): Path to the labels
        seed (int): Seed for the randomiser

    Returns:
        dict[str, list[Path]]: A dictionary with keys 'train', 'test' and 'val' denoting each split's files' list.
    """
    if train_ratio <= 0:
        raise ValueError("Train ratio cannot be less than or equal to 0")
    
    # All image extensions are .png by default
    # Sorted because the folder order varies, which would make the seed useless
    all_images = sorted(images_path.glob("*.png"))

    # All label extensions are .txt by default
    all_labels = list(labels_path.glob("*.txt"))

    # Compare names rather than counts, as equal counts can hide mismatched files
    image_names = {path.stem for path in all_images}
    label_names = {path.stem for path in all_labels}
    if image_names != label_names:
        problems = []
        if image_names - label_names:
            problems.append(f"images without a label: {_format_names(sorted(image_names - label_names))}")
        if label_names - image_names:
            problems.append(f"labels without an image: {_format_names(sorted(label_names - image_names))}")
        raise ValueError(f"Images and labels don't match ({'; '.join(problems)})")

    # Shuffle all images without changing the global random state
    random.Random(seed).shuffle(all_images)

    # Calculate the count of train, test and validation groups
    n = len(all_images)
    train_count = int(n * train_ratio)
    test_count = int(n * test_ratio)
    val_count = int(n * val_ratio)

    if val_count == 0:
        raise ValueError(f"The val split would be empty with {n} images and a val ratio of {val_ratio}, but YOLO needs it. "
                         "Generate more images or raise the ratio.")

    # If the sum of all groups isn't equal to all image count add the difference to the train count
    difference = len(all_images) - (train_count + test_count + val_count)
    if difference != 0:
        train_count += difference
    
    # Get train, test and val images from all images based on their calculated counts
    train_images = all_images[:train_count]                         # Images between 0 and train_count
    val_images   = all_images[train_count:train_count + val_count]  # Images between train_count and train_count + val_count
    test_images  = all_images[train_count + val_count:]             # Images between train_count + val_count and len(all_images) - 1

    logger.info(f"""Split dataset into: [train: {train_count}, val: {val_count}, test: {test_count}]""")

    return {
        "train": train_images,
        "test": test_images,
        "val": val_images 
    }

def create_dataset_paths(dataset_path: Path, sub_paths: list[str] = ["images", "labels"], splits: list[str] = SPLIT_NAMES) -> None:
    """
    Creates the required dataset paths

    Args:
        dataset_path (Path): Path to the root dataset folder
        sub_paths (list[str]): Sub paths of the dataset. ['images', 'labels'] by default
        splits (list[str]): The names of the splits. ['train', 'test', 'val'] by default

    Returns:
        None
    """
    for path in sub_paths:
        for split in splits:
            new_dir = dataset_path / path / split
            if Path.exists(new_dir):
                logger.info(f"Directory '{new_dir}' already exists, skipping creation")
            else:
                new_dir.mkdir(parents=True, exist_ok=True)
                logger.info(f"Created directory: '{new_dir}'")

def copy_dataset_contents(dataset_path: Path, splits: dict[str, list[Path]], labels_path: Path) -> None:
    """
    Copies the dataset contents to the target

    Args:
        dataset_path (Path): Path to the root dataset folder
        splits (dict[str, list[Path]]): Dictionary containing the dataset splits
        labels_path (Path): Path to the labels

    Returns:
        None
    """
    # Check if the provided dictionary is in the required format
    required_keys = ["train", "test", "val"]
    for key in required_keys:
        if key not in splits:
            raise ValueError(f"Missing key: {key}")
        
    # Copy all files
    for split, img_list in splits.items():
        logger.info(f"Processing {split} split:")
        for img_path in tqdm(img_list, desc=f"{split}", unit="files"):

            # Get the label using the image path name
            lbl_path = labels_path / (img_path.stem + '.txt')
            if not lbl_path.exists():
                raise FileNotFoundError(f"Label file not found: {lbl_path}")

            # Create the destination paths
            dst_img = dataset_path / "images" / split / img_path.name
            dst_lbl = dataset_path / "labels" / split / lbl_path.name

            # Copy the images and labels to the destination paths
            shutil.copy2(img_path, dst_img)
            shutil.copy2(lbl_path, dst_lbl)

def create_yolo_yaml(classes: list[str], dataset_path: Path) -> None:
    """
    Creates the data.yaml file for YOLO to use

    The 'path' key is left out on purpose. YOLO then uses the folder containing data.yaml as
    the dataset root, so the dataset can be moved freely.

    Args:
        classes (list[str]): List of class names in order.
        dataset_path (Path): Path to the root dataset folder

    Returns:
        None
    """
    lines = [
        "train: images/train",
        "val: images/val",
        "test: images/test",
        "",
        "names:"
    ]
    for class_idx, class_name in enumerate(classes):
        # Quote the names so that ones such as 'no' or '1' are still read as text
        lines.append(f"  {class_idx}: {json.dumps(class_name, ensure_ascii=False)}")

    (dataset_path / "data.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")

def find_unknown_files(dataset_path: Path, images_path: Path, labels_path: Path) -> list[Path]:
    """
    Finds the files in an existing dataset which the generator can't recreate

    Args:
        dataset_path (Path): Path to the root dataset folder
        images_path (Path): Path to the source images
        labels_path (Path): Path to the source labels

    Returns:
        list[Path]: Files which would be lost if the dataset was replaced
    """
    unknown = []
    for path in sorted(dataset_path.rglob("*")):
        if path.is_dir() and not path.is_symlink():
            continue

        parts = path.relative_to(dataset_path).parts
        if parts == ("data.yaml",):
            continue
        # YOLO's label caches, e.g. labels/train.cache
        if len(parts) == 2 and parts[0] == "labels" and path.suffix == ".cache":
            continue
        # Copies of generated files, e.g. images/train/image_000000.png
        if len(parts) == 3 and parts[1] in SPLIT_NAMES:
            source = {"images": images_path, "labels": labels_path}.get(parts[0])
            if source is not None and (source / path.name).exists():
                continue

        unknown.append(path)
    return unknown

def check_dataset(dataset_path: Path, classes: list[str]) -> None:
    """
    Checks that a dataset is safe to train on

    Args:
        dataset_path (Path): Path to the root dataset folder
        classes (list[str]): List of class names in order.

    Raises:
        ValueError: If an image is in two splits, has no label, or a label has an unknown class ID
    """
    seen = {}
    for split in SPLIT_NAMES:
        for img_path in sorted((dataset_path / "images" / split).iterdir()):
            if img_path.name in seen:
                raise ValueError(f"{img_path.name} is in both '{seen[img_path.name]}' and '{split}'")
            seen[img_path.name] = split

            lbl_path = dataset_path / "labels" / split / (img_path.stem + ".txt")
            if not lbl_path.exists():
                raise ValueError(f"No label in the '{split}' split for {img_path.name}")

            for line in lbl_path.read_text().splitlines():
                if not line.strip():
                    continue
                class_id = line.split()[0]
                if not class_id.isdecimal() or int(class_id) >= len(classes):
                    raise ValueError(f"{lbl_path.name} has class ID '{class_id}', but the class list only has {len(classes)} classes")

def build_dataset(train_ratio: float,
                  test_ratio: float,
                  val_ratio: float,
                  images_path: Path,
                  labels_path: Path,
                  classes: list[str],
                  dataset_path: Path = Path("dataset")) -> dict[str, list[Path]]:
    """
    Builds the split dataset from scratch, replacing the previous one only once the new one is complete

    Args:
        train_ratio (float): Ratio of the train split (Between 0 and 1)
        test_ratio (float): Ratio of the test split (Between 0 and 1)
        val_ratio (float): Ratio of the validation split (Between 0 and 1)
        images_path (Path): Path to the images
        labels_path (Path): Path to the labels
        classes (list[str]): List of class names in order.
        dataset_path (Path): Path to the root dataset folder

    Returns:
        dict[str, list[Path]]: A dictionary with keys 'train', 'test' and 'val' denoting each split's files' list.
    """
    tmp_path = dataset_path.with_name(dataset_path.name + ".tmp")
    old_path = dataset_path.with_name(dataset_path.name + ".old")

    if old_path.exists():
        raise ValueError(f"'{old_path}' is left over from an interrupted run and may be the only good copy. "
                         f"Rename it to '{dataset_path}' or delete it, then try again.")

    unknown = find_unknown_files(dataset_path, images_path, labels_path)
    if unknown:
        raise ValueError(f"'{dataset_path}' contains files which are not in '{images_path}' or '{labels_path}' "
                         f"and would be lost. Move them elsewhere first: {_format_names(unknown)}")

    splits = split_images(train_ratio=train_ratio,
                          test_ratio=test_ratio,
                          val_ratio=val_ratio,
                          images_path=images_path,
                          labels_path=labels_path)

    # Build and check the new dataset without touching the current one
    if tmp_path.exists():
        shutil.rmtree(tmp_path)
    create_dataset_paths(tmp_path)
    copy_dataset_contents(dataset_path=tmp_path, splits=splits, labels_path=labels_path)
    create_yolo_yaml(classes=classes, dataset_path=tmp_path)
    check_dataset(tmp_path, classes)

    # Swap the new dataset in
    if dataset_path.exists():
        dataset_path.rename(old_path)
        try:
            tmp_path.rename(dataset_path)
        except OSError:
            old_path.rename(dataset_path)
            raise
        shutil.rmtree(old_path)
    else:
        tmp_path.rename(dataset_path)

    return splits
