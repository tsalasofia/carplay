"""

Run:    pip install PySide6
        python car_player.py              (windowed, 1280x720)
        python car_player.py --fullscreen (for the car screen)

Keys:   Space = play/pause, Left/Right = previous/next, F11 = fullscreen, Q = quit

The UI talks only to the Player methods (go / toggle / next / prev).
To connect real Bluetooth audio later, replace the fake clock in
CarPlayer.on_clock and the TRACKS list with data from BlueZ / MPRIS.
"""
import sys
from PySide6.QtCore import Qt, QTimer, QPointF
from PySide6.QtGui import QPainter, QColor, QConicalGradient, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QWidget, QHBoxLayout, QVBoxLayout, QFrame,
                               QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QProgressBar, QScroller, QSizePolicy, QAbstractItemView)

# ---------- colors ----------
ACCENT = "#a6f5b4"
BG = "#050505"
PANEL = "#151515"
ROW = "#1e1e1e"
LINE = "#2a2a2a"
TEXT = "#f2f2f2"
MUTED = "#8d8d8d"

# ---------- placeholder songs (title, artist, seconds) ----------
TRACKS = [
    {"title": "Night Drive", "artist": "Neon Coast", "dur": 214},
    {"title": "Open Road", "artist": "Halden Ray", "dur": 187},
    {"title": "Midnight Highway", "artist": "The Low Beams", "dur": 243},
    {"title": "Tailwind", "artist": "Mira Kole", "dur": 201},
    {"title": "Green Light", "artist": "Static Bloom", "dur": 176},
    {"title": "Overpass", "artist": "Juno & Vale", "dur": 228},
    {"title": "Last Exit", "artist": "Halden Ray", "dur": 259},
]

STYLE = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: 'Inter','Segoe UI','Noto Sans',sans-serif; }}
#queue {{ background: {PANEL}; border-radius: 28px; }}
#queue QLabel, #queue QListWidget {{ background: transparent; }}
#heading {{ color: {MUTED}; font-size: 20px; font-weight: 600; padding: 4px 8px; }}
QListWidget {{ border: none; outline: 0; }}
QListWidget::item, QListWidget::item:selected {{ background: transparent; }}
#row {{ background: {ROW}; border-radius: 18px; }}
#row QLabel {{ background: transparent; }}
#row #disc {{ background: #333; border: 2px solid {LINE}; border-radius: 22px; }}
#rowTitle {{ font-size: 18px; font-weight: 600; }}
#rowArtist, #rowDur {{ color: {MUTED}; font-size: 14px; }}
#title {{ font-size: 32px; font-weight: 700; }}
#artist {{ color: {MUTED}; font-size: 20px; }}
#time {{ color: {MUTED}; font-size: 14px; }}
QProgressBar {{ background: {LINE}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}
QScrollBar:vertical {{ background: transparent; width: 6px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 3px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


def fmt(s):
    s = int(s)
    return f"{s // 60}:{s % 60:02d}"


class CD(QWidget):
    """Big spinning CD."""

    def __init__(self):
        super().__init__()
        self.angle = 0.0
        self.spinning = True
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(16)  # ~60 fps

    def step(self):
        if self.spinning:
            self.angle = (self.angle + 1.0) % 360  # degrees per frame = spin speed
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = min(self.width(), self.height()) / 2 - 36  # leave room for the glow
        p.translate(self.width() / 2, self.height() / 2)

        # soft green glow behind the disc
        for k in range(6, 0, -1):
            glow = QColor(ACCENT)
            glow.setAlpha(10)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(0, 0), r + k * 5, r + k * 5)

        p.rotate(self.angle)
        g = QConicalGradient(0, 0, 0)
        stops = ["#1b1b1b", "#2e4a35", "#1b1b1b", ACCENT, "#1b1b1b", "#2e4a35", "#1b1b1b", "#7fd291", "#1b1b1b"]
        for n, c in enumerate(stops):
            g.setColorAt(n / (len(stops) - 1), QColor(c))
        p.setBrush(g)
        p.setPen(QPen(QColor("#111"), 4))
        p.drawEllipse(QPointF(0, 0), r, r)

        # inner grooves, hub and hole
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(0, 0, 0, 90), 1.5))
        p.drawEllipse(QPointF(0, 0), r * 0.62, r * 0.62)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BG))
        p.drawEllipse(QPointF(0, 0), r * 0.17, r * 0.17)
        p.setBrush(QColor("#d9d9d9"))
        p.drawEllipse(QPointF(0, 0), r * 0.13, r * 0.13)
        p.setBrush(QColor(BG))
        p.drawEllipse(QPointF(0, 0), r * 0.07, r * 0.07)


