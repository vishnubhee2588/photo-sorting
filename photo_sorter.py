#!/usr/bin/env python3
"""
Photo Sorter - Copy and organize photos from SD card to Mac
Tracks last downloaded image and sorts by creation date
"""

import os
import json
import shutil
import re
from pathlib import Path
from datetime import datetime
from PIL import Image
from PIL.ExifTags import TAGS
import logging

# Configuration
SD_CARD_PATH = Path("/Volumes/EOS_DIGITAL")
TARGET_PATH = Path("/Volumes/Photos/ChinnuSLR")
METADATA_FILE = Path.home() / ".photo_sorter_metadata.json"
IMAGE_FORMATS = {".jpg", ".jpeg", ".cr2"}
LOG_FILE = Path.home() / ".photo_sorter.log"

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def get_image_creation_date(image_path: Path) -> datetime:
    """
    Extract creation date from image EXIF data or file modification time.
    
    Args:
        image_path: Path to the image file
        
    Returns:
        datetime object of the image creation date
    """
    try:
        # Try to get EXIF date first (for jpg files)
        if image_path.suffix.lower() in {".jpg", ".jpeg"}:
            image = Image.open(image_path)
            exif_data = image._getexif()
            
            if exif_data:
                for tag_id, value in exif_data.items():
                    tag_name = TAGS.get(tag_id, tag_id)
                    # Look for DateTime Original (36867) or DateTime (306)
                    if tag_name in ["DateTime", "DateTime Original", "DateTimeOriginal"]:
                        return datetime.strptime(value, "%Y:%m:%d %H:%M:%S")
        
        # Fallback to file modification time
        mod_time = os.path.getmtime(image_path)
        return datetime.fromtimestamp(mod_time)
        
    except Exception as e:
        logger.warning(f"Error getting EXIF data for {image_path}: {e}")
        # Use file modification time as fallback
        mod_time = os.path.getmtime(image_path)
        return datetime.fromtimestamp(mod_time)


def extract_sequence_number(filename: str) -> int:
    """
    Extract sequence number from image filename (IMG_XXXX format).
    
    Args:
        filename: Image filename like IMG_0123.jpg
        
    Returns:
        Sequence number as integer, or 0 if not found
    """
    try:
        # Handle various formats: IMG_0123, img_0123, IMG_123, etc.
        name_without_ext = filename.rsplit('.', 1)[0]  # Remove extension
        parts = name_without_ext.split('_')
        
        if len(parts) >= 2:
            # Last part should be the number
            return int(parts[-1])
        else:
            # Try to extract numbers from the whole name
            numbers = re.findall(r'\d+', filename)
            if numbers:
                return int(numbers[-1])
    except (ValueError, IndexError):
        pass
    
    return 0


def find_last_image_in_target() -> dict:
    """
    Scan target directory to find the most recent image already downloaded.
    Used to initialize configs if metadata file doesn't exist.
    Considers both creation date and image sequence number.
    
    Returns:
        dict with "last_file", "last_date" and "last_sequence" keys, or None if target is empty
    """
    if not TARGET_PATH.exists():
        logger.info(f"Target directory doesn't exist yet: {TARGET_PATH}")
        return None
    
    try:
        latest_date = None
        latest_file = None
        latest_path = None
        latest_sequence = 0
        
        # Scan all date folders (yyyy_mm_dd format)
        for date_folder in sorted(TARGET_PATH.iterdir()):
            if not date_folder.is_dir():
                continue
            
            try:
                # Try to parse folder name as date
                folder_date = datetime.strptime(date_folder.name, "%Y_%m_%d")
            except ValueError:
                # Skip folders that don't match date format
                logger.debug(f"Skipping non-date folder: {date_folder.name}")
                continue
            
            # Find the latest file in this folder
            for image_file in sorted(date_folder.iterdir()):
                if image_file.is_file() and image_file.suffix.lower() in IMAGE_FORMATS:
                    file_mod_time = datetime.fromtimestamp(image_file.stat().st_mtime)
                    sequence_num = extract_sequence_number(image_file.name)
                    
                    # Update if this date is later, OR same date but higher sequence number
                    if latest_date is None or file_mod_time > latest_date or (file_mod_time == latest_date and sequence_num > latest_sequence):
                        latest_date = file_mod_time
                        latest_file = image_file.name
                        latest_path = str(image_file)
                        latest_sequence = sequence_num
        
        if latest_date:
            logger.info(f"Found last image in target: {latest_file} (date: {latest_date}, sequence: {latest_sequence})")
            return {
                "last_file": latest_path,
                "last_date": latest_date.isoformat(),
                "last_sequence": latest_sequence,
                "files_copied": 0
            }
        else:
            logger.info("Target directory is empty")
            return None
            
    except Exception as e:
        logger.error(f"Error scanning target directory: {e}")
        return None


def load_metadata() -> dict:
    """Load tracking metadata from JSON file, or discover it from target directory."""
    if METADATA_FILE.exists():
        try:
            with open(METADATA_FILE, 'r') as f:
                metadata = json.load(f)
                logger.info(f"Loaded metadata from file: last_file={metadata.get('last_file')}, sequence={metadata.get('last_sequence')}")
                return metadata
        except Exception as e:
            logger.error(f"Error loading metadata: {e}")
    
    # If metadata file doesn't exist, try to find it from target directory
    logger.info("Metadata file not found, scanning target directory for initial config...")
    discovered_metadata = find_last_image_in_target()
    
    if discovered_metadata:
        logger.info(f"Discovered initial config: {discovered_metadata}")
        return discovered_metadata
    
    # Default if nothing found
    logger.info("No previous state found, starting fresh")
    return {"last_file": None, "last_date": None, "last_sequence": 0, "files_copied": 0}


