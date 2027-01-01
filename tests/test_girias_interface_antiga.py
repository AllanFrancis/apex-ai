"""Interface antiga (PySide6): a tabela de girias do engenheiro e o caminho dela ate "Salvar e Aplicar"."""

from __future__ import annotations

import copy
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QFocusEvent, QWheelEvent
from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QLineEdit
import pytest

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
    slang_alert_options,
    slang_problem,
)
from src.audio.player import AudioPlayer
from src.audio.voice_listener import WakeWordVoiceListener
from src.main import RaceEngineerApp
from src.telemetry.monitor import load_settings
from src.ui.desktop import settings_dialog
from src.ui.desktop.settings_dialog import LEGACY_OVERLAY_LABELS, RULE_LABELS, SettingsDialog
from src.ui.desktop.slang_dialog import (
    NO_ALERT_LABEL,
    SLANG_COLUMNS,
    SLANG_TEXT_LIMITS,
    VOICE_BUSY_TEXT,
    SlangDialog,
    slang_rows,
)

ROOT = Path(__file__).resolve().parents[1]
COL = {key: index for index, (key, _header, _width) in enumerate(SLANG_COLUMNS)}
AS_DICT_KEYS = list(SlangEntry("a", "b").as_dict())
ALERT_KEY = slang_alert_options()[0][0]
ACCEPTED = QDialog.DialogCode.Accepted


def _entries() -> list[dict[str, Any]]:
    return [
        SlangEntry("bora", "largada ou relargada", "parceiro", True, "alta", "empolgacao", "pt",
                   "vamos com tudo", "Bora, pista livre!", ALERT_KEY).as_dict(),
        SlangEntry("send it", "ultrapassagem limpa", "resenha", False, "media", "", "en", "", "", "").as_dict(),
        SlangEntry("respira", "depois de um erro", "parceiro", True, "baixa", "calma", "pt",
                   "manter a calma", "", "").as_dict(),
    ]


def _many(count: int) -> list[dict[str, Any]]:
    return [SlangEntry(f"giria {index}", "em qualquer momento").as_dict() for index in range(count)]


def _cfg(slang: list[dict[str, Any]] | None) -> dict[str, Any]:
    cfg: dict[str, Any] = {
        "ai": {"configured": False, "api_key_masked": ""},
        "voice": {
            "enabled": True, "mode": "ptt", "stt_provider": "whisper", "ptt_binding": "joy:0:5",
            "wake_words": ["apex", "engenheiro"], "mic_device": None, "energy_threshold": 0.015,
        },
        "audio": {
            "radio_filter": True, "engineer_style": "parceiro", "tts_provider": "piper", "piper_speed": 1.18,
            "edge_rate": "+40%", "output_device": None,
        },
        "alerts": {"rules": {rule_id: True for rule_id in RULE_LABELS}},
        "overlays": {
            "locked": True, "scale": 1.0, "opacity": 0.95, "standings_rows": 10, "relative_each_side": 4,
            **{oid: {"enabled": False} for oid, _label in LEGACY_OVERLAY_LABELS},
        },
        "ui": {"minimize_to_tray": False, "start_minimized_to_tray": False},
        "auto_fuel": {"enabled": False, "safety_margin_laps": 0.7, "trigger_mode": "on_pit_entry"},
        "obs": {"enabled": False, "port": 4747},
    }
    if slang is not None:
        cfg["audio"]["engineer_slang"] = slang
    return cfg


class FakeApp:
    """So o que o dialogo usa do app; guarda os pedidos de gravacao e o que o "Ouvir" mandou falar."""

    def __init__(self, cfg: dict[str, Any]) -> None:
        self.cfg = cfg
        self.patches: list[dict[str, Any]] = []
        self.spoken: list[str] = []
        self.obs_server = SimpleNamespace(preview_mode=False, set_preview_mode=lambda _on: None)
        self.strategist = SimpleNamespace(is_configured=False)

    def get_public_settings(self) -> dict[str, Any]:
        return copy.deepcopy(self.cfg)

    def apply_settings_update(self, patch: dict[str, Any]) -> dict[str, Any]:
        self.patches.append(patch)
        return {}

    def speak_slang_example(self, text: object) -> str | None:
        self.spoken.append(str(text))
        return str(text)


