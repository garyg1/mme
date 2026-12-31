import os
import re
import shutil
import tempfile
import subprocess
from pathlib import Path

from mutagen import File as MutagenFile

SUPPORTED_FORMATS = {
    ".mp3",
    ".flac",
    ".ogg",
    ".oga",
    ".opus",
    ".mka",
    ".m4a",
    ".mp4",
    ".aac",
    ".wav",
    ".aiff",
    ".aif",
    ".wma",
    ".wv",
    ".ape",
    ".mpc",
}

OPUS_BITRATE = "128k"


def find_audio_files(folder):
    """Recursively find supported audio files."""

    files = []

    for root, dirs, filenames in os.walk(
        folder,
        onerror=lambda error: None,
    ):
        dirs[:] = [name for name in dirs if not (Path(root) / name).is_symlink()]

        for filename in filenames:
            path = Path(root) / filename

            if path.suffix.lower() in SUPPORTED_FORMATS:
                files.append(path)

    return sorted(files, key=lambda p: str(p).lower())


def read_metadata(path):
    """Return artist, album and genre."""

    try:
        audio = MutagenFile(str(path), easy=True)

        if audio is None or audio.tags is None:
            return "", "", ""

        def get_value(field):
            values = audio.tags.get(field, [])
            return str(values[0]) if values else ""

        return (
            get_value("artist"),
            get_value("album"),
            get_value("genre"),
        )

    except Exception:
        return "", "", ""


def unique_opus_path(wav_path):
    """Find an unused Opus filename."""

    target = wav_path.with_suffix(".opus")

    if not target.exists():
        return target

    counter = 2

    while True:
        target = wav_path.with_name(f"{wav_path.stem} ({counter}).opus")

        if not target.exists():
            return target

        counter += 1


def convert_wav_to_opus(wav_path, artist, album, genre):
    """
    Convert WAV to Opus using FFmpeg.

    The original WAV is removed only after the Opus
    file has been successfully created and verified.
    """

    ffmpeg = shutil.which("ffmpeg")

    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add it to PATH.")

    wav_path = Path(wav_path)
    target = unique_opus_path(wav_path)

    fd, temp_name = tempfile.mkstemp(
        suffix=".opus",
        prefix=".mme_conversion_",
        dir=str(wav_path.parent),
    )

    os.close(fd)

    temp_path = Path(temp_name)
    temp_path.unlink()

    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(wav_path),
        "-map",
        "0:a:0",
        "-map_metadata",
        "0",
        "-vn",
        "-c:a",
        "libopus",
        "-b:a",
        OPUS_BITRATE,
    ]

    if artist:
        command.extend(["-metadata", f"artist={artist}"])

    if album:
        command.extend(["-metadata", f"album={album}"])

    if genre:
        command.extend(["-metadata", f"genre={genre}"])

    command.append(str(temp_path))

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "FFmpeg conversion failed.")

        if not temp_path.exists() or temp_path.stat().st_size == 0:
            raise RuntimeError("FFmpeg produced no valid output.")

        converted = MutagenFile(str(temp_path))

        if converted is None:
            raise RuntimeError("Could not verify the converted Opus file.")

        # Publish without overwriting an existing file.
        os.link(temp_path, target)

        try:
            wav_path.unlink()
        except OSError:
            target.unlink(missing_ok=True)
            raise

        return target

    finally:
        temp_path.unlink(missing_ok=True)


def safe_folder_name(value):
    """Make metadata safe for use as a folder name."""

    value = str(value).strip()

    if not value:
        return "Unknown"

    value = re.sub(
        r'[<>:"/\\|?*\x00-\x1f]',
        "_",
        value,
    )

    value = value.rstrip(" .")

    if not value:
        return "Unknown"

    reserved = {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }

    if value.upper() in reserved:
        value = "_" + value

    return value


def move_without_overwriting(source, destination):
    """
    Move a file without replacing an existing destination.

    Uses a hard link on the same filesystem and a temporary
    copy for cross-filesystem moves.
    """

    source = Path(source)
    destination = Path(destination)

    if destination.exists():
        raise FileExistsError(f"Destination already exists: {destination}")

    try:
        os.link(source, destination)
        source.unlink()
        return

    except OSError:
        if destination.exists():
            raise FileExistsError(f"Destination already exists: {destination}")

    fd, temp_name = tempfile.mkstemp(
        prefix=".mme_move_",
        dir=str(destination.parent),
    )

    os.close(fd)
    temp_path = Path(temp_name)

    try:
        shutil.copy2(source, temp_path)

        # Atomic publication without replacing an existing file.
        os.link(temp_path, destination)

        source.unlink()

    finally:
        temp_path.unlink(missing_ok=True)


def normalize_folder_structure(root_folder):
    from pathlib import Path
    import shutil

    root = Path(root_folder)

    moved = 0
    skipped = 0
    errors = []

    files = find_audio_files(root)

    for source in files:
        try:
            from .metadata_editor import get_metadata

            artist, album, genre = get_metadata(source)

            genre = genre.strip() or "Unknown"
            artist = artist.strip() or "Unknown"
            album = album.strip() or "Unknown"

            def safe_name(value):
                return "".join(
                    "_" if char in '<>:"/\\|?*' else char
                    for char in value
                ).strip(" .") or "Unknown"

            destination_dir = (
                root
                / safe_name(genre)
                / safe_name(artist)
                / safe_name(album)
            )

            destination_dir.mkdir(
                parents=True,
                exist_ok=True,
            )

            destination = destination_dir / source.name

            if destination.exists():
                skipped += 1
                continue

            if source.resolve() == destination.resolve():
                skipped += 1
                continue

            shutil.move(
                str(source),
                str(destination),
            )

            moved += 1

        except Exception as exc:
            skipped += 1
            errors.append(f"{source.name}: {exc}")

    # Remove empty directories recursively.
    # Process deepest directories first.
    directories = sorted(
        (
            path for path in root.rglob("*")
            if path.is_dir()
        ),
        key=lambda path: len(path.parts),
        reverse=True,
    )

    for directory in directories:
        try:
            directory.rmdir()
        except OSError:
            pass

    return moved, skipped, errors