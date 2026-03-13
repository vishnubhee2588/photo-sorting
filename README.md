# Photo Sorter

A Python utility to automatically copy and organize photos from your SD card to your Mac, with intelligent tracking and date-based organization.

## Features

- **Smart Tracking**: Only copies new images since the last run
- **Date-Based Organization**: Automatically sorts photos into folders named `yyyy_mm_dd` based on creation date
- **EXIF Support**: Reads image creation date from EXIF metadata when available
- **Multiple Formats**: Supports `.jpg`, `.jpeg`, and `.cr2` file formats
- **Logging**: Detailed logs for debugging and tracking operations

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configuration

The script uses these default paths. Edit `photo_sorter.py` if you need to change them:

- **SD Card**: `/Volumes/EOS_DIGITAL`
- **Target**: `/Volumes/Photos/ChinnuSLR`
- **Metadata File**: `~/.photo_sorter_metadata.json`
- **Log File**: `~/.photo_sorter.log`

## Usage

### Manual Run

```bash
python photo_sorter.py
```

### Schedule with Cron (Optional)

To run automatically when you insert your SD card, you can set up a cron job:

```bash
crontab -e
```

Add (runs every 30 minutes):
```
*/30 * * * * /usr/bin/python3 /Users/chinnu/Documents/agentic-learning/photo-sorting/photo_sorter.py
```

Or use a launchd agent for the same purpose (macOS native approach).

## How It Works

1. **Load Metadata**: Reads the last copied image's timestamp from `~/.photo_sorter_metadata.json`
   - If metadata file doesn't exist, scans the target directory to discover the last image already downloaded
   - This allows recovery if the metadata file is lost
2. **Scan SD Card**: Recursively scans `/Volumes/EOS_DIGITAL` for new images (`.jpg`, `.cr2`)
3. **Get Creation Date**: Extracts creation date from EXIF data (or file modification time as fallback)
4. **Organize**: Creates date-based folders in `yyyy_mm_dd` format at the target location
5. **Copy**: Copies only new images to the appropriate date folder
6. **Track**: Updates metadata file with the last copied image's info

## Output

Folders are created with this structure:
```
/Volumes/Photos/ChinnuSLR/
├── 2026_03_10/
│   ├── IMG_0001.jpg
│   └── IMG_0002.cr2
├── 2026_03_11/
│   └── IMG_0003.jpg
└── 2026_03_12/
    └── IMG_0004.cr2
```

## Logs

Check the log file for detailed information:
```bash
tail -f ~/.photo_sorter.log
```

## Troubleshooting

- **SD card not found**: Ensure your SD card is mounted and accessible
- **Target path not found**: Create the target directory manually or check permissions
- **EXIF date issues**: The script falls back to file modification time if EXIF is unavailable

## Reset Tracking

To start fresh and copy all images (not just new ones):
```bash
rm ~/.photo_sorter_metadata.json
```

Then run the script again.
