| Token | Description |
|-------|-------------|
| `{{ aspect_ratio }}` | Aspect ratio (2.40:1) |
| `{{ audio_spectrum }}` | Picture of the frequencies in the first audio track, uploaded with the screenshots; only made when a template has it |
| `{{ bdinfo_full }}` | Full BDInfo report of the selected playlist (Blu-ray) |
| `{{ bdinfo_summary }}` | BDInfo quick summary of the selected playlist (Blu-ray) |
| `{{ chapter_type }}` | Chapter type (Named / Numbered (1 - 10) / Tagged) |
| `{{ duration_detailed }}` | Duration (02:14:34.065) |
| `{{ duration_long }}` | Duration (2 h 14 min 34 s 65 ms) |
| `{{ duration_milliseconds }}` | Duration in milliseconds (8469985859) |
| `{{ duration_short }}` | Duration (2 h 14 min) |
| `{{ dv_graph }}` | Picture of the brightness Dolby Vision gives each frame, for HEVC video that has it (needs dovi_tool) |
| `{{ dv_target_displays }}` | Displays the Dolby Vision trims are for (100-nit / 600-nit / 1000-nit) |
| `{{ dvd_ifo_mediainfo }}` | MediaInfo of the main title set's IFO (DVD) |
| `{{ dvd_vob_mediainfo }}` | MediaInfo of the main title set's first VOB (DVD) |
| `{{ encode_logs }}` | Encode logs supplied by plugins or edited during pre-upload review |
| `{{ episode_mediainfo }}` | Synopsis of all episodes mediainfo |
| `{{ episode_metadata }}` | Synopsis of all episodes metadata |
| `{{ episode_metadata_mediainfo }}` | Synopsis of all episodes metadata + mediainfo |
| `{{ file_size }}` | File size (7.89 GiB) |
| `{{ file_size_bytes }}` | File size in bytes (8469985859) |
| `{{ format_profile }}` | Format Profile (Main@L4) |
| `{{ hdr10plus_graph }}` | Picture of the brightness HDR10+ gives each frame, for HEVC video that has it (needs hdr10plus_tool) |
| `{{ hdr_format }}` | HDR formats in full, as MediaInfo has them |
| `{{ imdb_url }}` | Full IMDb URL (https://www.imdb.com/title/tt.../) |
| `{{ is_anime }}` | Returns 'Anime' if the release is anime |
| `{{ mastering_display_luminance }}` | Mastering display luminance (min: 0.0001 cd/m2, max: 1000 cd/m2) |
| `{{ mastering_display_primaries }}` | Mastering display color primaries (Display P3/BT.2020) |
| `{{ max_cll }}` | Maximum content light level in cd/m2 (1015) |
| `{{ max_fall }}` | Maximum frame-average light level in cd/m2 (214) |
| `{{ media_file }}` | Media filename with extension |
| `{{ media_file_no_ext }}` | Media filename without extension |
| `{{ media_info }}` | Mediainfo output with filepath cleansed |
| `{{ media_info_short }}` | Shortened Mediainfo output with filepath cleansed |
| `{{ media_type }}` | Media type (Movie/Series) |
| `{{ plot }}` | Plot/overview text (already follows the selected TMDB language) |
| `{{ program_info }}` | Program and version |
| `{{ proper }}` | Returns 'PROPER' if proper was detected |
| `{{ proper_n }}` | Proper and proper number if exists (PROPER2) |
| `{{ proper_reason }}` | Reason for PROPER if provided |
| `{{ release_notes }}` | Special token that is optionally applied for each job process |
| `{{ repack }}` | Returns 'REPACK' if repack was detected |
| `{{ repack_n }}` | Repack and repack number if exists (REPACK2) |
| `{{ repack_reason }}` | Reason for REPACK if provided |
| `{{ screen_shots }}` | Screenshots |
| `{{ screen_shots_comparison }}` | Screenshots in comparison mode (raw URLs only; user must add comparison tags) |
| `{{ screen_shots_even_obj }}` | Even screenshot objects in a list with both obj.url and obj.medium_url (both are not guaranteed) |
| `{{ screen_shots_even_str }}` | Even screenshot URLs as strings (medium_url if available, else url) |
| `{{ screen_shots_odd_obj }}` | Odd screenshot URLs in a list with both obj.url and obj.medium_url (both are not guaranteed) |
| `{{ screen_shots_odd_str }}` | Odd screenshot URLs as strings (medium_url if available, else url) |
| `{{ shared_with }}` | Shared with NfoForge and its version |
| `{{ shared_with_bbcode }}` | Shared with NfoForge and its version (hyperlink) |
| `{{ shared_with_html }}` | Shared with NfoForge and its version (hyperlink) |
| `{{ source_file }}` | Source filename with extension |
| `{{ source_file_no_ext }}` | Source filename without extension |
| `{{ subtitle_s }}` | English, French, ... |
| `{{ tmdb_url }}` | Full TMDB URL, /movie/ or /tv/ path depending on media type |
| `{{ total_episodes }}` | Total episodes the series has (not in this release) |
| `{{ total_seasons }}` | Total seasons the series has (not in this release) |
| `{{ video_bit_rate }}` | Average video bit-rate in kbps (9975 kbps) |
| `{{ video_bit_rate_num_only }}` | Average video bit-rate in kbps, numbers only (9975) |
| `{{ video_frame_rate }}` | FPS (23.976) |
| `{{ video_height }}` | Video height (1080) |
| `{{ video_width }}` | Video width (1920) |