@pytest.fixture
def qt(monkeypatch):
    """Qt sem janela e sem a placa de som da maquina."""
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(WakeWordVoiceListener, "list_input_devices", staticmethod(lambda: []))
    monkeypatch.setattr(AudioPlayer, "list_output_devices", staticmethod(lambda: []))


@pytest.fixture
def slang_window(monkeypatch):
    """Troca o `exec` da tabela: o teste mexe nela e diz se conclui ou cancela. Devolve as tabelas abertas."""
    opened: list[SlangDialog] = []

    def install(action: Callable[[SlangDialog], None], *, conclude: bool = True) -> list[SlangDialog]:
        def fake_exec(dialog: SlangDialog) -> int:
            opened.append(dialog)
            action(dialog)
            dialog.accept() if conclude else dialog.reject()
            return dialog.result()

        monkeypatch.setattr(SlangDialog, "exec", fake_exec)
        return opened

    return install


@pytest.fixture
def real_app(tmp_path: Path, monkeypatch, qt):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    cfg = load_settings(Path("config/settings.default.yaml"))
    cfg["ui"] = {"show_discord_card": False}
    cfg["obs"] = {"enabled": False, "port": 14799}
    app = RaceEngineerApp(
        cfg,
        config_path=tmp_path / "settings.yaml",
        env_path=tmp_path / ".env",
        mode="mock",
        dry_run_audio=True,
        enable_voice=False,
    )
    yield app
    app.stop()


def _cell(dlg: SlangDialog, row: int, key: str):
    return dlg.table.cellWidget(row, COL[key])


def _pick(dlg: SlangDialog, row: int, key: str, value: str) -> None:
    combo = _cell(dlg, row, key)
    assert combo.findData(value) >= 0, (key, value)
    combo.setCurrentIndex(combo.findData(value))


def _check(dlg: SlangDialog, row: int, on: bool) -> None:
    dlg.table.item(row, COL["enabled"]).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)


def _fill_new_row(dlg: SlangDialog) -> dict[str, Any]:
    """Adiciona uma linha e preenche os 10 campos; devolve o que a linha deve virar."""
    dlg.btn_add.click()
    row = dlg.table.rowCount() - 1
    _cell(dlg, row, "text").setText("voa moleque")
    _cell(dlg, row, "when").setText("melhor volta da sessão")
    _cell(dlg, row, "meaning").setText("andou muito")
    _cell(dlg, row, "example").setText("Voa moleque, melhor volta!")
    _pick(dlg, row, "style", "resenha")
    _pick(dlg, row, "intensity", "alta")
    _pick(dlg, row, "emotion", "comemoracao")
    _pick(dlg, row, "language", "pt")
    _pick(dlg, row, "alert", ALERT_KEY)
    return SlangEntry("voa moleque", "melhor volta da sessão", "resenha", True, "alta", "comemoracao", "pt",
                      "andou muito", "Voa moleque, melhor volta!", ALERT_KEY).as_dict()


# --- a tabela


def test_tabela_mostra_a_lista_do_app_com_os_dez_campos(qt) -> None:
    """interface/antiga-edita-girias: uma linha por expressao, os 10 campos de as_dict() e a lista devolvida igual."""
    entries = _entries()
    dlg = SlangDialog(entries)
    assert dlg.table.rowCount() == 3 and dlg.table.columnCount() == 10
    assert sorted(COL) == sorted(AS_DICT_KEYS)
    assert [dlg.table.horizontalHeaderItem(col).text() for col in range(10)] == [
        "Ligada", "Expressão", "Quando usar", "Estilo", "Intensidade", "Emoção", "Idioma", "Significado",
        "Exemplo", "Aviso ligado",
    ]
    for row, entry in enumerate(entries):
        ligada = dlg.table.item(row, COL["enabled"])
        assert ligada.flags() & Qt.ItemFlag.ItemIsUserCheckable  # caixa de marcar
        assert (ligada.checkState() == Qt.CheckState.Checked) is entry["enabled"]
        for key in ("text", "when", "meaning", "example"):
            assert isinstance(_cell(dlg, row, key), QLineEdit) and _cell(dlg, row, key).text() == entry[key], key
        for key in ("style", "intensity", "emotion", "language", "alert"):
            assert isinstance(_cell(dlg, row, key), QComboBox) and _cell(dlg, row, key).currentData() == entry[key], key
    assert _cell(dlg, 0, "style").currentText() == SLANG_STYLE_LABELS["parceiro"]
    assert _cell(dlg, 1, "language").currentText() == SLANG_LANGUAGE_LABELS["en"]
    assert _cell(dlg, 0, "alert").currentText() == dict(slang_alert_options())[ALERT_KEY]
    # sem mexer, devolve o que recebeu, no formato e na ordem de as_dict()
    assert dlg.entries() == entries
    assert all(list(entry) == AS_DICT_KEYS for entry in dlg.entries())
    assert slang_problem(dlg.entries()) is None


