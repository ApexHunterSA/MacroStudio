import sys
from PyQt6.QtWidgets import QApplication, QPlainTextEdit, QCompleter
from PyQt6.QtCore import Qt, QStringListModel
from PyQt6.QtGui import (
    QFont, QTextCursor, QSyntaxHighlighter, QTextCharFormat, QColor
)
from backends import COMMON_KEY_NAMES

COMMANDS = ["HOLD", "RELEASE", "TAP", "WAIT", "MOUSE_DOWN", "MOUSE_UP", "CLICK", "MOVE"]
KEY_NAMES = sorted(COMMON_KEY_NAMES)
MOUSE_NAMES = ["LEFT", "RIGHT", "MIDDLE"]
WAIT_SUGGESTIONS = ["50ms", "100ms", "250ms", "500ms", "1000ms", "2000ms", "5000ms"]


class MacroHighlighter(QSyntaxHighlighter):
    """Highlights macro commands, keys, numbers/timings, and comments."""
    def __init__(self, document):
        super().__init__(document)
        self.cmd_fmt = QTextCharFormat()
        self.cmd_fmt.setForeground(QColor("#569CD6"))
        self.cmd_fmt.setFontWeight(QFont.Weight.Bold)

        self.arg_fmt = QTextCharFormat()
        self.arg_fmt.setForeground(QColor("#DCDCAA"))

        self.num_fmt = QTextCharFormat()
        self.num_fmt.setForeground(QColor("#B5CEA8"))

        self.comment_fmt = QTextCharFormat()
        self.comment_fmt.setForeground(QColor("#6A9955"))
        self.comment_fmt.setFontItalic(True)

    def highlightBlock(self, text: str):
        stripped = text.strip()
        if stripped.startswith("#"):
            self.setFormat(0, len(text), self.comment_fmt)
            return

        words = text.split()
        idx = 0
        for i, word in enumerate(words):
            start = text.find(word, idx)
            length = len(word)
            idx = start + length

            if i == 0 and word.upper() in COMMANDS:
                self.setFormat(start, length, self.cmd_fmt)
            elif word.lower().endswith(("ms", "s")) and word[:-2].replace(".", "", 1).isdigit():
                self.setFormat(start, length, self.num_fmt)
            elif word.lstrip("-").isdigit():
                self.setFormat(start, length, self.num_fmt)
            else:
                self.setFormat(start, length, self.arg_fmt)


class SmartMacroEditor(QPlainTextEdit):
    """Code editor with context-aware next-word prediction and Tab-to-accept."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFont(QFont("Monospace", 11))
        self.setStyleSheet("background-color: #1E1E1E; color: #D4D4D4; selection-background-color: #264F78;")
        self.setPlaceholderText(
            "# Type macro commands here (press Tab or Enter to accept suggestions):\n"
            "HOLD W\n"
            "WAIT 1000ms\n"
            "RELEASE W\n"
        )
        self.highlighter = MacroHighlighter(self.document())

        self.model = QStringListModel(COMMANDS, self)
        self.completer = QCompleter(self.model, self)
        self.completer.setWidget(self)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.activated.connect(self.insert_completion)

    def _get_line_context(self):
        tc = self.textCursor()
        block_text = tc.block().text()
        col = tc.positionInBlock()
        return block_text[:col]

    def _update_suggestions(self):
        before = self._get_line_context()
        stripped = before.lstrip()
        if not stripped or stripped.startswith("#"):
            self.completer.popup().hide()
            return

        parts = stripped.split()
        ends_with_space = before.endswith(" ")

        # Case 1: Typing first word (command OR quick "HOLD/TAP <KEY>" shortcut)
        if len(parts) == 1 and not ends_with_space:
            quick_shortcuts = [f"HOLD {k}" for k in KEY_NAMES] + [f"TAP {k}" for k in KEY_NAMES]
            self.model.setStringList(COMMANDS + quick_shortcuts)
            prefix = parts[0]

        # Case 2: Command typed + space -> predict valid next words
        elif len(parts) == 1 and ends_with_space:
            cmd = parts[0].upper()
            self.model.setStringList(self._next_words_for(cmd))
            prefix = ""

        # Case 3: Typing second word (argument)
        elif len(parts) == 2 and not ends_with_space:
            cmd = parts[0].upper()
            self.model.setStringList(self._next_words_for(cmd))
            prefix = parts[1]

        else:
            self.completer.popup().hide()
            return

        self.completer.setCompletionPrefix(prefix)
        if self.completer.completionCount() > 0:
            popup = self.completer.popup()
            # Pre-highlight the first item if nothing is selected yet
            first_idx = self.completer.completionModel().index(0, 0)
            popup.setCurrentIndex(first_idx)

            cr = self.cursorRect()
            cr.setWidth(240)
            self.completer.complete(cr)
        else:
            self.completer.popup().hide()

    def _next_words_for(self, cmd: str) -> list[str]:
        if cmd in ("HOLD", "RELEASE", "TAP"):
            return KEY_NAMES + [f"{k}(0;0)" for k in ("W", "A", "S", "D", "SPACE", "E", "F")]
        if cmd in ("MOUSE_DOWN", "MOUSE_UP", "CLICK"):
            return MOUSE_NAMES + [f"{m}(0;0)" for m in MOUSE_NAMES]
        if cmd == "WAIT":
            return WAIT_SUGGESTIONS
        if cmd == "MOVE":
            return ["10 0", "-10 0", "0 10", "0 -10"]
        return []

    def insert_completion(self, completion: str):
        tc = self.textCursor()
        prefix_len = len(self.completer.completionPrefix())
        for _ in range(prefix_len):
            tc.deletePreviousChar()
        tc.insertText(completion + " ")
        self.setTextCursor(tc)
        self.completer.popup().hide()
        self._update_suggestions()

    def keyPressEvent(self, event):
        popup = self.completer.popup()
        if popup.isVisible():
            if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Enter, Qt.Key.Key_Return):
                current_index = popup.currentIndex()
                if current_index.isValid():
                    chosen = current_index.data()
                else:
                    chosen = self.completer.currentCompletion()
                if chosen:
                    self.insert_completion(chosen)
                return

        super().keyPressEvent(event)
        if event.text() or event.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Space):
            self._update_suggestions()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    editor = SmartMacroEditor()
    editor.setWindowTitle("SmartMacroEditor Test")
    editor.resize(520, 340)
    editor.show()
    sys.exit(app.exec())
