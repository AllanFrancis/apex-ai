"""Interface antiga (PySide6): a tabela do dicionario de girias do engenheiro.

interface/antiga-edita-girias: uma linha por expressao e os 10 campos de `SlangEntry.as_dict()`.
Rotulos, opcoes e limites vem de `src/ai/slang.py`; aqui nao ha lista repetida. O dialogo so devolve
a lista: quem grava e o "Salvar e Aplicar" das Configuracoes.
"""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.ai.slang import (
    SLANG_EMOTION_LABELS,
    SLANG_INTENSITY_LABELS,
    SLANG_LANGUAGE_LABELS,
    SLANG_MAX_ENTRIES,
    SLANG_MAX_EXAMPLE,
    SLANG_MAX_MEANING,
    SLANG_MAX_TEXT,
    SLANG_MAX_WHEN,
    SLANG_STYLE_LABELS,
    SlangEntry,
    normalize_slang,
    slang_alert_options,
    slang_problem,
)
from src.ui.desktop.assets import FONT_FAMILY

# (chave de `as_dict()`, cabecalho da coluna, largura inicial), na ordem da tabela
SLANG_COLUMNS: tuple[tuple[str, str, int], ...] = (
    ("enabled", "Ligada", 64),
    ("text", "Expressão", 150),
    ("when", "Quando usar", 230),
    ("style", "Estilo", 160),
    ("intensity", "Intensidade", 100),
    ("emotion", "Emoção", 170),
    ("language", "Idioma", 110),
    ("meaning", "Significado", 190),
    ("example", "Exemplo", 230),
    ("alert", "Aviso ligado", 210),
)
SLANG_TEXT_LIMITS: dict[str, int] = {
    "text": SLANG_MAX_TEXT,
    "when": SLANG_MAX_WHEN,
    "meaning": SLANG_MAX_MEANING,
    "example": SLANG_MAX_EXAMPLE,
}
NO_ALERT_LABEL = "Nenhum aviso"
VOICE_BUSY_TEXT = "A voz está ocupada com o exemplo anterior. Espere terminar e ouça de novo."


def slang_choices() -> dict[str, list[tuple[str, str]]]:
    """(valor, rotulo) de cada seletor da tabela, na ordem das listas do Python."""
    return {
        "style": list(SLANG_STYLE_LABELS.items()),
        "intensity": list(SLANG_INTENSITY_LABELS.items()),
        "emotion": list(SLANG_EMOTION_LABELS.items()),
        "language": list(SLANG_LANGUAGE_LABELS.items()),
        "alert": [("", NO_ALERT_LABEL), *slang_alert_options()],
    }


def slang_rows(value: object) -> list[dict[str, Any]]:
    """A lista do app no formato de `as_dict()`; chave ausente ou valor que nao e lista vira lista vazia."""
    return [entry.as_dict() for entry in normalize_slang(value)]


