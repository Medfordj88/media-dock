"""Offline, deterministic checks for volume discovery and pinned folders."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import config as ds


class DriveShortcutsTests(unittest.TestCase):
    def test_read_mountinfo_handles_spaces_and_optional_fields(self):
        mountinfo = (
            '52 24 8:17 / /media/john/My\\040Drive rw,nosuid shared:12 - exfat /dev/sdb1 rw\n'
            '53 24 0:54 / /mnt/media rw,relatime - cifs //nas/media rw\n'
        )
        records = ds.parse_mountinfo(mountinfo)
        self.assertEqual(records[0], {"path": "/media/john/My Drive", "source": "/dev/sdb1", "fstype": "exfat"})
        self.assertEqual(records[1]["fstype"], "cifs")

    def test_user_volume_filter_excludes_system_mounts(self):
        home = Path('/home/john')
        cases = [
            ('/', 'ext4', False), ('/boot/efi', 'vfat', False),
            ('/var/lib/docker/volumes/a', 'ext4', False),
            ('/proc', 'ext4', False), ('/run/user/1000/cache', 'ext4', False),
            ('/media/john/Movies', 'ext4', True),
            ('/mnt/music', 'ntfs3', True), ('/srv/plex', 'btrfs', True),
            ('/home/john/Archive', 'xfs', True), ('/mnt/nas', 'cifs', True),
            ('/run/user/1000/gvfs', 'fuse.gvfsd-fuse', False),
            ('/tmp/overlay', 'overlay', False),
        ]
        for path, fstype, expected in cases:
            with self.subTest(path=path):
                self.assertEqual(ds.is_user_volume({'path': path, 'fstype': fstype}, home), expected)

    def test_dedupes_mount_and_pin_and_keeps_offline_pin(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            (home / 'Downloads').mkdir()
            (home / 'Music Drive').mkdir()
            items = ds.combine_shortcuts([
                {'id': 'my-music', 'name': 'Music Library', 'path': str(home / 'Music Drive')},
                {'id': 'backup', 'name': 'Offsite Backup', 'path': '/mnt/backup-drive-that-is-unavailable'},
            ], [{'name': 'Auto volume', 'kind': 'drive', 'path': str(home / 'Music Drive'), 'available': True}], home)
            target = [x for x in items if x['path'] == str(home / 'Music Drive')]
            self.assertEqual(len(target), 1)
            self.assertEqual(target[0]['name'], 'Music Library')
            self.assertTrue(target[0]['pinned'])
            backup = next(x for x in items if x['name'] == 'Offsite Backup')
            self.assertFalse(backup['available'])
            self.assertEqual([x["name"] for x in items], ["Music Library", "Offsite Backup"])
            self.assertFalse(any(x["path"] in (str(home), str(home / "Downloads"), "/") for x in items))

    def test_plex_mount_names_and_generic_labels(self):
        self.assertEqual(ds.preferred_volume_name("/mnt/plexmedia", "New Volume"), "Plex Media 1")
        self.assertEqual(ds.preferred_volume_name("/mnt/plexmedia2", "plexmedia2"), "Plex Media 2")
        self.assertEqual(ds.preferred_volume_name("/mnt/other", "New Volume"), "other")
        self.assertEqual(ds.preferred_volume_name("/mnt/Archive", "Backup Disk"), "Backup Disk")

    def test_validates_paths(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(ds.validate_folder_path(td), td)
            for bad in ('relative/folder', '', '/path/that/does/not/exist/1234'):
                with self.subTest(value=bad), self.assertRaises(ValueError):
                    ds.validate_folder_path(bad)
            self.assertEqual(ds.validate_folder_path('/mnt/disconnected', require_exists=False), '/mnt/disconnected')

    def test_mounted_volume_detection_labels_and_network(self):
        with tempfile.TemporaryDirectory() as td:
            first = Path(td) / 'My USB Drive'
            second = Path(td) / 'NAS'
            first.mkdir(); second.mkdir()
            source = f'23 1 8:1 / {str(first).replace(" ", "\\040")} rw - exfat /dev/sdb1 rw\n'
            source += f'24 1 0:2 / {second} rw - cifs //host/share rw\n'
            with patch.object(ds, 'is_user_volume', return_value=True):
                items = ds.mounted_volumes(source, Path('/home/test'), {str(first): 'USB Files'})
            self.assertEqual(len(items), 2)
            self.assertTrue(any(i['name'] == 'USB Files' and i['kind'] == 'drive' for i in items))
            self.assertTrue(any(i['name'] == 'NAS' and i['kind'] == 'network' for i in items))


if __name__ == '__main__':
    unittest.main()
