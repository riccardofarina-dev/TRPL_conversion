"""TRES Converter - turns POS / TIME / MAP .txt files into an .h5 file and a preview image (Qt interface)."""
import os
import sys

# conversion.py reads NIREOS_CAL/ and Dispersion_CAL/ with relative paths, so work from the
# folder that contains them: the bundled copy in the built app, or this file's folder.
if getattr(sys, "frozen", False):
    os.chdir(sys._MEIPASS)
else:
    os.chdir(os.path.dirname(os.path.realpath(__file__)))

import matplotlib
matplotlib.use("Agg")                  # the preview image is only saved, never shown

from PySide6.QtCore import QObject, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QImage, QPalette, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressBar, QPushButton,
    QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

import conversion

APODISATION_METHODS = ["Boxcar", "Triangular", "Happ-Genzel", "Cosine", "Lorentz",
                       "Gaussian", "Blackman-Harris-3", "Blackman-Harris-4"]
FIBER_LENGTHS = ["5+", "5-", "15+", "15-"]
OK_COLOUR, ERROR_COLOUR = "#30a46c", "#e5484d"
PREVIEW_HEIGHT = 1600      # preview images are kept in memory at this height (pixels)
CONTROLS_WIDTH = 580       # fixed width of the left side of the window (pixels)


class Worker(QObject):
    """Runs the conversion in a background thread so the window stays responsive."""
    progress = Signal(int, int, str)       # step, total steps, description
    succeeded = Signal(str, object)        # .h5 path, preview QImage (may be null)
    failed = Signal(str)                   # error message

    def __init__(self, folder, method, zero_filling, fiber, delete_txt):
        super().__init__()
        self.args = (folder, method, zero_filling, fiber, delete_txt)

    def run(self):
        try:
            h5_path = conversion.makefile(*self.args, progress=self.progress.emit)
        except Exception as exc:
            self.failed.emit(str(exc) or exc.__class__.__name__)
            return
        # Keep a reduced copy of the image, so this entry still shows its own plots
        # even if the folder is converted again later with other settings.
        image = QImage(os.path.splitext(h5_path)[0] + ".jpeg")
        if not image.isNull():
            image = image.scaledToHeight(PREVIEW_HEIGHT, Qt.TransformationMode.SmoothTransformation)
        self.succeeded.emit(h5_path, image)


