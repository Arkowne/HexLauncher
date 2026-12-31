import sys

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from .ui import Window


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
