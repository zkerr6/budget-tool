"""Offline Qt charts. Only drawing coordinates use floating point."""

from html import escape

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QPushButton, QSizePolicy, QWidget

from app.core.reporting import Interval
from app.ui.theme import Colors as C
from app.ui.theme import Spacing
from app.utils.money import format_cents

_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter


def _card(widget: QWidget, active: bool = False) -> QPainter:
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(C.PRIMARY if active else C.SURFACE))
    painter.setPen(QPen(QColor(C.PRIMARY if active else C.BORDER)))
    r = Spacing.BORDER_RADIUS_CARD
    painter.drawRoundedRect(QRectF(widget.rect()).adjusted(0.5, 0.5, -0.5, -0.5), r, r)
    return painter


def _font(painter: QPainter, size: int, color: str, bold: bool = False) -> None:
    font = painter.font()
    font.setPixelSize(size)
    font.setBold(bold)
    painter.setFont(font)
    painter.setPen(QColor(color))


class Metric(QPushButton):
    def __init__(self, *, interactive: bool = False) -> None:
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(74)
        self.setCheckable(interactive)
        self.setAutoExclusive(interactive)
        self.setEnabled(interactive)
        if interactive:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.label = self.amount = ""

    def minimumSizeHint(self) -> QSize:
        return QSize(150, 74)

    def show_value(self, label: str, amount: str) -> None:
        self.label, self.amount = label, amount
        self.setText(f"{label}  {amount}")
        self.setToolTip(self.text())
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        active = self.isChecked()
        p = _card(self, active)
        _font(p, 13, C.PRIMARY_LIGHT if active else C.TEXT_SECONDARY, True)
        p.drawText(QRectF(14, 7, self.width() - 28, 20), _LEFT, self.label)
        muted = self.amount == "Unavailable"
        color = C.SURFACE if active else C.TEXT_SECONDARY if muted else C.TEXT_PRIMARY
        _font(p, 17 if muted else 23, color, True)
        if p.fontMetrics().horizontalAdvance(self.amount) > self.width() - 28:
            _font(p, 16, color, True)
        p.drawText(QRectF(14, 29, self.width() - 28, 34), _LEFT, self.amount)
        if self.isEnabled() and (self.hasFocus() or self.underMouse()):
            p.setPen(QPen(QColor(C.SUCCESS), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(self.rect().adjusted(2, 2, -2, -2), 7, 7)
        p.end()


class Chart(QWidget):
    selected = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.setMinimumHeight(168)
        self.setMaximumHeight(235)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.hits: list[tuple[QRectF, str]] = []
        self.hover = -1

    def _reset(self, title: str, summary: str) -> None:
        self.hover = -1
        self.hits.clear()
        self.title = title
        self.setAccessibleName(title)
        self.setAccessibleDescription(summary)
        self.setToolTip("")
        self.unsetCursor()
        self.update()

    def _panel(self, subtitle: str, empty: bool) -> QPainter:
        self.hits.clear()
        p = _card(self)
        _font(p, 14, C.TEXT_PRIMARY, True)
        p.drawText(QRectF(14, 8, self.width() - 28, 21), _LEFT, self.title)
        _font(p, 11, C.TEXT_SECONDARY)
        p.drawText(QRectF(14, 28, self.width() - 28, 16), _LEFT, subtitle)
        if empty:
            _font(p, 13, C.TEXT_SECONDARY)
            p.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, "No matching activity"
            )
        return p

    def _hit(self, event: QMouseEvent) -> int:
        return next(
            (
                i
                for i, (rect, _) in enumerate(self.hits)
                if rect.contains(event.position())
            ),
            -1,
        )

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        index = self._hit(event)
        if index == self.hover:
            return
        self.hover = index
        if index >= 0:
            self.setToolTip("<p>" + escape(self.hits[index][1]) + "</p>")
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setToolTip("")
            self.unsetCursor()
        self.update()

    def leaveEvent(self, event: QEvent) -> None:
        self.hover = -1
        self.setToolTip("")
        self.unsetCursor()
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        index = self._hit(event)
        if index >= 0 and event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(index)


class Ranking(Chart):
    def __init__(self, color: str) -> None:
        super().__init__()
        self.color = color
        self.groups("", [], "")

    def groups(self, title: str, items: list[tuple[str, int]], current: str) -> None:
        self.items = items[:5]
        if current and current not in dict(self.items) and current in dict(items):
            self.items[-1] = (current, dict(items)[current])
        self.current = current
        self.total = len(items)
        self._reset(
            title,
            ", ".join(f"{name} {format_cents(value)}" for name, value in self.items),
        )

    def paintEvent(self, event: QPaintEvent) -> None:
        caption = f"Top 5 of {self.total}   ·   " if self.total > 5 else ""
        p = self._panel(caption + "Select a bar to filter", not self.items)
        scale = max([abs(v) for _, v in self.items] + [1])
        row_h = (self.height() - 55) / 5
        w = self.width() - 28
        for i, (name, cents) in enumerate(self.items):
            top = 46 + i * row_h
            color = C.DANGER if cents < 0 else self.color
            hit = QRectF(8, top, w + 12, row_h)
            amount = format_cents(cents)
            self.hits.append((hit, f"{name} · {amount}"))
            selected = name == self.current
            if selected or self.hover == i:
                p.fillRect(hit, QColor(C.SURFACE_HOVER))
            _font(p, 12, C.TEXT_PRIMARY, True)
            p.drawText(QRectF(14, top, w, row_h - 6), _RIGHT, amount)
            available = int(w - p.fontMetrics().horizontalAdvance(amount) - 10)
            _font(p, 12, C.PRIMARY if selected else C.TEXT_PRIMARY, selected)
            text = p.fontMetrics().elidedText(
                name, Qt.TextElideMode.ElideRight, available
            )
            p.drawText(QRectF(14, top, available, row_h - 6), _LEFT, text)
            p.setPen(Qt.PenStyle.NoPen)
            for width, fill in [(w, C.TRACK), (w * abs(cents) / scale, color)]:
                p.setBrush(QColor(fill))
                p.drawRoundedRect(QRectF(14, top + row_h - 6, width, 4), 2, 2)
        p.end()


class Trend(Chart):
    def __init__(self) -> None:
        super().__init__()
        self.buckets("", [])

    def buckets(
        self, title: str, intervals: list[Interval], take_home: list[int] | None = None
    ) -> None:
        self.take_home = take_home
        self.intervals = intervals
        self._reset(
            title,
            (
                "Select a paycheck"
                if take_home
                else "Select a period to see its transactions"
            ),
        )

    def paintEvent(self, event: QPaintEvent) -> None:
        empty = not any(item.count for item in self.intervals)
        p = self._panel(
            (
                "Blue · Gross     Green · Net     Select a paycheck"
                if self.take_home
                else "Select a bar to zoom in"
            ),
            empty,
        )
        if empty:
            p.end()
            return
        high = max([v.cents for v in self.intervals] + (self.take_home or []) + [0])
        low = min([v.cents for v in self.intervals] + (self.take_home or []) + [0])
        _font(p, 11, C.TEXT_SECONDARY)
        left = (
            max(p.fontMetrics().horizontalAdvance(format_cents(v)) for v in (low, high))
            + 20
        )
        top, bottom = 59, self.height() - 30
        scale = (bottom - top) / max(1, high - low)
        base = top + high * scale
        for v in set((high, 0, low)):
            y = base - v * scale
            p.fillRect(QRectF(left, y, self.width() - left - 14, 1), QColor(C.BORDER))
            if v and abs(v) * scale < 17:
                continue
            p.drawText(QRectF(0, y - 9, left - 7, 18), _RIGHT, format_cents(v))
        step = (self.width() - left - 14) / len(self.intervals)
        bar = min(32, step * 0.72)
        for i, item in enumerate(self.intervals):
            x = left + i * step
            self.hits.append(
                (
                    QRectF(x, top - 6, step, bottom - top + 12),
                    f"{item.start} – {item.end}  ·  {format_cents(item.cents)}  ·  {item.count} rows",
                )
            )
            height = abs(item.cents) * scale
            color = C.DANGER if item.cents < 0 else C.SUCCESS
            if self.hover == i:
                p.fillRect(self.hits[-1][0], QColor(C.SURFACE_HOVER))
            if self.take_home:
                net = self.take_home[i]
                self.hits[-1] = (
                    self.hits[-1][0],
                    f"{item.start}  ·  Gross {format_cents(item.cents)}  ·  Net {format_cents(net)}",
                )
                for j, (amount, fill) in enumerate(
                    ((item.cents, C.BLUE), (net, C.SUCCESS))
                ):
                    p.fillRect(
                        QRectF(
                            x + (step - bar) / 2 + j * bar / 2,
                            base - max(amount, 0) * scale,
                            bar / 2,
                            abs(amount) * scale,
                        ),
                        QColor(fill),
                    )
            elif height:
                p.fillRect(
                    QRectF(
                        x + (step - bar) / 2,
                        base - height if item.cents > 0 else base,
                        bar,
                        height,
                    ),
                    QColor(C.PRIMARY if self.hover == i else color),
                )
        first, last = self.intervals[0].start, self.intervals[-1].end
        fmt = "%b %d" if first.year == last.year else "%b %Y"
        axis = QRectF(left, bottom + 6, self.width() - left - 14, 17)
        p.drawText(axis, _LEFT, first.strftime(fmt))
        if first != last:
            p.drawText(axis, _RIGHT, last.strftime(fmt))
        p.end()