class PreviewLabel(QLabel):
    """Shows an image scaled to fit the available space, or a message."""

    def __init__(self):
        super().__init__()
        self.pixmap_full = None
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Ignored)
        self.setMinimumHeight(300)
        self.setWordWrap(True)

    def aspect_ratio(self):
        """Width / height of the shown image (or of the plot layout when empty)."""
        if self.pixmap_full is not None and self.pixmap_full.height():
            return self.pixmap_full.width() / self.pixmap_full.height()
        return conversion.PREVIEW_FIGSIZE[0] / conversion.PREVIEW_FIGSIZE[1]

    def show_image(self, image):
        self.pixmap_full = QPixmap.fromImage(image)
        self._rescale()

    def show_message(self, text):
        self.pixmap_full = None
        self.clear()
        self.setText(text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._rescale()

    def _rescale(self):
        if self.pixmap_full is not None:
            self.setPixmap(self.pixmap_full.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.worker_thread = None
        self.current_settings = ""
        self.setWindowTitle("TRES Converter")
        self.resize(1000, 720)
        self.setAcceptDrops(True)
        self._build_ui()

    def _build_ui(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)
        controls = self._build_controls()
        controls.setFixedWidth(CONTROLS_WIDTH)
        outer.addWidget(controls)
        # the preview takes only the width the image needs at the window's height
        self.preview = PreviewLabel()
        self.preview.show_message("The plots of the selected conversion appear here.")
        outer.addWidget(self.preview, 0)

    def _build_controls(self):
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(12)

        title = QLabel("TRES Converter")
        font = QFont(title.font())
        font.setPointSize(font.pointSize() + 9)
        font.setBold(True)
        title.setFont(font)
        subtitle = QLabel("POS / TIME / MAP .txt files → .h5 file and preview image")
        subtitle.setForegroundRole(QPalette.ColorRole.PlaceholderText)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # folder
        folder_box = QGroupBox("Folder")
        folder_row = QHBoxLayout(folder_box)
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText("Choose or drop the folder with the POS, TIME and MAP files")
        self.browse_btn = QPushButton("Browse…")
        self.browse_btn.clicked.connect(self.browse)
        folder_row.addWidget(self.folder_edit, 1)
        folder_row.addWidget(self.browse_btn)
        layout.addWidget(folder_box)

        # options
        options_box = QGroupBox("Options")
        options = QFormLayout(options_box)
        self.method_combo = QComboBox()
        self.method_combo.addItems(APODISATION_METHODS)
        self.method_combo.setCurrentText("Blackman-Harris-3")
        self.fiber_combo = QComboBox()
        self.fiber_combo.addItems(FIBER_LENGTHS)
        self.zero_filling_spin = QSpinBox()
        self.zero_filling_spin.setRange(1, 64)
        self.zero_filling_spin.setValue(8)
        self.delete_check = QCheckBox("Delete the .txt files after converting")
        options.addRow("Apodisation method", self.method_combo)
        options.addRow("Fiber length", self.fiber_combo)
        options.addRow("Zero filling factor", self.zero_filling_spin)
        options.addRow(self.delete_check)
        layout.addWidget(options_box)

        # list of conversions; selecting one shows its plots on the right
        self.log = QListWidget()
        # long lines scroll sideways instead of widening the window
        self.log.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.log.setHorizontalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.log.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.log.currentItemChanged.connect(self.on_entry_selected)
        layout.addWidget(self.log, 1)

        # progress, status + actions
        self.progress = QProgressBar()
        self.progress.setRange(0, conversion.MAKEFILE_STEPS)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.clear_btn = QPushButton("Clear history")
        self.clear_btn.clicked.connect(self.clear_history)
        progress_row = QHBoxLayout()
        progress_row.addWidget(self.progress, 1)
        progress_row.addWidget(self.clear_btn)
        layout.addLayout(progress_row)
        bottom = QHBoxLayout()
        self.status = QLabel("Choose a folder to start.")
        # a long file name must not push the window wider; it is cut off instead
        self.status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.show_btn = QPushButton("Show folder")
        self.show_btn.setEnabled(False)
        self.show_btn.clicked.connect(self.show_folder)
        self.convert_btn = QPushButton("Convert")
        self.convert_btn.setDefault(True)
        self.convert_btn.setMinimumWidth(110)
        self.convert_btn.clicked.connect(self.start)
        bottom.addWidget(self.status, 1)
        bottom.addWidget(self.show_btn)
        bottom.addWidget(self.convert_btn)
        layout.addLayout(bottom)
        return panel

    # ------------------------------------------------------------ folder choice
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = event.mimeData().urls()[0].toLocalFile()
        if os.path.isfile(path):
            path = os.path.dirname(path)
        if os.path.isdir(path):
            self.set_folder(path)

    def browse(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose folder")
        if folder:
            self.set_folder(folder)

    def set_folder(self, folder):
        self.folder_edit.setText(folder)
        self.show_btn.setEnabled(True)
        self.status.setText("Ready. Press Convert.")

    def show_folder(self):
        folder = self.folder_edit.text().strip()
        if os.path.isdir(folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    # --------------------------------------------------------------- conversion
    def start(self):
        folder = self.folder_edit.text().strip()
        if not os.path.isdir(folder):
            QMessageBox.warning(self, "TRES Converter", "Please choose an existing folder first.")
            return

        method = self.method_combo.currentText()
        fiber = self.fiber_combo.currentText()
        zero_filling = self.zero_filling_spin.value()
        self.current_folder = folder
        self.current_settings = f"{method}, fiber {fiber}, zero filling {zero_filling}"
        self.progress.setValue(0)
        self.status.setText("Converting…")
        self.set_running(True)

        self.worker = Worker(folder, method, zero_filling, fiber, self.delete_check.isChecked())
        self.worker_thread = QThread(self)
        self.worker.moveToThread(self.worker_thread)
        self.worker_thread.started.connect(self.worker.run)
        self.worker.progress.connect(self.on_progress)
        self.worker.succeeded.connect(self.on_succeeded)
        self.worker.failed.connect(self.on_failed)
        self.worker.succeeded.connect(self.worker_thread.quit)
        self.worker.failed.connect(self.worker_thread.quit)
        self.worker_thread.start()

    def on_progress(self, step, total, text):
        self.progress.setValue(step)
        if step < total:
            self.status.setText(f"{text}…")

    def on_succeeded(self, h5_path, image):
        name = os.path.splitext(os.path.basename(h5_path))[0]
        self.add_entry(f"✓  {name}  —  {self.current_settings}", OK_COLOUR,
                       tooltip=h5_path, image=image)
        self.status.setText(f"Done: {name}")
        self.set_running(False)

    def on_failed(self, message):
        name = os.path.basename(self.current_folder)
        self.add_entry(f"✗  {name}  —  {self.current_settings}  —  {message}", ERROR_COLOUR,
                       tooltip=f"{self.current_folder}\n{message}", image=None)
        self.progress.setValue(0)
        self.status.setText("Conversion failed.")
        self.set_running(False)

    def add_entry(self, text, colour, tooltip, image):
        item = QListWidgetItem(text)
        item.setForeground(QColor(colour))
        item.setToolTip(tooltip)
        item.setData(Qt.ItemDataRole.UserRole, image)
        self.log.addItem(item)
        self.log.setCurrentItem(item)          # shows its plots
        self.log.scrollToBottom()

    def on_entry_selected(self, item, _previous=None):
        if item is None:
            return
        image = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(image, QImage) and not image.isNull():
            self.preview.show_image(image)
        elif image is None:
            self.preview.show_message("No preview: this conversion failed.")
        else:
            self.preview.show_message("The preview image could not be loaded.")
        self.fit_preview()

    def clear_history(self):
        self.log.clear()
        self.preview.show_message("The plots of the selected conversion appear here.")
        self.fit_preview()

    def fit_preview(self):
        """Make the preview exactly as wide as the image needs at the current height;
        the window width follows (fixed left side + preview), only the height is free."""
        layout = self.layout()
        if layout is None:                   # window not built yet
            return
        margins = layout.contentsMargins()
        height = self.height() - margins.top() - margins.bottom()
        preview_width = max(200, round(height * self.preview.aspect_ratio()))
        self.preview.setFixedWidth(preview_width)
        self.setFixedWidth(margins.left() + CONTROLS_WIDTH + layout.spacing()
                           + preview_width + margins.right())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_preview()

    def set_running(self, running):
        for widget in (self.convert_btn, self.browse_btn, self.folder_edit, self.method_combo,
                       self.fiber_combo, self.zero_filling_spin, self.delete_check):
            widget.setEnabled(not running)
        self.setAcceptDrops(not running)

    def closeEvent(self, event):
        if self.worker_thread is not None and self.worker_thread.isRunning():
            self.worker_thread.quit()
            self.worker_thread.wait()      # let the file being written finish
        super().closeEvent(event)


def app_file(name):
    """Path of a file shipped with the app (bundled copy in the built app, else next to this script)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.realpath(__file__)))
    return os.path.join(base, name)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")           # same look on Windows and macOS, follows dark mode
    app.setWindowIcon(QIcon(app_file("icon.png")))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
