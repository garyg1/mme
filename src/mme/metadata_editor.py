
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QPushButton,
    QLabel,
    QLineEdit,
    QFileDialog,
    QMessageBox,
    QSplitter,
    QHeaderView,
    QAbstractItemView,
    QProgressDialog,
    QCheckBox,
)

from mutagen import File as MutagenFile

from .config import load_config, save_config
from .file_operations import (
    find_audio_files,
    read_metadata,
    convert_wav_to_opus,
    normalize_folder_structure,
)


APP_NAME = "Metadata Editor"


def read_mka_metadata(path):
    """Read MKA metadata using FFprobe."""

    ffprobe = shutil.which("ffprobe")

    if not ffprobe:
        raise RuntimeError("FFprobe is required for MKA files.")

    result = subprocess.run(
        [
            ffprobe,
            "-v", "quiet",
            "-show_entries", "format_tags",
            "-of", "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )

    import json

    data = json.loads(result.stdout)
    tags = data.get("format", {}).get("tags", {})

    tags = {
        key.lower(): value
        for key, value in tags.items()
    }

    def get_tag(name):
        value = tags.get(name, "")

        if isinstance(value, list):
            return str(value[0]) if value else ""

        return str(value) if value else ""

    return (
        get_tag("artist"),
        get_tag("album"),
        get_tag("genre"),
    )


def get_metadata(path):
    """Read metadata using the appropriate backend."""

    if Path(path).suffix.lower() == ".mka":
        return read_mka_metadata(path)

    return read_metadata(path)


class MetadataEditor(QMainWindow):

    def __init__(self):
        super().__init__()

        self.current_folder = None
        self.config = load_config()

        self.setWindowTitle(APP_NAME)
        self.resize(1100, 650)
        self.setMinimumSize(750, 450)

        self.build_ui()
        self.restore_inputs()

    # --------------------------------------------------
    # Configuration
    # --------------------------------------------------

    def restore_inputs(self):
        self.artist_input.setText(
            self.config.get("artist", "")
        )

        self.album_input.setText(
            self.config.get("album", "")
        )

        self.genre_input.setText(
            self.config.get("genre", "")
        )

    def save_inputs(self):
        try:
            save_config(
                self.artist_input.text(),
                self.album_input.text(),
                self.genre_input.text(),
            )

        except Exception as exc:
            QMessageBox.warning(
                self,
                "Configuration Error",
                str(exc),
            )

    # --------------------------------------------------
    # UI
    # --------------------------------------------------

    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(12, 12, 12, 12)

        toolbar = QHBoxLayout()

        self.open_button = QPushButton("Open Folder")
        self.open_button.setFixedHeight(36)
        self.open_button.clicked.connect(self.open_folder)

        self.folder_label = QLabel("No folder selected")
        self.folder_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )

        toolbar.addWidget(self.open_button)
        toolbar.addWidget(self.folder_label, 1)

        main_layout.addLayout(toolbar)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # LEFT: Audio table
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 8, 0)

        left_layout.addWidget(QLabel("Audio Files"))

        self.untagged_checkbox = QCheckBox(
            "Show untagged only"
        )

        self.untagged_checkbox.stateChanged.connect(
            self.filter_untagged
        )

        left_layout.addWidget(self.untagged_checkbox)

        self.table = QTableWidget()
        self.table.setColumnCount(4)

        self.table.setHorizontalHeaderLabels([
            "Filename",
            "Artist",
            "Album",
            "Genre",
        ])

        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )

        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )

        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)

        header = self.table.horizontalHeader()

        header.setSectionResizeMode(
            QHeaderView.ResizeMode.Interactive
        )

        header.setStretchLastSection(False)

        self.table.setColumnWidth(0, 350)
        self.table.setColumnWidth(1, 180)
        self.table.setColumnWidth(2, 180)
        self.table.setColumnWidth(3, 140)

        self.table.itemSelectionChanged.connect(
            self.selection_changed
        )

        left_layout.addWidget(self.table)

        # RIGHT: Metadata editor
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(12, 0, 0, 0)

        right_layout.addWidget(QLabel("Edit Metadata"))
        right_layout.addSpacing(15)

        right_layout.addWidget(QLabel("Artist"))

        self.artist_input = QLineEdit()
        self.artist_input.setPlaceholderText("Enter artist name")
        right_layout.addWidget(self.artist_input)

        right_layout.addSpacing(15)

        right_layout.addWidget(QLabel("Album"))

        self.album_input = QLineEdit()
        self.album_input.setPlaceholderText("Enter album name")
        right_layout.addWidget(self.album_input)

        right_layout.addSpacing(15)

        right_layout.addWidget(QLabel("Genre"))

        self.genre_input = QLineEdit()
        self.genre_input.setPlaceholderText("Enter genre")
        right_layout.addWidget(self.genre_input)

        right_layout.addSpacing(25)

        self.save_button = QPushButton("Save")
        self.save_button.setMinimumHeight(40)
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save_metadata)

        right_layout.addWidget(self.save_button)

        self.normalize_button = QPushButton(
            "Normalize Folder Structure"
        )

        self.normalize_button.setMinimumHeight(40)
        self.normalize_button.setEnabled(False)
        self.normalize_button.clicked.connect(
            self.normalize_folder
        )

        right_layout.addWidget(self.normalize_button)

        self.selection_label = QLabel("0 files selected")
        self.selection_label.setWordWrap(True)

        right_layout.addWidget(self.selection_label)
        right_layout.addStretch()

        info = QLabel(
            "Select one or more files on the left.\n\n"
            "Ctrl-click selects individual files.\n"
            "Shift-click selects a range.\n\n"
            "Only non-blank fields are updated.\n"
            "Blank fields preserve existing metadata.\n\n"
            "Show untagged only displays files missing "
            "Artist, Album, or Genre.\n\n"
            "Normalize organizes songs into:\n"
            "Genre / Artist / Album / Filename\n\n"
            "Missing metadata becomes Unknown.\n\n"
            "WAV files with incompatible tags are "
            "converted to Opus when saving.\n\n"
            "MKA metadata is handled using FFmpeg.\n\n"
            "Folder scanning includes subdirectories.\n\n"
            "Drag column borders to resize columns."
        )

        info.setWordWrap(True)
        info.setStyleSheet("color: palette(mid);")

        right_layout.addWidget(info)

        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([780, 320])

        main_layout.addWidget(splitter, 1)

        self.statusBar().showMessage("Ready")

        file_menu = self.menuBar().addMenu("&File")

        open_action = QAction("Open Folder...", self)
        open_action.setShortcut("Ctrl+O")
        open_action.triggered.connect(self.open_folder)

        file_menu.addAction(open_action)
        file_menu.addSeparator()

        exit_action = QAction("Exit", self)
        exit_action.setShortcut("Ctrl+Q")
        exit_action.triggered.connect(self.close)

        file_menu.addAction(exit_action)

    # --------------------------------------------------
    # Folder loading
    # --------------------------------------------------

    def open_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Audio Folder",
            str(Path.home()),
        )

        if folder:
            self.load_folder(folder)

    def load_folder(self, folder):
        folder_path = Path(folder)

        if not folder_path.is_dir():
            QMessageBox.warning(
                self,
                "Folder Error",
                f"Folder does not exist:\n{folder}",
            )
            return

        self.current_folder = folder_path

        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)

        files = find_audio_files(folder_path)

        for path in files:
            try:
                artist, album, genre = get_metadata(path)
            except Exception:
                artist, album, genre = "", "", ""

            row = self.table.rowCount()
            self.table.insertRow(row)

            filename_item = QTableWidgetItem(
                str(path.relative_to(folder_path))
            )

            filename_item.setData(
                Qt.ItemDataRole.UserRole,
                str(path),
            )

            self.table.setItem(row, 0, filename_item)
            self.table.setItem(
                row, 1, QTableWidgetItem(artist)
            )
            self.table.setItem(
                row, 2, QTableWidgetItem(album)
            )
            self.table.setItem(
                row, 3, QTableWidgetItem(genre)
            )

        self.table.setSortingEnabled(True)

        self.folder_label.setText(str(folder_path))
        self.normalize_button.setEnabled(True)

        self.filter_untagged()

        self.statusBar().showMessage(
            f"Loaded {self.table.rowCount()} audio files"
        )

        self.selection_changed()

    # --------------------------------------------------
    # Untagged filter
    # --------------------------------------------------

    def filter_untagged(self, *args):
        if not hasattr(self, "table"):
            return

        show_untagged = self.untagged_checkbox.isChecked()

        for row in range(self.table.rowCount()):
            missing_tag = any(
                not (
                    self.table.item(row, column).text().strip()
                    if self.table.item(row, column)
                    else ""
                )
                for column in (1, 2, 3)
            )

            self.table.setRowHidden(
                row,
                show_untagged and not missing_tag,
            )

    # --------------------------------------------------
    # Selection
    # --------------------------------------------------

    def selected_paths(self):
        rows = sorted({
            index.row()
            for index in self.table.selectionModel().selectedRows()
        })

        paths = []

        for row in rows:
            item = self.table.item(row, 0)

            if item:
                path = item.data(Qt.ItemDataRole.UserRole)

                if path:
                    paths.append(Path(path))

        return paths

    def selection_changed(self):
        paths = self.selected_paths()
        count = len(paths)

        self.selection_label.setText(
            f"{count} file{'s' if count != 1 else ''} selected"
        )

        self.save_button.setEnabled(count > 0)

        if not paths:
            return

        metadata = []

        for path in paths:
            try:
                metadata.append(get_metadata(path))
            except Exception:
                metadata.append(("", "", ""))

        artist = next(
            (item[0] for item in metadata if item[0].strip()),
            ""
        )

        album = next(
            (item[1] for item in metadata if item[1].strip()),
            ""
        )

        genre = next(
            (item[2] for item in metadata if item[2].strip()),
            ""
        )

        self.artist_input.setText(artist)
        self.album_input.setText(album)
        self.genre_input.setText(genre)

    # --------------------------------------------------
    # MKA metadata saving
    # --------------------------------------------------

    @staticmethod
    def save_mka_metadata(path, artist, album, genre):
        ffmpeg = shutil.which("ffmpeg")

        if not ffmpeg:
            raise RuntimeError(
                "FFmpeg is required to edit MKA files."
            )

        path = Path(path)

        fd, temp_name = tempfile.mkstemp(
            prefix=f".{path.stem}_",
            suffix=".mka",
            dir=str(path.parent),
        )

        os.close(fd)
        temp_path = Path(temp_name)

        try:
            command = [
                ffmpeg,
                "-hide_banner",
                "-loglevel", "error",
                "-y",
                "-i", str(path),
                "-map", "0",
                "-map_metadata", "0",
                "-c", "copy",
            ]

            if artist:
                command.extend([
                    "-metadata", f"artist={artist}"
                ])

            if album:
                command.extend([
                    "-metadata", f"album={album}"
                ])

            if genre:
                command.extend([
                    "-metadata", f"genre={genre}"
                ])

            command.append(str(temp_path))

            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
            )

            if result.returncode != 0:
                raise RuntimeError(
                    result.stderr.strip()
                    or "FFmpeg failed to update MKA metadata."
                )

            if (
                not temp_path.exists()
                or temp_path.stat().st_size == 0
            ):
                raise RuntimeError(
                    "FFmpeg produced an empty output file."
                )

            os.replace(temp_path, path)

        finally:
            if temp_path.exists():
                temp_path.unlink()

    # --------------------------------------------------
    # Metadata saving
    # --------------------------------------------------

    def save_metadata(self):
        paths = self.selected_paths()

        if not paths:
            return

        artist = self.artist_input.text().strip()
        album = self.album_input.text().strip()
        genre = self.genre_input.text().strip()

        self.save_inputs()

        if not any([artist, album, genre]):
            self.statusBar().showMessage(
                "No metadata changes requested.",
                5000,
            )
            return

        successful = 0
        converted_count = 0
        errors = []

        progress = QProgressDialog(
            "Preparing to save metadata...",
            None,
            0,
            len(paths),
            self,
        )

        progress.setWindowTitle("Saving Metadata")
        progress.setWindowModality(
            Qt.WindowModality.WindowModal
        )
        progress.setMinimumDuration(0)
        progress.setValue(0)
        progress.setAutoClose(False)
        progress.setAutoReset(False)

        for index, path in enumerate(paths, start=1):

            progress.setLabelText(
                f"Saving {index} of {len(paths)}:\n{path.name}"
            )

            progress.setValue(index - 1)
            QApplication.processEvents()

            try:
                if path.suffix.lower() == ".mka":
                    self.save_mka_metadata(
                        path,
                        artist,
                        album,
                        genre,
                    )

                    successful += 1

                else:
                    audio = MutagenFile(
                        str(path),
                        easy=True,
                    )

                    if audio is None:
                        raise ValueError(
                            "Unsupported audio format"
                        )

                    try:
                        if audio.tags is None:
                            if not hasattr(audio, "add_tags"):
                                raise ValueError(
                                    "This format cannot create tags"
                                )

                            audio.add_tags()

                        # Blank fields preserve existing tags.
                        if artist:
                            audio.tags["artist"] = [artist]

                        if album:
                            audio.tags["album"] = [album]

                        if genre:
                            audio.tags["genre"] = [genre]

                        audio.save()
                        successful += 1

                    except Exception as exc:
                        if (
                            path.suffix.lower() == ".wav"
                            and "not a frame instance"
                            in str(exc).lower()
                        ):
                            convert_wav_to_opus(
                                path,
                                artist,
                                album,
                                genre,
                            )

                            successful += 1
                            converted_count += 1

                        else:
                            raise

            except Exception as exc:
                errors.append(f"{path.name}: {exc}")

            progress.setValue(index)
            QApplication.processEvents()

        progress.close()

        self.load_folder(str(self.current_folder))

        # Restore the values just written.
        self.artist_input.setText(artist)
        self.album_input.setText(album)
        self.genre_input.setText(genre)

        message = (
            f"Successfully updated {successful} "
            f"of {len(paths)} files."
        )

        if converted_count:
            message += (
                f"\n\nConverted {converted_count} WAV "
                f"file(s) to Opus."
            )

        if errors:
            message += "\n\nFiles with errors:\n"
            message += "\n".join(errors[:15])

            if len(errors) > 15:
                message += (
                    f"\n...and {len(errors) - 15} more."
                )

            QMessageBox.warning(
                self,
                "Metadata Save Results",
                message,
            )

        else:
            QMessageBox.information(
                self,
                "Metadata Saved",
                message,
            )

        self.statusBar().showMessage(message, 10000)

    # --------------------------------------------------
    # Folder normalization
    # --------------------------------------------------

    def normalize_folder(self):
        if not self.current_folder:
            return

        answer = QMessageBox.question(
            self,
            "Normalize Folder Structure",
            "This will reorganize ALL supported audio files "
            "in the selected folder and its subdirectories.\n\n"
            "Target structure:\n"
            "Genre / Artist / Album / Filename\n\n"
            "Missing metadata becomes Unknown.\n"
            "Existing destination files will not be overwritten.\n\n"
            "Continue?",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer != QMessageBox.StandardButton.Yes:
            return

        progress = QProgressDialog(
            "Normalizing folder structure...",
            None,
            0,
            0,
            self,
        )

        progress.setWindowTitle("Normalizing Folder")
        progress.setWindowModality(
            Qt.WindowModality.WindowModal
        )
        progress.setMinimumDuration(0)
        progress.show()

        QApplication.processEvents()

        try:
            moved, skipped, errors = normalize_folder_structure(
                self.current_folder
            )

        except Exception as exc:
            progress.close()

            QMessageBox.critical(
                self,
                "Normalization Error",
                str(exc),
            )
            return

        progress.close()

        self.load_folder(str(self.current_folder))

        message = (
            f"Folder normalization complete.\n\n"
            f"Files moved: {moved}\n"
            f"Files skipped: {skipped}\n"
            f"Files scanned: {moved + skipped}"
        )

        if errors:
            message += "\n\nSkipped files:\n"
            message += "\n".join(errors[:15])

            if len(errors) > 15:
                message += (
                    f"\n...and "
                    f"{len(errors) - 15} more."
                )

            QMessageBox.warning(
                self,
                "Normalization Results",
                message,
            )

        else:
            QMessageBox.information(
                self,
                "Normalization Complete",
                message,
            )

        self.statusBar().showMessage(
            f"Normalization complete: {moved} moved, "
            f"{skipped} skipped.",
            10000,
        )

    # --------------------------------------------------
    # Closing
    # --------------------------------------------------

    def closeEvent(self, event):
        self.save_inputs()
        event.accept()


def main():
    app = QApplication.instance()

    if app is None:
        app = QApplication(sys.argv)

    app.setApplicationName(APP_NAME)
    app.setOrganizationName("MME")

    window = MetadataEditor()
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
