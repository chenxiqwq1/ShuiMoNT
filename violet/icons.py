"""Small, dependency-free line icons rendered from inline SVG."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_SVG = {
    "home": '<path d="M3 10.7 12 3l9 7.7"/><path d="M5.3 9.3V21h13.4V9.3"/><path d="M9.6 21v-6.3h4.8V21"/>',
    "cast": '<rect x="2.5" y="4" width="19" height="12.5" rx="2"/><path d="M8 21h8M12 16.5V21"/><path d="M6.6 13.6a5.4 5.4 0 0 1 5.4 5.4"/><path d="M6.6 17.4a1.6 1.6 0 0 1 1.6 1.6"/>',
    "bolt": '<path d="M13.2 2.5 4.6 13.7h6.3l-1.1 7.8 8.6-11.2h-6.3z"/>',
    "eye": '<path d="M2.5 12s3.5-6.2 9.5-6.2S21.5 12 21.5 12s-3.5 6.2-9.5 6.2S2.5 12 2.5 12Z"/><circle cx="12" cy="12" r="2.7"/>',
    "wrench": '<path d="M20.5 6.4a5.2 5.2 0 0 1-7 6.8l-6.1 6.1a2 2 0 0 1-2.8-2.8l6.1-6.1a5.2 5.2 0 0 1 6.8-7l-3.3 3.3 3 3z"/>',
    "disc": '<circle cx="12" cy="12" r="8.6"/><circle cx="12" cy="12" r="2.3"/><path d="M12 3.4v3M12 17.6v3M3.4 12h3M17.6 12h3"/>',
    "download": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 21h16"/>',
    "toolbox": '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8.5 7V5h7v2M3 12h18M10 12v2h4v-2"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5"/><circle cx="12" cy="7.8" r=".9" fill="{color}" stroke="none"/>',
    "gear": '<circle cx="12" cy="12" r="3.1"/><path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7"/>',
    "portrait": '<rect x="7" y="2.5" width="10" height="19" rx="2"/><path d="M10 5h4"/>',
    "landscape": '<rect x="2.5" y="7" width="19" height="10" rx="2"/><path d="M5 10h4"/>',
    "rotate": '<path d="M20 11a8 8 0 1 1-2.3-6"/><path d="M20 3.5V8h-4.5"/>',
    "crop": '<path d="M6 2.5V18h15.5"/><path d="M2.5 6H18v15.5"/>',
    "back": '<path d="M9.5 5 3.5 12l6 7"/><path d="M3.5 12h17"/>',
    "circle": '<circle cx="12" cy="12" r="8.5"/>',
    "tasks": '<rect x="3" y="5" width="12" height="9" rx="1.5"/><rect x="9" y="10" width="12" height="9" rx="1.5"/>',
    "lock": '<rect x="4.5" y="10" width="15" height="11" rx="2"/><path d="M8.5 10V7a3.5 3.5 0 0 1 7 0v3"/>',
    "volume": '<path d="M4 9.5v5h3l4.5 3.5V6L7 9.5H4Z"/><path d="M15 9a4.2 4.2 0 0 1 0 6M17.8 6.5a7.6 7.6 0 0 1 0 11"/>',
    "volume_down": '<path d="M4 9.5v5h3l4.5 3.5V6L7 9.5H4Z"/><path d="M15 9a4.2 4.2 0 0 1 0 6"/>',
    "mute": '<path d="M4 9.5v5h3l4.5 3.5V6L7 9.5H4Z"/><path d="m15.5 9.5 5 5M20.5 9.5l-5 5"/>',
    "play": '<path d="M7 4.5 20 12 7 19.5z" fill="{color}" stroke="none"/>',
    "pause": '<rect x="6" y="5" width="4.2" height="14" rx="1" fill="{color}" stroke="none"/><rect x="13.8" y="5" width="4.2" height="14" rx="1" fill="{color}" stroke="none"/>',
    "refresh": '<path d="M20 11a8 8 0 1 1-2.3-6"/><path d="M20 3.5V8h-4.5"/>',
    "folder": '<path d="M3 6.5h6l2 2.5h10v11H3z"/>',
    "trash": '<path d="M4 7h16M9 7V4.5h6V7M6.5 7l1 14h9l1-14M10 10.5v7M14 10.5v7"/>',
    "phone": '<rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path d="M10.5 5h3M11 18.8h2"/>',
    "external": '<path d="M14 3h7v7"/><path d="M21 3 11 13"/><path d="M18 14v6H4V6h6"/>',
    "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
    "sliders": '<path d="M4 7h16M4 12h16M4 17h16"/><circle cx="9" cy="7" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="8" cy="17" r="2"/>',
    "log": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h10M7 12h7M7 16h9"/>',
    "drop": '<path d="M12 3.2c3.5 4.3 6 7.2 6 10.2a6 6 0 0 1-12 0c0-3 2.5-5.9 6-10.2Z"/><path d="M9 14.4a3 3 0 0 0 3 3"/>',
    "sparkle": '<path d="M12 2.5 14.3 9.7 21.5 12l-7.2 2.3L12 21.5l-2.3-7.2L2.5 12l7.2-2.3z"/><path d="M19 3v4M17 5h4"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>',
}


def svg_icon(name: str, color: str = "#343434", size: int = 20, stroke: float = 1.7) -> QIcon:
    """Render a crisp line icon at 2x for high-DPI displays."""
    body = _SVG[name].format(color=color)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{stroke}" '
        f'stroke-linecap="round" stroke-linejoin="round">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2.0)
    return QIcon(pixmap)


def app_icon() -> QIcon:
    return svg_icon("phone", "#ffffff", 64, 1.5)