def test_tabela_mostra_o_dicionario_de_fabrica_do_app_de_verdade(real_app) -> None:
    """interface/antiga-edita-girias: a tabela aberta pelas Configuracoes traz a lista que o app serve."""
    served = real_app.get_public_settings()["audio"]["engineer_slang"]
    assert len(served) >= 1 and all(list(entry) == AS_DICT_KEYS for entry in served)
    dlg = SlangDialog(served, speak=real_app.speak_slang_example)
    assert dlg.table.rowCount() == len(served)
    assert dlg.entries() == served


def test_rotulos_e_opcoes_vem_das_listas_do_python(qt) -> None:
    """interface/antiga-edita-girias: cada seletor tem os valores e rotulos de src/ai/slang.py, na mesma ordem."""
    dlg = SlangDialog(_entries())
    expected = {
        "style": list(SLANG_STYLE_LABELS.items()),
        "intensity": list(SLANG_INTENSITY_LABELS.items()),
        "emotion": list(SLANG_EMOTION_LABELS.items()),
        "language": list(SLANG_LANGUAGE_LABELS.items()),
        "alert": [("", NO_ALERT_LABEL), *slang_alert_options()],
    }
    for row in range(dlg.table.rowCount()):
        for key, options in expected.items():
            combo = _cell(dlg, row, key)
            assert [(combo.itemData(i), combo.itemText(i)) for i in range(combo.count())] == options, key
    assert len(slang_alert_options()) >= 1
    # nenhuma lista de rotulos repetida no dialogo: os textos so existem em src/ai/slang.py
    source = (ROOT / "src/ui/desktop/slang_dialog.py").read_text(encoding="utf-8")
    labels = [*SLANG_STYLE_LABELS.values(), *SLANG_INTENSITY_LABELS.values(), *SLANG_EMOTION_LABELS.values(),
              *SLANG_LANGUAGE_LABELS.values(), *(label for _key, label in slang_alert_options())]
    for label in labels:
        assert f'"{label}"' not in source, label


def test_textos_tem_o_limite_de_caracteres_de_cada_campo(qt) -> None:
    """interface/antiga-edita-girias: expressao 40, quando usar 80, significado 80 e exemplo 120, nos dois lados."""
    assert SLANG_TEXT_LIMITS == {
        "text": SLANG_MAX_TEXT, "when": SLANG_MAX_WHEN, "meaning": SLANG_MAX_MEANING, "example": SLANG_MAX_EXAMPLE,
    }
    dlg = SlangDialog(_entries())
    for key, limit in SLANG_TEXT_LIMITS.items():
        edit = _cell(dlg, 0, key)
        assert edit.maxLength() == limit, key
        edit.setText("x" * limit)
        assert dlg.entries()[0][key] == "x" * limit  # no limite: inteiro
        edit.setText("x" * (limit + 1))
        assert dlg.entries()[0][key] == "x" * limit  # um a mais: o campo nao deixa passar
    assert slang_problem(dlg.entries()) is None


