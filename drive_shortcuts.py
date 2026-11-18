"""Backward-compatible import path; drive shortcuts now live in config.py."""
from config import (decode_mount_path, parse_mountinfo, is_user_volume, volume_labels,
                    mounted_volumes, discover_volumes, validate_folder_path, combine_shortcuts)