class IconButton(QPushButton):
    """Round button that draws prev / next / play / pause itself."""

    ICONS = {
        "prev": [[(6, 5), (8.5, 5), (8.5, 19), (6, 19)], [(20, 5), (20, 19), (9.5, 12)]],
        "next": [[(15.5, 5), (18, 5), (18, 19), (15.5, 19)], [(4, 5), (14.5, 12), (4, 19)]],
        "pause": [[(6, 5), (10, 5), (10, 19), (6, 19)], [(14, 5), (18, 5), (18, 19), (14, 19)]],
        "play": [[(7, 4.5), (19, 12), (7, 19.5)]],
    }

    def __init__(self, kind, size, main=False):
        super().__init__()
        self.kind, self.main = kind, main
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        bg = QColor(ACCENT if self.main else PANEL)
        if self.isDown():
            bg = bg.darker(130)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawEllipse(0, 0, w, w)
        p.setBrush(QColor("#06130a" if self.main else TEXT))
        s = w * 0.42 / 24
        off = w / 2 - 12 * s
        for poly in self.ICONS[self.kind]:
            p.drawPolygon(QPolygonF([QPointF(off + x * s, off + y * s) for x, y in poly]))


class QueueRow(QFrame):
    def __init__(self, track):
        super().__init__()
        self.setObjectName("row")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)  # clicks go to the list item
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 16, 12)
        lay.setSpacing(14)
        disc = QLabel()
        disc.setObjectName("disc")
        disc.setFixedSize(44, 44)
        text = QVBoxLayout()
        text.setSpacing(2)
        title = QLabel(track["title"])
        title.setObjectName("rowTitle")
        artist = QLabel(track["artist"])
        artist.setObjectName("rowArtist")
        for lbl in (title, artist):  # clip long names instead of widening the panel
            lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
            text.addWidget(lbl)
        dur = QLabel(fmt(track["dur"]))
        dur.setObjectName("rowDur")
        lay.addWidget(disc)
        lay.addLayout(text, 1)
        lay.addWidget(dur)