def test_editar_adicionar_e_remover_mudam_a_lista_devolvida(qt) -> None:
    """interface/antiga-edita-girias: cada campo editado, a linha nova e a linha removida aparecem em entries()."""
    entries = _entries()
    dlg = SlangDialog(entries)
    _check(dlg, 0, False)
    _check(dlg, 1, True)
    _cell(dlg, 1, "text").setText("  manda   ver ")  # espaco sobrando sai, como o app guarda
    _cell(dlg, 1, "when").setText("ultrapassagem decidida")
    _cell(dlg, 1, "meaning").setText("ataca")
    _cell(dlg, 1, "example").setText("Manda ver na curva 1!")
    _pick(dlg, 1, "style", "parceiro")
    _pick(dlg, 1, "intensity", "alta")
    _pick(dlg, 1, "emotion", "incentivo")
    _pick(dlg, 1, "language", "pt")
    _pick(dlg, 1, "alert", ALERT_KEY)
    edited = SlangEntry("manda ver", "ultrapassagem decidida", "parceiro", True, "alta", "incentivo", "pt",
                        "ataca", "Manda ver na curva 1!", ALERT_KEY).as_dict()
    assert dlg.entries() == [{**entries[0], "enabled": False}, edited, entries[2]]

    added = _fill_new_row(dlg)
    assert dlg.table.rowCount() == 4 and dlg.entries()[3] == added
    assert dlg._chosen_row() == 3  # a linha nova ja fica escolhida

    dlg.table.selectRow(0)
    dlg.btn_remove.click()
    assert dlg.entries() == [edited, entries[2], added]
    # depois de remover nada fica escolhido: um segundo clique nao leva a vizinha
    assert dlg._chosen_row() == -1 and not dlg.btn_remove.isEnabled()
    dlg._remove()
    assert dlg.entries() == [edited, entries[2], added]
    assert slang_problem(dlg.entries()) is None and all(list(entry) == AS_DICT_KEYS for entry in dlg.entries())


def test_remover_antes_de_adicionar_e_a_linha_nova_com_os_padroes(qt) -> None:
    """interface/antiga-edita-girias: as operacoes em outra ordem, e a linha nova nasce ligada e vazia."""
    entries = _entries()
    dlg = SlangDialog(entries)
    dlg.table.selectRow(2)
    dlg.btn_remove.click()
    dlg.table.selectRow(0)
    dlg.btn_remove.click()
    assert dlg.entries() == [entries[1]]
    dlg.btn_add.click()
    assert dlg.entries() == [entries[1], SlangEntry("", "").as_dict()]
    assert dlg.entries()[1]["enabled"] is True and dlg.entries()[1]["alert"] == ""
    dlg.table.selectRow(0)
    dlg.btn_remove.click()
    dlg.table.selectRow(0)
    dlg.btn_remove.click()
    assert dlg.entries() == [] and not dlg.btn_remove.isEnabled() and not dlg.btn_listen.isEnabled()


def test_adicionar_para_no_limite_de_expressoes(qt) -> None:
    """interface/antiga-edita-girias: com 39 cabe mais uma; com 40 o botao desliga e nada entra; removeu, volta."""
    dlg = SlangDialog(_many(SLANG_MAX_ENTRIES - 1))
    assert dlg.table.rowCount() == 39 and dlg.btn_add.isEnabled()
    dlg.btn_add.click()
    assert dlg.table.rowCount() == SLANG_MAX_ENTRIES == 40 and not dlg.btn_add.isEnabled()
    dlg._add()
    assert dlg.table.rowCount() == 40 and str(SLANG_MAX_ENTRIES) in dlg.lbl_status.text()
    dlg.table.selectRow(39)
    dlg.btn_remove.click()
    assert dlg.table.rowCount() == 39 and dlg.btn_add.isEnabled() and dlg.lbl_status.text() == ""


