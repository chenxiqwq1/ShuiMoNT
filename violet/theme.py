"""Ink-blue visual language: airy gradients, glass surfaces, restrained motion."""

from __future__ import annotations

from .backend import resource_path

INK = "#12344D"
BLUE = "#2F80ED"
CYAN = "#22C7E8"

_ASSETS = resource_path("assets")
CHECK_OFF = (_ASSETS / "check_off.png").as_posix()
CHECK_ON = (_ASSETS / "check_on.png").as_posix()

QSS = f"""
* {{
    outline: none;
}}
QWidget {{
    color: {INK};
    font-family: "Microsoft YaHei UI", "Segoe UI";
    font-size: 13px;
}}
QMainWindow, QWidget#surface {{
    background: transparent;
}}
QWidget#sidebar {{
    background: rgba(255, 255, 255, 0.52);
    border-right: 1px solid rgba(255, 255, 255, 0.82);
}}
QLabel#brandName {{
    color: #123A57;
    font-size: 16px;
    font-weight: bold;
    letter-spacing: 1px;
}}
QLabel#brandLatin {{
    color: #7C9BB0;
    font-size: 9px;
    letter-spacing: 2px;
}}
QLabel#breadcrumb {{
    color: #6E8CA1;
    font-size: 12px;
}}
QLabel#breadcrumbStrong {{
    color: #244D68;
    font-size: 12px;
    font-weight: bold;
}}
QLabel#eyebrow {{
    color: #3D8FC2;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 2px;
}}
QLabel#heroSubtitle {{
    color: #5E7F95;
    font-size: 13px;
}}
QLabel#cardTitle {{
    color: #12344D;
    font-size: 15px;
    font-weight: bold;
}}
QLabel#cardSubtitle {{
    color: #7B98AB;
    font-size: 11px;
}}
QLabel#muted {{
    color: #7B98AB;
    font-size: 12px;
}}
QLabel#mono {{
    color: #4F7188;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
}}
QLabel#valueBadge {{
    color: #1B6FB5;
    background: rgba(47, 128, 237, 0.10);
    border: 1px solid rgba(47, 128, 237, 0.12);
    border-radius: 9px;
    padding: 2px 10px;
    font-size: 12px;
    font-weight: bold;
}}
QLabel#tag {{
    color: #2D6F9C;
    background: rgba(255, 255, 255, 0.52);
    border: 1px solid rgba(90, 154, 195, 0.18);
    border-radius: 10px;
    padding: 3px 9px;
    font-size: 11px;
}}
QLabel#sectionLabel {{
    color: #8AA6B8;
    font-size: 10px;
    font-weight: bold;
    letter-spacing: 1px;
    padding-left: 10px;
}}
QPushButton#primaryButton {{
    color: #FFFFFF;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #2F80ED, stop:0.52 #2D9CFF, stop:1 #22CFE6);
    border: 1px solid rgba(255, 255, 255, 0.52);
    border-radius: 14px;
    padding: 10px 20px;
    font-size: 13px;
    font-weight: bold;
}}
QPushButton#primaryButton:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #3A8DF7, stop:0.52 #45A9FF, stop:1 #41DAEE);
}}
QPushButton#primaryButton:pressed {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #1F6FD4, stop:0.52 #1E8CE0, stop:1 #16B8CF);
    padding-top: 11px;
    padding-bottom: 9px;
}}
QPushButton#primaryButton:disabled {{
    background: rgba(153, 190, 215, 0.28);
    border-color: rgba(255, 255, 255, 0.45);
    color: rgba(255, 255, 255, 0.94);
}}
QPushButton#secondaryButton {{
    color: #285A78;
    background: rgba(255, 255, 255, 0.48);
    border: 1px solid rgba(97, 154, 190, 0.22);
    border-radius: 14px;
    padding: 10px 18px;
    font-size: 13px;
    font-weight: bold;
}}
QPushButton#secondaryButton:hover {{
    background: rgba(255, 255, 255, 0.76);
    border-color: rgba(47, 128, 237, 0.45);
    color: #1F6FB5;
}}
QPushButton#secondaryButton:pressed {{
    background: rgba(218, 238, 252, 0.72);
}}
QPushButton#secondaryButton:disabled {{
    color: rgba(65, 100, 122, 0.52);
    background: rgba(255, 255, 255, 0.30);
    border-color: rgba(255, 255, 255, 0.40);
}}
QPushButton#compactButton {{
    color: #285A78;
    background: rgba(255, 255, 255, 0.50);
    border: 1px solid rgba(97, 154, 190, 0.22);
    border-radius: 9px;
    padding: 3px 11px;
    font-size: 11px;
}}
QPushButton#compactButton:hover {{
    background: rgba(255, 255, 255, 0.78);
    border-color: rgba(47, 128, 237, 0.45);
    color: #1F6FB5;
}}
QPushButton#simHumanButton {{
    color: #1F5F86;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(255, 255, 255, 0.82),
        stop:0.55 rgba(224, 244, 252, 0.68),
        stop:1 rgba(206, 235, 250, 0.72));
    border: 1px solid rgba(70, 155, 205, 0.48);
    border-radius: 12px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#simHumanButton:hover {{
    color: #174E70;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(255, 255, 255, 0.94),
        stop:0.55 rgba(213, 241, 252, 0.82),
        stop:1 rgba(190, 229, 248, 0.86));
    border-color: rgba(47, 128, 237, 0.72);
}}
QPushButton#simHumanButton:pressed {{
    background: rgba(200, 232, 247, 0.9);
    padding-top: 7px;
    padding-bottom: 5px;
}}
QPushButton#compactButton:disabled {{
    color: rgba(80, 115, 138, 0.48);
    background: rgba(255, 255, 255, 0.24);
    border-color: rgba(255, 255, 255, 0.38);
}}
QPushButton#dangerButton {{
    color: #C45353;
    background: rgba(255, 255, 255, 0.42);
    border: 1px solid rgba(214, 112, 112, 0.26);
    border-radius: 14px;
    padding: 10px 18px;
    font-size: 13px;
    font-weight: bold;
}}
QPushButton#dangerButton:hover {{
    background: rgba(255, 238, 238, 0.78);
    border-color: rgba(204, 83, 83, 0.48);
}}
QPushButton#dangerButton:pressed {{
    background: rgba(255, 221, 221, 0.82);
}}
QPushButton#dangerButton:disabled {{
    color: rgba(120, 90, 90, 0.58);
    background: rgba(255, 255, 255, 0.34);
    border-color: rgba(190, 140, 140, 0.20);
}}
QPushButton#iconButton {{
    background: rgba(255, 255, 255, 0.34);
    border: 1px solid rgba(255, 255, 255, 0.55);
    border-radius: 12px;
}}
QPushButton#iconButton:hover {{
    background: rgba(255, 255, 255, 0.72);
    border-color: rgba(47, 128, 237, 0.30);
}}
QPushButton#windowButton {{
    color: #4E7187;
    background: transparent;
    border: none;
    border-radius: 10px;
    font-family: "Segoe UI";
    font-size: 17px;
}}
QPushButton#windowButton:hover {{
    background: rgba(255, 255, 255, 0.55);
    color: #1B6FB5;
}}
QPushButton#closeButton {{
    color: #4E7187;
    background: transparent;
    border: none;
    border-radius: 10px;
    font-family: "Segoe UI";
    font-size: 19px;
}}
QPushButton#closeButton:hover {{
    background: rgba(224, 84, 84, 0.86);
    color: #FFFFFF;
}}
QPushButton#navItem {{
    color: #3F627A;
    background: transparent;
    border: none;
    border-radius: 12px;
    text-align: left;
    padding: 0 12px 0 13px;
    font-size: 13px;
}}
QPushButton#navItem:hover {{
    background: rgba(255, 255, 255, 0.46);
    color: #1F5F8A;
}}
QPushButton#navItem:checked {{
    color: #1A659F;
    font-weight: bold;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 rgba(47, 128, 237, 0.18), stop:1 rgba(34, 199, 232, 0.12));
    border: 1px solid rgba(255, 255, 255, 0.62);
}}
QPushButton#chip {{
    color: #3C637B;
    background: rgba(255, 255, 255, 0.38);
    border: 1px solid rgba(91, 153, 190, 0.18);
    border-radius: 14px;
    padding: 6px 11px;
    font-size: 12px;
}}
QPushButton#chip:hover {{
    background: rgba(255, 255, 255, 0.72);
    border-color: rgba(47, 128, 237, 0.42);
    color: #1F6FB5;
}}
QPushButton#chip:checked {{
    color: #FFFFFF;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #2F80ED, stop:1 #1FB9D8);
    border: 1px solid rgba(255, 255, 255, 0.58);
}}
QPushButton#chip:checked:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #3D8EF7, stop:1 #2AC8E4);
}}
QPushButton#linkButton {{
    color: #7B98AB;
    background: transparent;
    border: none;
    padding: 2px 5px;
    font-size: 11px;
}}
QPushButton#linkButton:hover {{
    color: #1F6FB5;
}}
QLineEdit {{
    color: #204B64;
    background: rgba(255, 255, 255, 0.52);
    border: 1px solid rgba(97, 154, 190, 0.22);
    border-radius: 10px;
    padding: 5px 9px;
    selection-background-color: rgba(47, 128, 237, 0.55);
}}
QLineEdit:focus {{
    border-color: rgba(47, 128, 237, 0.62);
    background: rgba(255, 255, 255, 0.78);
}}
QLineEdit:disabled {{
    color: #A3B7C4;
    background: rgba(255, 255, 255, 0.22);
    border-color: rgba(255, 255, 255, 0.32);
}}
QSlider::groove:horizontal {{
    height: 5px;
    background: rgba(104, 157, 190, 0.18);
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2F80ED, stop:1 #22CFE6);
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -6px 0;
    background: #FFFFFF;
    border: 2px solid #2F9EF0;
    border-radius: 9px;
}}
QSlider::handle:horizontal:hover {{
    border-color: #22CFE6;
    margin: -7px 0;
}}
QTextEdit#logView {{
    color: #31566D;
    background: transparent;
    border: none;
    padding: 0;
    font-family: "Cascadia Mono", "Consolas", monospace;
    font-size: 11px;
    selection-background-color: rgba(47, 128, 237, 0.22);
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollArea > QWidget > QScrollBar {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: rgba(100, 151, 181, 0.32);
    border-radius: 4px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{
    background: rgba(70, 132, 170, 0.50);
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: rgba(100, 151, 181, 0.32);
    border-radius: 4px;
    min-width: 30px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0;
}}
QToolTip {{
    color: #FFFFFF;
    background: #234B66;
    border: 1px solid rgba(255, 255, 255, 0.20);
    padding: 5px 8px;
}}
QDialog {{
    background: #F4FAFF;
}}
QMessageBox {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #FBFEFF, stop:0.55 #F2FBFF, stop:1 #E7F7FF);
}}
QMessageBox QLabel {{
    color: #234B66;
    font-size: 12px;
}}
QMessageBox QPushButton {{
    min-width: 92px;
    min-height: 34px;
    padding: 0 18px;
    border-radius: 17px;
    color: #1B6FB5;
    font-size: 12px;
    font-weight: 600;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(255, 255, 255, 0.96),
        stop:1 rgba(232, 248, 255, 0.96));
    border: 1px solid rgba(47, 128, 237, 0.24);
}}
QMessageBox QPushButton:hover {{
    color: #155E9E;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(242, 251, 255, 1),
        stop:1 rgba(213, 241, 255, 1));
    border: 1px solid rgba(47, 128, 237, 0.44);
}}
QMessageBox QPushButton:pressed {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 rgba(216, 240, 255, 1),
        stop:1 rgba(190, 229, 255, 1));
}}
QMessageBox QPushButton:default {{
    color: #FFFFFF;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2F80ED, stop:1 #22BFE8);
    border: 1px solid rgba(255, 255, 255, 0.78);
}}
QMessageBox QPushButton:default:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2A76DF, stop:1 #1FB4DB);
}}
QMessageBox QPushButton:default:pressed {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2469CB, stop:1 #179FC4);
}}
QLabel#aiPrivacy {{
    color: #8AA6B8;
    font-size: 10px;
}}
QPlainTextEdit#promptEdit {{
    color: #31566D;
    background: rgba(255, 255, 255, 0.38);
    border: 1px solid rgba(97, 154, 190, 0.20);
    border-radius: 10px;
    padding: 7px 9px;
    font-size: 11px;
    selection-background-color: rgba(47, 128, 237, 0.22);
}}
QPlainTextEdit#promptEdit:focus {{
    border-color: rgba(47, 128, 237, 0.48);
    background: rgba(255, 255, 255, 0.58);
}}
QTextBrowser#aiResult {{
    color: #31566D;
    background: transparent;
    border: none;
    padding: 2px;
    font-size: 12px;
    selection-background-color: rgba(47, 128, 237, 0.18);
}}
QTextBrowser#liveView {{
    color: #31566D;
    background: rgba(255, 255, 255, 0.24);
    border: 1px solid rgba(255, 255, 255, 0.45);
    border-radius: 10px;
    padding: 6px;
    font-size: 11px;
    selection-background-color: rgba(47, 128, 237, 0.18);
}}
QLabel#quizQuestion {{
    color: #173B52;
    font-size: 15px;
    font-weight: 600;
    padding: 8px 10px;
    background: rgba(255, 255, 255, 0.20);
    border: 1px solid rgba(255, 255, 255, 0.48);
    border-radius: 10px;
}}
QTextBrowser#quizOptions, QTextBrowser#quizRaw, QTextBrowser#quizLog {{
    color: #31566D;
    background: rgba(255, 255, 255, 0.22);
    border: 1px solid rgba(255, 255, 255, 0.45);
    border-radius: 10px;
    padding: 7px;
    font-size: 11px;
    selection-background-color: rgba(47, 128, 237, 0.18);
}}
QLabel#answerBadge {{
    color: #6F8A9C;
    background: rgba(255, 255, 255, 0.22);
    border: 1px solid rgba(255, 255, 255, 0.45);
    border-radius: 12px;
    font-size: 14px;
    font-weight: 600;
}}
QLabel#quizWarning {{
    color: #6F8A9C;
    font-size: 11px;
    padding: 2px 0;
}}
QLabel#serviceBadge {{
    color: #6F8A9C;
    background: rgba(255, 255, 255, 0.22);
    border: 1px solid rgba(255, 255, 255, 0.45);
    border-radius: 12px;
    font-size: 13px;
    font-weight: 600;
}}
QListWidget#modelList {{
    color: #31566D;
    background: rgba(255, 255, 255, 0.22);
    border: 1px solid rgba(255, 255, 255, 0.45);
    border-radius: 10px;
    padding: 6px;
    font-size: 12px;
    outline: none;
}}
QListWidget#modelList::item {{
    padding: 11px 10px;
    border-radius: 8px;
    margin: 2px 0;
}}
QListWidget#modelList::item:selected {{
    color: #1B5F8A;
    background: rgba(47, 128, 237, 0.12);
}}
QListWidget#modelList::item:hover {{
    background: rgba(255, 255, 255, 0.38);
}}
QLabel#quizWatchPreview {{
    color: #8AA6B8;
    background: rgba(255, 255, 255, 0.20);
    border: 1px solid rgba(255, 255, 255, 0.48);
    border-radius: 10px;
    font-size: 11px;
}}
QTextBrowser#quizWatchResult {{
    color: #31566D;
    background: rgba(255, 255, 255, 0.22);
    border: 1px solid rgba(255, 255, 255, 0.45);
    border-radius: 10px;
    padding: 7px;
    font-size: 11px;
}}
QTextBrowser#localLoadedView, QTextBrowser#localModelLog {{
    color: #31566D;
    background: rgba(255, 255, 255, 0.22);
    border: 1px solid rgba(255, 255, 255, 0.45);
    border-radius: 10px;
    padding: 7px;
    font-size: 11px;
}}
QLineEdit#aiSearch {{
    color: #204B64;
    background: rgba(255, 255, 255, 0.46);
    border: 1px solid rgba(97, 154, 190, 0.20);
    border-radius: 9px;
    padding: 5px 10px;
    font-size: 11px;
}}
QLineEdit#aiSearch:focus {{
    border-color: rgba(47, 128, 237, 0.55);
    background: rgba(255, 255, 255, 0.68);
}}
QListWidget#historyList {{
    color: #31566D;
    background: transparent;
    border: none;
    font-size: 11px;
    outline: none;
}}
QListWidget#historyList::item {{
    padding: 6px 8px;
    margin: 1px 0;
    border-radius: 7px;
}}
QListWidget#historyList::item:hover {{
    background: rgba(255, 255, 255, 0.52);
}}
QListWidget#historyList::item:selected {{
    color: #1B6FB5;
    background: rgba(47, 128, 237, 0.12);
}}
QDialog QLabel {{
    color: #31566D;
}}
QCheckBox {{
    color: #31566D;
    font-size: 12px;
    spacing: 7px;
}}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
}}
QCheckBox::indicator:unchecked {{
    image: url("{CHECK_OFF}");
}}
QCheckBox::indicator:checked {{
    image: url("{CHECK_ON}");
}}
QDoubleSpinBox#delaySpin {{
    color: #31566D;
    font-size: 12px;
    background: rgba(255, 255, 255, 0.62);
    border: 1px solid rgba(97, 154, 190, 0.24);
    border-radius: 12px;
    padding: 3px 8px;
    selection-background-color: #2F80ED;
    selection-color: #FFFFFF;
}}
QDoubleSpinBox#delaySpin:hover {{
    border: 1px solid rgba(47, 128, 237, 0.40);
    background: rgba(255, 255, 255, 0.86);
}}
QDoubleSpinBox#delaySpin:focus {{
    border: 1px solid rgba(47, 128, 237, 0.55);
    background: rgba(255, 255, 255, 0.92);
}}
QDoubleSpinBox#delaySpin::up-button,
QDoubleSpinBox#delaySpin::down-button {{
    width: 14px;
    border: none;
    background: transparent;
}}
QComboBox#delayMode {{
    color: #31566D;
    font-size: 12px;
    background: rgba(255, 255, 255, 0.62);
    border: 1px solid rgba(97, 154, 190, 0.24);
    border-radius: 12px;
    padding: 3px 8px;
}}
QComboBox#delayMode:hover {{
    border: 1px solid rgba(47, 128, 237, 0.40);
    background: rgba(255, 255, 255, 0.86);
}}
QComboBox#delayMode::drop-down {{
    width: 18px;
    border: none;
    background: transparent;
}}
QComboBox#delayMode QAbstractItemView {{
    color: #31566D;
    background: #F7FCFF;
    border: 1px solid rgba(97, 154, 190, 0.26);
    selection-background-color: rgba(47, 128, 237, 0.16);
    selection-color: #1B6FB5;
    outline: none;
}}
QPushButton#noticePill {{
    color: #2F6F9D;
    font-size: 12px;
    font-weight: 600;
    background: rgba(255, 255, 255, 0.56);
    border: 1px solid rgba(255, 255, 255, 0.92);
    border-radius: 14px;
    padding: 0 12px;
}}
QPushButton#noticePill:hover {{
    color: #1B6FB5;
    background: rgba(255, 255, 255, 0.82);
    border: 1px solid rgba(47, 128, 237, 0.28);
}}
QPushButton#noticePill:pressed {{
    background: rgba(225, 244, 255, 0.9);
}}
"""