class SlangDialog(QDialog):
    """Tabela editavel do dicionario de girias: ligar, editar, adicionar, remover e ouvir."""

    def __init__(
        self,
        entries: object,
        speak: Callable[[str], str | None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._speak = speak
        self._choices = slang_choices()
        self.setWindowTitle("Gírias do engenheiro — Apex AI")
        self.setMinimumSize(1080, 520)
        self.setStyleSheet(
            f"""
            QDialog {{ background: #101419; color: #eef3f8; font-family: '{FONT_FAMILY}'; }}
            QLabel {{ color: #95a4b8; font-size: 11px; }}
            QTableWidget {{
                background: #141b24; color: #eef3f8; border: 1px solid #263242;
                gridline-color: #263242; selection-background-color: #17364d;
            }}
            QHeaderView::section {{
                background: #18202a; color: #56c8ff; border: none; border-bottom: 1px solid #2c3847;
                padding: 6px; font-size: 11px; font-weight: 800;
            }}
            QTableCornerButton::section {{ background: #18202a; border: none; border-bottom: 1px solid #2c3847; }}
            QLineEdit, QComboBox {{
                background: #18202a; color: #eef3f8; border: 1px solid #2c3847;
                border-radius: 4px; padding: 3px 6px; font-size: 12px;
            }}
            QPushButton {{
                background: #1f2936; color: #eef3f8; border: 1px solid #324052;
                border-radius: 6px; padding: 8px 16px; font-weight: 700;
            }}
            QPushButton:hover {{ background: #293647; border-color: #56c8ff; }}
            QPushButton:disabled {{ color: #8090a4; border-color: #263242; }}
            """
        )
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)
        hint = QLabel(
            f"Até {SLANG_MAX_ENTRIES} expressões. O engenheiro usa uma delas quando a corrida combina com "
            "“quando usar”; a ligada a um aviso pode fechar a frase dele. As mudanças só valem depois de "
            "“Salvar e Aplicar” nas Configurações."
        )
        hint.setWordWrap(True)
        root.addWidget(hint)

        self.table = QTableWidget(0, len(SLANG_COLUMNS))
        self.table.setHorizontalHeaderLabels([header for _key, header, _width in SLANG_COLUMNS])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.horizontalHeader().setStretchLastSection(True)
        for col, (_key, _header, width) in enumerate(SLANG_COLUMNS):
            self.table.setColumnWidth(col, width)
        self.table.itemSelectionChanged.connect(self._refresh_buttons)
        root.addWidget(self.table, 1)

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet("color: #f5b82e; font-size: 11.5px; font-weight: 700;")
        root.addWidget(self.lbl_status)

        self.btn_add = QPushButton("Adicionar expressão")
        self.btn_add.clicked.connect(self._add)
        self.btn_remove = QPushButton("Remover a escolhida")
        self.btn_remove.clicked.connect(self._remove)
        self.btn_listen = QPushButton("Ouvir")
        self.btn_listen.setToolTip("Fala o exemplo da linha escolhida ou, sem exemplo, a expressão.")
        self.btn_listen.clicked.connect(self._listen)
        self.btn_cancel = QPushButton("Cancelar")
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_done = QPushButton("Concluir")
        self.btn_done.setStyleSheet("background: #13689c; border-color: #38bdf8;")
        self.btn_done.clicked.connect(self.accept)
        btns = QHBoxLayout()
        for button in (self.btn_add, self.btn_remove, self.btn_listen):
            btns.addWidget(button)
        btns.addStretch()
        for button in (self.btn_cancel, self.btn_done):
            btns.addWidget(button)
        for button in (self.btn_add, self.btn_remove, self.btn_listen, self.btn_cancel, self.btn_done):
            button.setAutoDefault(False)  # Enter num campo de texto nao fecha a tabela
        root.addLayout(btns)

        for entry in normalize_slang(entries):
            self._append_row(entry)
        self._refresh_buttons()

    # --- leitura

    def entries(self) -> list[dict[str, Any]]:
        """A lista como esta na tabela, no formato de `SlangEntry.as_dict()`."""
        return [self._read_row(row) for row in range(self.table.rowCount())]

    def _read_row(self, row: int) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for col, (key, _header, _width) in enumerate(SLANG_COLUMNS):
            if key == "enabled":
                values[key] = self.table.item(row, col).checkState() == Qt.CheckState.Checked
            elif key in SLANG_TEXT_LIMITS:
                values[key] = " ".join(self.table.cellWidget(row, col).text().split())
            else:
                values[key] = self.table.cellWidget(row, col).currentData()
        return SlangEntry(**values).as_dict()

    def _chosen_row(self) -> int:
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else -1

    def _row_of(self, widget: QObject) -> int:
        for row in range(self.table.rowCount()):
            for col in range(self.table.columnCount()):
                if self.table.cellWidget(row, col) is widget:
                    return row
        return -1

    # --- montagem

    def _append_row(self, entry: SlangEntry) -> int:
        row = self.table.rowCount()
        self.table.insertRow(row)
        for col, (key, _header, _width) in enumerate(SLANG_COLUMNS):
            value = getattr(entry, key)
            if key == "enabled":
                item = QTableWidgetItem()
                item.setFlags(
                    Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable
                )
                item.setCheckState(Qt.CheckState.Checked if value else Qt.CheckState.Unchecked)
                self.table.setItem(row, col, item)
                continue
            widget = self._text_cell(key, value) if key in SLANG_TEXT_LIMITS else self._choice_cell(key, value)
            widget.installEventFilter(self)
            self.table.setCellWidget(row, col, widget)
        return row

    @staticmethod
    def _text_cell(key: str, value: str) -> QLineEdit:
        edit = QLineEdit()
        edit.setMaxLength(SLANG_TEXT_LIMITS[key])
        edit.setText(value)
        edit.setCursorPosition(0)
        return edit

    def _choice_cell(self, key: str, value: str) -> QComboBox:
        combo = QComboBox()
        for choice, label in self._choices[key]:
            combo.addItem(label, choice)
        combo.setCurrentIndex(max(0, combo.findData(value)))
        combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        return combo

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        # Campo da linha em uso escolhe a linha: "Remover" e "Ouvir" valem para ela
        if event.type() == QEvent.Type.FocusIn:
            row = self._row_of(watched)
            if row >= 0 and row != self._chosen_row():
                self.table.selectRow(row)
        # A roda do mouse sobre um seletor rola a tabela em vez de trocar o valor sem o usuario ver
        elif event.type() == QEvent.Type.Wheel and isinstance(watched, QComboBox):
            QApplication.sendEvent(self.table.viewport(), event)
            return True
        return super().eventFilter(watched, event)

    # --- acoes

    def _say(self, text: str) -> None:
        self.lbl_status.setText(text)

    def _refresh_buttons(self) -> None:
        chosen = self._chosen_row() >= 0
        self.btn_add.setEnabled(self.table.rowCount() < SLANG_MAX_ENTRIES)
        self.btn_remove.setEnabled(chosen)
        self.btn_listen.setEnabled(chosen and self._speak is not None)

    def _add(self) -> None:
        if self.table.rowCount() >= SLANG_MAX_ENTRIES:
            self._say(f"O dicionário de gírias aceita até {SLANG_MAX_ENTRIES} expressões.")
            return
        row = self._append_row(SlangEntry(text="", when=""))
        self.table.selectRow(row)
        self.table.scrollToBottom()
        self.table.cellWidget(row, 1).setFocus()
        self._say("")
        self._refresh_buttons()

    def _remove(self) -> None:
        row = self._chosen_row()
        if row < 0:
            return
        self.table.removeRow(row)
        self.table.clearSelection()  # um segundo clique nao leva a vizinha junto
        self._say("")
        self._refresh_buttons()

    def _listen(self) -> None:
        row = self._chosen_row()
        if row < 0 or self._speak is None:
            return
        entry = self._read_row(row)
        try:
            spoken = self._speak(entry["example"] or entry["text"])
        except ValueError as exc:
            self._say(str(exc))
            return
        self._say(f"Falando: “{spoken}”" if spoken else VOICE_BUSY_TEXT)

    def accept(self) -> None:
        # Mesmo motivo que o app daria em "Salvar e Aplicar" (interface/dicionario-validado), ja com a tabela aberta
        problem = slang_problem(self.entries())
        if problem:
            self._say(f"{problem[0].upper()}{problem[1:]}.")
            return
        super().accept()
