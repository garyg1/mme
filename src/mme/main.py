import sys
import os
import shutil
import subprocess
from pathlib import Path


def find_project_directory():
    """Locate the MME source project."""

    cwd = Path.cwd()

    if (cwd / "pyproject.toml").is_file():
        return cwd

    for parent in cwd.parents:
        if (parent / "pyproject.toml").is_file():
            return parent

    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file():
            return parent

    return None


def get_directories():
    data_home = Path(
        os.environ.get(
            "XDG_DATA_HOME",
            Path.home() / ".local/share",
        )
    )

    config_home = Path(
        os.environ.get(
            "XDG_CONFIG_HOME",
            Path.home() / ".config",
        )
    )

    return {
        "app": data_home / "mme",
        "config": config_home / "mme",
        "desktop": data_home / "applications/mme.desktop",
        "icon": data_home / "icons/hicolor/scalable/apps/mme.svg",
        "launcher": Path.home() / ".local/bin/mme",
        "applications": data_home / "applications",
    }


def install_application():
    """Install or update MME."""

    print("Installing Music Metadata Editor...\n")

    project_dir = find_project_directory()

    if project_dir is None:
        print("Error: Cannot locate the MME source project.")
        print("Run from the source directory:")
        print("  cd ~/git/mme")
        print("  mme --install")
        return 1

    if not (project_dir / "src" / "mme").is_dir():
        print("Error: src/mme package directory not found.")
        return 1

    print(f"Source: {project_dir}")

    dirs = get_directories()

    app_dir = dirs["app"]
    venv_dir = app_dir / ".venv"
    venv_python = venv_dir / "bin/python"

    for directory in (
        app_dir,
        dirs["config"],
        dirs["applications"],
        dirs["icon"].parent,
        dirs["launcher"].parent,
    ):
        directory.mkdir(parents=True, exist_ok=True)

    if not venv_python.exists():
        print("\nCreating virtual environment...")

        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "venv",
                str(venv_dir),
            ]
        )

        if result.returncode:
            return result.returncode

    print("\nInstalling Python package...")

    result = subprocess.run(
        [
            str(venv_python),
            "-m",
            "pip",
            "install",
            "--upgrade",
            str(project_dir),
        ]
    )

    if result.returncode:
        return result.returncode

    print("\nVerifying installation...")

    result = subprocess.run(
        [
            str(venv_python),
            "-c",
            "import mme; import PySide6; import mutagen",
        ]
    )

    if result.returncode:
        return result.returncode

    # Launcher
    dirs["launcher"].write_text(
        f"""#!/bin/sh
exec "{venv_python}" -m mme "$@"
""",
        encoding="utf-8",
    )

    dirs["launcher"].chmod(0o755)

    # Icon
    dirs["icon"].write_text(
        """<svg xmlns="http://www.w3.org/2000/svg"
     width="128" height="128" viewBox="0 0 128 128">
  <rect x="8" y="8" width="112" height="112" rx="24"
        fill="#2563a6"/>
  <path d="M39 83V43h9l16 21 16-21h9v40H78V59L64 77 50 59v24z"
        fill="#ffffff"/>
  <circle cx="96" cy="95" r="17" fill="#f5c542"/>
  <path d="M91 87v13l11-7z" fill="#263238"/>
</svg>
""",
        encoding="utf-8",
    )

    # KDE desktop entry
    dirs["desktop"].write_text(
        f"""[Desktop Entry]
Version=1.0
Type=Application
Name=Music Metadata Editor (MME)
GenericName=Audio Metadata Editor
Comment=Edit and organize music metadata
Exec={dirs["launcher"]}
TryExec={dirs["launcher"]}
Icon=mme
Terminal=false
Categories=AudioVideo;Audio;Utility;
Keywords=music;audio;metadata;artist;album;genre;tags;
StartupNotify=true
""",
        encoding="utf-8",
    )

    dirs["desktop"].chmod(0o644)

    # Refresh desktop database
    update_database = shutil.which("update-desktop-database")

    if update_database:
        subprocess.run(
            [update_database, str(dirs["applications"])],
            check=False,
        )

    # FFmpeg check
    print("\nChecking FFmpeg...")

    ffmpeg = shutil.which("ffmpeg")

    if not ffmpeg:
        print("WARNING: FFmpeg is not installed.")
    else:
        result = subprocess.run(
            [ffmpeg, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
        )

        if "libopus" in result.stdout:
            print("FFmpeg libopus support: OK")
        else:
            print("WARNING: FFmpeg does not support libopus.")

    print("\nInstallation successful!")
    print(f"Application: {app_dir}")
    print(f"Configuration: {dirs['config']}")
    print(f"Launcher: {dirs['launcher']}")
    print("\nLaunch using: mme")

    return 0


def uninstall_application():
    """Remove MME while preserving user configuration."""

    dirs = get_directories()

    print("Uninstalling Music Metadata Editor...\n")

    print("The following will be removed:")
    print(f"  Application: {dirs['app']}")
    print(f"  Launcher:    {dirs['launcher']}")
    print(f"  Desktop:     {dirs['desktop']}")
    print(f"  Icon:        {dirs['icon']}")

    print("\nUser configuration will be preserved:")
    print(f"  {dirs['config']}")

    try:
        answer = input("\nContinue? [y/N]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\nCancelled.")
        return 1

    if answer not in ("y", "yes"):
        print("Uninstallation cancelled.")
        return 0

    # Remove installed application and virtual environment.
    if dirs["app"].exists():
        shutil.rmtree(dirs["app"])

    # Remove launcher.
    dirs["launcher"].unlink(missing_ok=True)

    # Remove KDE desktop entry.
    dirs["desktop"].unlink(missing_ok=True)

    # Remove icon.
    dirs["icon"].unlink(missing_ok=True)

    # Refresh KDE application database.
    update_database = shutil.which("update-desktop-database")

    if update_database and dirs["applications"].exists():
        subprocess.run(
            [update_database, str(dirs["applications"])],
            check=False,
        )

    print("\nMusic Metadata Editor has been uninstalled.")
    print("Configuration was preserved.")
    print(f"Configuration directory: {dirs['config']}")

    return 0


def main():
    if "--install" in sys.argv:
        sys.exit(install_application())

    if "--uninstall" in sys.argv:
        sys.exit(uninstall_application())

    from PySide6.QtWidgets import QApplication
    from .metadata_editor import MetadataEditor

    app = QApplication(sys.argv)
    app.setApplicationName("mme")
    app.setOrganizationName("MME")

    window = MetadataEditor()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
