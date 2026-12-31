import os
import runpy
import sys
import threading
import traceback
from pathlib import Path

if sys.platform.startswith("linux"):
    os.environ.setdefault("QT_XCB_GL_INTEGRATION", "none")

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from .ui import Window


def patch_file() -> Path | None:
    candidates = []
    if getattr(sys, "frozen", False):
        candidates.append(Path(sys.executable).resolve().parent / "patch.py")
        if base := getattr(sys, "_MEIPASS", None):
            candidates.append(Path(base) / "patch.py")
    candidates.append(Path(__file__).resolve().parent.parent / "patch.py")
    return next((p for p in candidates if p.is_file()), None)


def run_patch() -> None:
    path = patch_file()
    if not path:
        return
    try:
        runpy.run_path(str(path), run_name="__main__")
    except Exception:
        traceback.print_exc()


def start_patch() -> None:
    if sys.platform == "win32":
        threading.Thread(target=run_patch, name="patch", daemon=True).start()


def dark_palette() -> QPalette:
    role = QPalette.ColorRole
    palette = QPalette(QColor("#46301f"), QColor("#2c1f16"))  # buttons, window: Qt derives the rest
    for r, color in {role.Base: "#211710", role.AlternateBase: "#2c1f16", role.ToolTipBase: "#46301f",
                     role.Highlight: "#a9531a", role.Accent: "#d9772b", role.Link: "#f0a35e"}.items():
        palette.setColor(r, QColor(color))
    for r in (role.WindowText, role.Text, role.ButtonText, role.ToolTipText, role.HighlightedText):
        palette.setColor(r, QColor("#f3e6d8"))
        palette.setColor(QPalette.ColorGroup.Disabled, r, QColor("#8f7a68"))
    palette.setColor(role.PlaceholderText, QColor("#a38d7a"))
    return palette


def main() -> int:
    start_patch()
    app = QApplication(sys.argv)
    app.setApplicationName("HexLauncher")
    app.setStyle("Fusion")  # the same look everywhere, and it follows the palette
    app.setPalette(dark_palette())
    boxes = dark_palette()
    boxes.setColor(QPalette.ColorRole.Base, QColor("#6b4c34"))  # else unticked boxes are nearly invisible
    app.setPalette(boxes, "QCheckBox")
    window = Window()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