def save_metadata(metadata: dict):
    """Save tracking metadata to JSON file."""
    try:
        with open(METADATA_FILE, 'w') as f:
            json.dump(metadata, f, indent=2)
        logger.info(f"Metadata saved to {METADATA_FILE}")
    except Exception as e:
        logger.error(f"Error saving metadata: {e}")


def get_new_images(last_date: str = None, last_sequence: int = 0) -> list:
    """
    Get list of new images from SD card that haven't been copied yet.
    Filters by both creation date and image sequence number (IMG_XXXX pattern).
    
    Args:
        last_date: Last copied file's date as ISO format string
        last_sequence: Last copied file's sequence number
        
    Returns:
        List of (Path, datetime, sequence) tuples for new images
    """
    if not SD_CARD_PATH.exists():
        logger.error(f"SD card path not found: {SD_CARD_PATH}")
        return []
    
    new_images = []
    last_datetime = None
    
    if last_date:
        try:
            last_datetime = datetime.fromisoformat(last_date)
        except ValueError:
            logger.warning(f"Invalid last_date format: {last_date}")
    
    logger.info(f"Scanning SD card: {SD_CARD_PATH}")
    logger.info(f"Filtering by: date > {last_datetime}, sequence > {last_sequence}")
    
    # Recursively scan for image files
    for image_path in SD_CARD_PATH.rglob("*"):
        if image_path.is_file() and image_path.suffix.lower() in IMAGE_FORMATS:
            creation_date = get_image_creation_date(image_path)
            sequence_num = extract_sequence_number(image_path.name)
            
            # Include image if:
            # 1. Creation date is newer than last, OR
            # 2. Same creation date but higher sequence number
            include_image = False
            
            if last_datetime is None:
                # No previous images, include all
                include_image = True
            elif creation_date > last_datetime:
                # Newer date, include it
                include_image = True
            elif creation_date == last_datetime and sequence_num > last_sequence:
                # Same date but newer sequence, include it
                include_image = True
            
            if include_image:
                new_images.append((image_path, creation_date, sequence_num))
                logger.info(f"Found new image: {image_path.name} (date: {creation_date}, sequence: {sequence_num})")
    
    # Sort by creation date, then by sequence number
    new_images.sort(key=lambda x: (x[1], x[2]))
    logger.info(f"Found {len(new_images)} new images to copy")
    
    return new_images


def copy_images(images: list) -> tuple:
    """
    Copy images to target location, sorted by creation date and sequence.
    
    Args:
        images: List of (Path, datetime, sequence) tuples
        
    Returns:
        Tuple of (count, last_file, last_date, last_sequence)
    """
    if not images:
        logger.info("No new images to copy")
        return 0, None, None, 0
    
    # Create target directory if it doesn't exist
    TARGET_PATH.mkdir(parents=True, exist_ok=True)
    
    copied_count = 0
    last_image = None
    last_date = None
    last_sequence = 0
    
    for image_path, creation_date, sequence_num in images:
        try:
            # Create folder with yyyy_mm_dd format
            folder_name = creation_date.strftime("%Y_%m_%d")
            target_folder = TARGET_PATH / folder_name
            target_folder.mkdir(parents=True, exist_ok=True)
            
            # Copy file
            target_file = target_folder / image_path.name
            shutil.copy2(image_path, target_file)
            
            logger.info(f"Copied: {image_path.name} (seq: {sequence_num}) -> {target_folder}")
            
            copied_count += 1
            last_image = str(image_path)
            last_date = creation_date.isoformat()
            last_sequence = sequence_num
            
        except Exception as e:
            logger.error(f"Error copying {image_path}: {e}")
            continue
    
    return copied_count, last_image, last_date, last_sequence


def main():
    """Main execution function."""
    logger.info("=" * 60)
    logger.info("Starting Photo Sorter")
    logger.info("=" * 60)
    
    try:
        # Load metadata
        metadata = load_metadata()
        logger.info(f"Previous state - Files copied: {metadata['files_copied']}, Last file: {metadata.get('last_file')}, Sequence: {metadata.get('last_sequence', 0)}")
        
        # Get new images (pass both date and sequence)
        new_images = get_new_images(
            metadata.get("last_date"),
            metadata.get("last_sequence", 0)
        )
        
        # Copy images
        if new_images:
            copied_count, last_image, last_date, last_sequence = copy_images(new_images)
            
            # Update metadata
            metadata["files_copied"] += copied_count
            metadata["last_file"] = last_image
            metadata["last_date"] = last_date
            metadata["last_sequence"] = last_sequence
            save_metadata(metadata)
            
            logger.info(f"Successfully copied {copied_count} images (last sequence: {last_sequence})")
        else:
            logger.info("No new images found to copy")
        
        logger.info("=" * 60)
        logger.info("Photo Sorter completed successfully")
        logger.info("=" * 60)
        
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    main()
