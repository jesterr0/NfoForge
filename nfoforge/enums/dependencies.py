from enum import auto as auto_enum
from typing import override

from nfoforge.enums import CaseInsensitiveEnum


class Dependencies(CaseInsensitiveEnum):
    FFMPEG = auto_enum()
    FFPROBE = auto_enum()
    FRAME_FORGE = auto_enum()
    MKBRR = auto_enum()
    BDINFO = auto_enum()
    DOVI_TOOL = auto_enum()
    HDR10PLUS_TOOL = auto_enum()
    RCLONE = auto_enum()

    @override
    def __str__(self) -> str:
        dep_map = {
            Dependencies.FFMPEG: "FFMPEG",
            Dependencies.FFPROBE: "FFPROBE",
            Dependencies.FRAME_FORGE: "FrameForge",
            Dependencies.MKBRR: "mkbrr",
            Dependencies.BDINFO: "BDInfo",
            Dependencies.DOVI_TOOL: "dovi_tool",
            Dependencies.HDR10PLUS_TOOL: "hdr10plus_tool",
            Dependencies.RCLONE: "rclone",
        }
        return dep_map[self]

    def dep_map(self) -> dict[str, str]:
        dep_map = {
            Dependencies.FFMPEG: {
                "cfg_var": "ffmpeg",
                "app_folder": "ffmpeg",
                "executable": "ffmpeg",
            },
            Dependencies.FFPROBE: {
                "cfg_var": "ffprobe",
                "app_folder": "ffprobe",
                "executable": "ffprobe",
            },
            Dependencies.FRAME_FORGE: {
                "cfg_var": "frame_forge",
                "app_folder": "frame_forge",
                "executable": "frameforge",
            },
            Dependencies.MKBRR: {
                "cfg_var": "mkbrr",
                "app_folder": "mkbrr",
                "executable": "mkbrr",
            },
            Dependencies.BDINFO: {
                "cfg_var": "bdinfo",
                "app_folder": "bdinfo-rs",
                "executable": "bdinfo-rs",
            },
            Dependencies.DOVI_TOOL: {
                "cfg_var": "dovi_tool",
                "app_folder": "dovi_tool",
                "executable": "dovi_tool",
            },
            Dependencies.HDR10PLUS_TOOL: {
                "cfg_var": "hdr10plus_tool",
                "app_folder": "hdr10plus_tool",
                "executable": "hdr10plus_tool",
            },
            Dependencies.RCLONE: {
                "cfg_var": "rclone",
                "app_folder": "rclone",
                "executable": "rclone",
            },
        }
        return dep_map[self]