def test_campo_em_uso_escolhe_a_linha_e_a_roda_nao_troca_o_seletor(qt) -> None:
    """interface/antiga-edita-girias: "remover" e "Ouvir" valem para a linha do campo em que o usuario esta."""
    dlg = SlangDialog(_entries(), speak=lambda text: text)
    assert dlg._chosen_row() == -1 and not dlg.btn_remove.isEnabled() and not dlg.btn_listen.isEnabled()
    QApplication.sendEvent(_cell(dlg, 1, "when"), QFocusEvent(QEvent.Type.FocusIn))
    assert dlg._chosen_row() == 1 and dlg.btn_remove.isEnabled() and dlg.btn_listen.isEnabled()
    QApplication.sendEvent(_cell(dlg, 2, "emotion"), QFocusEvent(QEvent.Type.FocusIn))
    assert dlg._chosen_row() == 2
    combo = _cell(dlg, 0, "intensity")
    before = combo.currentIndex()
    for delta in (-120, 120):
        wheel = QWheelEvent(QPointF(4, 4), QPointF(4, 4), QPoint(0, 0), QPoint(0, delta), Qt.MouseButton.NoButton,
                            Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(combo, wheel)
        assert combo.currentIndex() == before
    assert dlg.entries() == _entries()


def test_ouvir_fala_o_exemplo_ou_a_expressao_da_linha_escolhida(qt) -> None:
    """interface/antiga-edita-girias: "Ouvir" chama speak_slang_example com o exemplo; sem exemplo, com a expressao."""
    fake = FakeApp(_cfg(_entries()))
    dlg = SlangDialog(_entries(), speak=fake.speak_slang_example)
    assert not dlg.btn_listen.isEnabled()  # sem linha escolhida nao ha o que ouvir
    dlg._listen()
    assert fake.spoken == []
    dlg.table.selectRow(0)
    dlg.btn_listen.click()
    assert fake.spoken == ["Bora, pista livre!"] and "Bora, pista livre!" in dlg.lbl_status.text()
    dlg.table.selectRow(1)
    dlg.btn_listen.click()
    assert fake.spoken == ["Bora, pista livre!", "send it"]
    # vale o que esta escrito agora na linha, nao o que veio do app
    _cell(dlg, 1, "example").setText("Send it, campeão!")
    dlg.btn_listen.click()
    assert fake.spoken[-1] == "Send it, campeão!"
    _cell(dlg, 1, "example").setText("   ")
    _cell(dlg, 1, "text").setText("vai")
    dlg.btn_listen.click()
    assert fake.spoken[-1] == "vai" and len(fake.spoken) == 4
    # sem quem fale (app sem a funcao), o botao fica desligado mesmo com a linha escolhida
    mute = SlangDialog(_entries())
    mute.table.selectRow(0)
    assert not mute.btn_listen.isEnabled() and mute.btn_remove.isEnabled()


def test_ouvir_mostra_a_voz_ocupada_e_o_texto_recusado(real_app) -> None:
    """interface/antiga-edita-girias: voz ocupada e texto invalido aparecem na tabela, com o motivo do app."""
    busy = SlangDialog(_entries(), speak=lambda _text: None)
    busy.table.selectRow(0)
    busy.btn_listen.click()
    assert busy.lbl_status.text() == VOICE_BUSY_TEXT

    calls: list[object] = []

    def speak(text: object) -> str | None:
        calls.append(text)
        return real_app.speak_slang_example(text)

    dlg = SlangDialog(_entries(), speak=speak)
    dlg.btn_add.click()  # linha nova: sem exemplo e sem expressao
    dlg.btn_listen.click()
    assert calls == [""] and "1 a 120 caracteres" in dlg.lbl_status.text()
    dlg.table.selectRow(0)
    dlg.btn_listen.click()
    assert calls[-1] == "Bora, pista livre!" and "Bora, pista livre!" in dlg.lbl_status.text()


def test_concluir_com_linha_invalida_mostra_o_motivo_e_nao_fecha(qt) -> None:
    """interface/antiga-edita-girias: o motivo da recusa aparece na tabela, que continua aberta com tudo como estava."""
    dlg = SlangDialog(_entries())
    dlg.btn_add.click()
    _cell(dlg, 3, "text").setText("foguete")  # falta o "quando usar"
    dlg.btn_done.click()
    assert dlg.result() != ACCEPTED
    problem = slang_problem(dlg.entries())
    assert problem.startswith("a gíria 4 precisa dizer quando usar")
    assert dlg.lbl_status.text() == f"A{problem[1:]}." and dlg.table.rowCount() == 4
    _cell(dlg, 3, "when").setText("reta longa")
    _cell(dlg, 3, "text").setText("BORA")  # repetida, so muda a caixa
    dlg.btn_done.click()
    assert dlg.result() != ACCEPTED and "repetida" in dlg.lbl_status.text()
    _cell(dlg, 3, "text").setText("foguete")
    dlg.btn_done.click()
    assert dlg.result() == ACCEPTED and slang_problem(dlg.entries()) is None


# --- as Configuracoes


def test_botao_de_girias_fica_junto_do_estilo_e_abre_a_tabela_com_a_lista(qt, slang_window) -> None:
    """interface/antiga-edita-girias: o botao "Gírias do engenheiro…" abre a tabela com a lista do app e o "Ouvir" dele."""
    fake = FakeApp(_cfg(_entries()))
    dlg = SettingsDialog(fake)
    assert dlg.btn_slang.text() == "Gírias do engenheiro…"
    layout = dlg.cb_engineer_style.parentWidget().layout()
    assert layout.indexOf(dlg.btn_slang) == layout.indexOf(dlg.cb_engineer_style) + 1

    def listen(table: SlangDialog) -> None:
        assert table.entries() == _entries() and table.parent() is dlg
        table.table.selectRow(0)
        table.btn_listen.click()

    opened = slang_window(listen)
    dlg.btn_slang.click()
    assert len(opened) == 1 and fake.spoken == ["Bora, pista livre!"]
    dlg._save()
    assert fake.patches == [] and dlg.result() == ACCEPTED  # abrir, ouvir e concluir sem mudar: nada enviado


def test_salvar_sem_mexer_nas_girias_nao_envia_a_lista(qt, slang_window) -> None:
    """interface/antiga-edita-girias e interface/antiga-salva-a-diferenca: a lista so viaja quando mudou."""
    fake = FakeApp(_cfg(_entries()))
    dlg = SettingsDialog(fake)
    assert dlg._read_fields()["audio"]["engineer_slang"] == _entries()  # esta no retrato
    dlg._save()
    assert fake.patches == []

    fake = FakeApp(_cfg(_entries()))
    dlg = SettingsDialog(fake)
    dlg.chk_radio.setChecked(False)
    dlg._select_combo(dlg.cb_engineer_style, "resenha")
    dlg._save()
    assert fake.patches == [{"audio": {"radio_filter": False, "engineer_style": "resenha"}}]

    # mudou e voltou ao que era: vale o valor final contra o retrato
    fake = FakeApp(_cfg(_entries()))
    dlg = SettingsDialog(fake)
    slang_window(lambda table: _check(table, 0, False))
    dlg.btn_slang.click()
    assert dlg._slang[0]["enabled"] is False
    slang_window(lambda table: _check(table, 0, True))
    dlg.btn_slang.click()
    dlg._save()
    assert fake.patches == []

    # mexeu e cancelou a tabela: a lista das Configuracoes fica a que estava
    fake = FakeApp(_cfg(_entries()))
    dlg = SettingsDialog(fake)
    slang_window(lambda table: (_check(table, 0, False), table.btn_add.click()), conclude=False)
    dlg.btn_slang.click()
    assert dlg._slang == _entries()
    dlg._save()
    assert fake.patches == []


def test_configuracao_sem_a_chave_abre_vazia_e_nao_envia_nada(qt, slang_window) -> None:
    """interface/antiga-edita-girias: app sem engineer_slang (ou com outro tipo) vira lista vazia e nao inventa mudanca."""
    assert slang_rows(None) == [] and slang_rows("bora") == [] and slang_rows({"text": "bora"}) == []
    for slang in (None, "bora", 7):
        fake = FakeApp(_cfg(None))
        if slang is not None:
            fake.cfg["audio"]["engineer_slang"] = slang
        dlg = SettingsDialog(fake)
        opened = slang_window(lambda _table: None)
        dlg.btn_slang.click()
        assert opened[-1].table.rowCount() == 0
        dlg.chk_radio.setChecked(False)
        dlg._save()
        assert fake.patches == [{"audio": {"radio_filter": False}}]
    # e o que for adicionado ali viaja como lista inteira
    fake = FakeApp(_cfg(None))
    dlg = SettingsDialog(fake)
    added: list[dict[str, Any]] = []
    slang_window(lambda table: added.append(_fill_new_row(table)))
    dlg.btn_slang.click()
    dlg._save()
    assert fake.patches == [{"audio": {"engineer_slang": added}}]


def test_salvar_depois_de_mudar_envia_a_lista_inteira_e_o_app_aceita(real_app, slang_window) -> None:
    """interface/antiga-edita-girias: a lista vai inteira, no formato de as_dict(), e o app de verdade a aplica."""
    app = real_app
    before = app.get_public_settings()["audio"]["engineer_slang"]
    assert len(before) >= 3
    sent: list[dict[str, Any]] = []
    apply = app.apply_settings_update
    app.apply_settings_update = lambda patch: (sent.append(copy.deepcopy(patch)), apply(patch))[1]
    dlg = SettingsDialog(app)
    added: list[dict[str, Any]] = []

    def edit(table: SlangDialog) -> None:
        _check(table, 0, not before[0]["enabled"])
        _cell(table, 1, "when").setText("quando a volta encaixa")
        added.append(_fill_new_row(table))
        table.table.selectRow(2)
        table.btn_remove.click()

    slang_window(edit)
    dlg.btn_slang.click()
    dlg._save()
    expected = [
        {**before[0], "enabled": not before[0]["enabled"]},
        {**before[1], "when": "quando a volta encaixa"},
        *before[3:],
        added[0],
    ]
    assert sent == [{"audio": {"engineer_slang": expected}}]  # so a lista, e inteira
    assert all(list(entry) == AS_DICT_KEYS for entry in sent[0]["audio"]["engineer_slang"])
    assert slang_problem(sent[0]["audio"]["engineer_slang"]) is None
    assert dlg.result() == ACCEPTED
    assert app.get_public_settings()["audio"]["engineer_slang"] == expected
    # reaberto, o dialogo parte da lista nova e nao reenvia nada
    again = SettingsDialog(app)
    again._save()
    assert len(sent) == 1


def test_recusa_do_app_aparece_com_o_motivo_e_o_dialogo_continua_aberto(real_app, monkeypatch, slang_window) -> None:
    """interface/antiga-edita-girias: o ValueError do app vira aviso com o motivo; nada e aplicado nem fechado."""
    app = real_app
    before = app.get_public_settings()["audio"]["engineer_slang"]
    shown: list[str] = []
    monkeypatch.setattr(
        settings_dialog, "QMessageBox", SimpleNamespace(warning=lambda _parent, _title, text: shown.append(text))
    )
    dlg = SettingsDialog(app)
    dlg._slang = [*before, dict(before[0])]  # expressao repetida: o app recusa a lista inteira
    dlg.chk_radio.setChecked(not dlg.chk_radio.isChecked())
    dlg._save()
    assert len(shown) == 1 and "repetida no dicionário de gírias" in shown[0]
    assert dlg.result() != ACCEPTED
    assert app.get_public_settings()["audio"]["engineer_slang"] == before  # recusa deixa tudo como estava
    assert app.get_public_settings()["audio"]["radio_filter"] is not dlg.chk_radio.isChecked()

    # a tabela reabre com o que o usuario deixou; corrigido, o mesmo "Salvar e Aplicar" passa
    def fix(table: SlangDialog) -> None:
        assert table.table.rowCount() == len(before)  # a repetida nao cabe na tabela
        _check(table, 0, not before[0]["enabled"])

    slang_window(fix)
    dlg.btn_slang.click()
    dlg._save()
    assert len(shown) == 1 and dlg.result() == ACCEPTED
    assert app.get_public_settings()["audio"]["engineer_slang"][0]["enabled"] is not before[0]["enabled"]
    assert app.get_public_settings()["audio"]["radio_filter"] is dlg.chk_radio.isChecked()


def test_tabela_recusada_ao_concluir_nao_muda_a_lista_das_configuracoes(qt, slang_window) -> None:
    """interface/antiga-edita-girias: linha invalida segura a tabela aberta e a lista das Configuracoes nao muda."""
    fake = FakeApp(_cfg(_entries()))
    dlg = SettingsDialog(fake)
    opened = slang_window(lambda table: table.btn_add.click())  # linha nova em branco: o concluir e recusado
    dlg.btn_slang.click()
    assert opened[0].result() != ACCEPTED and "expressão de 1 a 40 caracteres" in opened[0].lbl_status.text()
    assert dlg._slang == _entries()
    dlg._save()
    assert fake.patches == []