class CarPlayer(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Car Player")
        self.resize(1280, 720)
        self.i, self.elapsed, self.playing = 0, 0.0, True

        root = QHBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(16)

        # ---- left: queue ----
        panel = QFrame()
        panel.setObjectName("queue")
        panel.setMinimumWidth(300)
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(16, 22, 16, 16)
        heading = QLabel("Up next")
        heading.setObjectName("heading")
        self.list = QListWidget()
        self.list.setSpacing(5)
        self.list.setSelectionMode(QAbstractItemView.NoSelection)
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.itemClicked.connect(lambda it: QTimer.singleShot(0, lambda: self.go(it.data(Qt.UserRole))))
        QScroller.grabGesture(self.list.viewport(), QScroller.LeftMouseButtonGesture)  # swipe to scroll
        pl.addWidget(heading)
        pl.addWidget(self.list, 1)

        # ---- center: CD, info, progress, controls ----
        self.cd = CD()
        self.title = QLabel(alignment=Qt.AlignCenter)
        self.title.setObjectName("title")
        self.artist = QLabel(alignment=Qt.AlignCenter)
        self.artist.setObjectName("artist")
        self.cur, self.dur = QLabel("0:00"), QLabel("0:00")
        self.cur.setObjectName("time")
        self.dur.setObjectName("time")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        barrow = QHBoxLayout()
        barrow.addStretch(1)
        barrow.addWidget(self.cur)
        barrow.addWidget(self.bar, 6)
        barrow.addWidget(self.dur)
        barrow.addStretch(1)

        self.prev_btn = IconButton("prev", 84)
        self.play_btn = IconButton("pause", 116, main=True)
        self.next_btn = IconButton("next", 84)
        self.prev_btn.clicked.connect(self.prev)
        self.play_btn.clicked.connect(self.toggle)
        self.next_btn.clicked.connect(self.next)
        ctrl = QHBoxLayout()
        ctrl.setSpacing(44)
        ctrl.addStretch(1)
        for b in (self.prev_btn, self.play_btn, self.next_btn):
            ctrl.addWidget(b, 0, Qt.AlignVCenter)
        ctrl.addStretch(1)

        stage = QVBoxLayout()
        stage.setSpacing(10)
        stage.addWidget(self.cd, 6)
        stage.addWidget(self.title)
        stage.addWidget(self.artist)
        stage.addSpacing(6)
        stage.addLayout(barrow)
        stage.addSpacing(6)
        stage.addLayout(ctrl)

        root.addWidget(panel, 1)
        root.addLayout(stage, 2)

        self.clock = QTimer(self)
        self.clock.timeout.connect(self.on_clock)
        self.clock.start(250)
        self.refresh()

    # ---- player actions (hook these up to Bluetooth / MPRIS later) ----
    def go(self, n):
        self.i, self.elapsed, self.playing = n % len(TRACKS), 0.0, True
        self.refresh()

    def next(self):
        self.go(self.i + 1)

    def prev(self):
        if self.elapsed > 3:  # restart song; press again to go back
            self.elapsed = 0.0
            self.tick()
        else:
            self.go(self.i - 1)

    def toggle(self):
        self.playing = not self.playing
        self.refresh()

    def on_clock(self):  # fake playback clock
        if not self.playing:
            return
        self.elapsed += 0.25
        if self.elapsed >= TRACKS[self.i]["dur"]:
            self.next()
        else:
            self.tick()

    # ---- UI updates ----
    def tick(self):
        d = TRACKS[self.i]["dur"]
        self.cur.setText(fmt(self.elapsed))
        self.bar.setValue(int(self.elapsed / d * 1000))

    def refresh(self):
        t = TRACKS[self.i]
        self.title.setText(t["title"])
        self.artist.setText(t["artist"])
        self.dur.setText(fmt(t["dur"]))
        self.play_btn.kind = "pause" if self.playing else "play"
        self.play_btn.update()
        self.cd.spinning = self.playing
        self.list.clear()
        for k in range(1, len(TRACKS)):
            idx = (self.i + k) % len(TRACKS)
            item = QListWidgetItem()
            item.setData(Qt.UserRole, idx)
            row = QueueRow(TRACKS[idx])
            item.setSizeHint(row.sizeHint())
            self.list.addItem(item)
            self.list.setItemWidget(item, row)
        self.tick()

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Space:
            self.toggle()
        elif k == Qt.Key_Right:
            self.next()
        elif k == Qt.Key_Left:
            self.prev()
        elif k == Qt.Key_F11:
            self.showNormal() if self.isFullScreen() else self.showFullScreen()
        elif k in (Qt.Key_Q, Qt.Key_Escape):
            self.close()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    win = CarPlayer()
    if "--fullscreen" in sys.argv:
        win.showFullScreen()
        win.setCursor(Qt.BlankCursor) if "--hide-cursor" in sys.argv else None
    else:
        win.show()
    sys.exit(app.exec())