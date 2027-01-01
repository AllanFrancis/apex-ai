"""Voz feminina offline Helena: catalogo, download com endereco preso e hash, troca por comando e pelo pedido de voz feminina."""
from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any, Iterator
from unittest.mock import patch

import pytest

from src.actions.command_router import CommandRouter
from src.ai.strategist import ENGINEER_SYSTEM_PROMPT
from src.audio import model_paths
from src.audio.local_stt import RACING_STT_PROMPT
from src.audio.model_paths import PIPER_VOICE_SHA256, PIPER_VOICE_URLS
from src.audio.tts_client import VOICE_CATALOG
from src.main import RaceEngineerApp
from src.telemetry.monitor import load_settings
from src.telemetry.state import RaceState
from src.ui.help_content import help_facts

ROOT = Path(__file__).resolve().parents[1]
HELENA = "pt_BR-helena-medium"
HELENA_ID = f"piper:{HELENA}"
OFFICIAL = ("pt_BR-faber-medium", "pt_BR-cadu-medium", "pt_BR-jeff-medium", "pt_BR-edresson-medium")


@pytest.fixture
def app(tmp_path: Path) -> Iterator[RaceEngineerApp]:
    cfg = load_settings(ROOT / "config" / "settings.default.yaml")
    cfg["obs"] = {"enabled": False, "port": 14888}
    built = RaceEngineerApp(
        cfg, config_path=tmp_path / "settings.yaml", env_path=tmp_path / ".env", mode="mock", dry_run_audio=True,
        enable_voice=False,
    )
    try:
        yield built
    finally:
        built.stop()


class _FakeResp(io.BytesIO):
    def __enter__(self) -> "_FakeResp":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()


def _catalog(*installed: str) -> list[dict[str, Any]]:
    """O catalogo com as vozes online no ar e so as Piper de `installed` no disco."""
    return [{**v, "installed": v["provider"] != "piper" or v["voice"] in installed} for v in VOICE_CATALOG]


# ------------------------------------------------------------------ voz/voz-helena-offline


def test_helena_e_a_quinta_voz_offline_do_catalogo() -> None:
    """voz/voz-helena-offline: feminina, pt-BR, offline no Piper, 63 MB, depois das quatro oficiais."""
    offline = [v for v in VOICE_CATALOG if v["mode"] == "offline"]
    assert [v["voice"] for v in offline] == [*OFFICIAL, HELENA]
    helena = offline[-1]
    assert helena == {
        "id": HELENA_ID, "provider": "piper", "voice": HELENA, "label": "Helena (Feminina Local)", "lang": "pt-BR",
        "mode": "offline", "gender": "F", "size_mb": 63,
    }
    assert len(VOICE_CATALOG) == 9 and len({v["id"] for v in VOICE_CATALOG}) == 9
    assert [v["voice"] for v in VOICE_CATALOG if v["gender"] == "F" and v["mode"] == "offline"] == [HELENA]
    # a primeira do catalogo continua a Faber: e ela a voz de fabrica e a reserva sem internet (voz/reserva-sem-internet)
    assert VOICE_CATALOG[0]["voice"] == "pt_BR-faber-medium" == model_paths.DEFAULT_PIPER_VOICE


def test_helena_aparece_em_tudo_o_que_le_o_catalogo(app: RaceEngineerApp) -> None:
    """voz/voz-helena-offline e interface/ajuda-numeros-da-lista: Ajuda, resposta local e prompt contam 9 vozes, 5 offline."""
    payload = help_facts()
    assert payload["offline_voices"][-1] == "Helena" and len(payload["offline_voices"]) == 5
    assert len(payload["online_voices"]) == 4
    reply = app.strategist._router.try_handle_factual_query("quais vozes você tem", RaceState(connected=True)).reply
    assert "Temos 9 vozes: 5 funcionam sem internet e 4 são online." in reply
    assert (
        "O Apex AI tem 9 vozes disponíveis (5 offline: Faber, Cadu, Jeff, Edresson e Helena; "
        "4 online: Antônio, Francisca, Duarte e Raquel)"
    ) in ENGINEER_SYSTEM_PROMPT
    assert "Edresson, Helena, Antônio" in RACING_STT_PROMPT  # o reconhecimento de voz conhece o nome


@pytest.mark.parametrize(
    "phrase",
    [
        "trocar voz para Helena", "troca a voz para a Helena", "muda a voz pra helena", "quero a voz da Helena",
        "trocar voz para Elena", "troca a voz pra Elena.",  # como o reconhecimento costuma transcrever
    ],
)
def test_comando_de_troca_aceita_helena_e_elena(phrase: str) -> None:
    """voz/voz-helena-offline: o nome troca a voz, tambem quando vem transcrito sem o H."""
    actions = CommandRouter.parse_local_actions(phrase)
    assert [(a.name, a.params) for a in actions] == [("set_voice", {"voice": "helena"})]


def test_elena_fora_de_pedido_de_voz_nao_vira_helena() -> None:
    """voz/voz-helena-offline: a correcao so vale depois de "voz"; um piloto chamado Elena continua Elena."""
    from src.actions.command_router import _fix_stt_typos

    assert _fix_stt_typos("qual o gap pra elena") == "qual o gap pra elena"
    assert _fix_stt_typos("trocar voz para elena") == "trocar voz para helena"
    assert _fix_stt_typos("voz elena") == "voz helena"
    assert CommandRouter.parse_local_actions("a elena esta na frente") == []


# ------------------------------------------------------------------ voz/troca-de-voz-na-pista


def test_endereco_da_helena_e_preso_a_um_commit_e_tem_hash() -> None:
    """voz/troca-de-voz-na-pista: cinco vozes na lista; as oficiais do Piper e a Helena por commit, com SHA-256."""
    assert list(PIPER_VOICE_URLS) == [*OFFICIAL, HELENA]
    for voice in OFFICIAL:
        for url in PIPER_VOICE_URLS[voice]:
            assert url.startswith("https://huggingface.co/rhasspy/piper-voices/resolve/main/pt/pt_BR/"), url
        assert voice not in PIPER_VOICE_SHA256
    base = (
        "https://huggingface.co/brunodbarros/piper-tts-pt_BR-helena-medium/resolve/"
        "6788f423a3b8af669f19b7155b5070df3d35c00e/"
    )
    assert PIPER_VOICE_URLS[HELENA] == (f"{base}{HELENA}.onnx", f"{base}{HELENA}.onnx.json")
    assert "/resolve/main/" not in "".join(PIPER_VOICE_URLS[HELENA])
    assert list(PIPER_VOICE_SHA256) == [HELENA]
    assert all(len(h) == 64 and set(h) <= set("0123456789abcdef") for h in PIPER_VOICE_SHA256[HELENA])


def test_download_da_helena_so_grava_o_que_confere(tmp_path: Path) -> None:
    """voz/troca-de-voz-na-pista: hash certo grava os dois arquivos; hash errado apaga o temporario e falha com o motivo."""
    model, config = b"modelo-da-helena", b'{"audio": {"sample_rate": 22050}}'
    good = (hashlib.sha256(model).hexdigest(), hashlib.sha256(config).hexdigest())
    served: list[str] = []

    def fake_urlopen(req, timeout=45.0):
        served.append(req.full_url)
        return _FakeResp(model if req.full_url.endswith(".onnx") else config)

    def download(hashes: tuple[str, str], where: Path) -> tuple[Path, Path]:
        with (
            patch.object(model_paths, "get_writable_piper_dir", return_value=where),
            patch.object(model_paths.urllib.request, "urlopen", side_effect=fake_urlopen),
            patch.dict(model_paths.PIPER_VOICE_SHA256, {HELENA: hashes}),
        ):
            return model_paths.download_piper_voice(HELENA)

    ok_dir = tmp_path / "ok"
    onnx_path, cfg_path = download(good, ok_dir)
    assert onnx_path.read_bytes() == model and cfg_path.read_bytes() == config
    assert served == [PIPER_VOICE_URLS[HELENA][1], PIPER_VOICE_URLS[HELENA][0]]  # configuracao primeiro, depois o modelo
    assert sorted(p.name for p in ok_dir.iterdir()) == [f"{HELENA}.onnx", f"{HELENA}.onnx.json"]

    # modelo trocado no servidor: a configuracao (que confere) fica, o modelo nao e gravado
    bad_model = tmp_path / "modelo-trocado"
    with pytest.raises(ValueError, match="não confere com o esperado e foi descartado"):
        download(("0" * 64, good[1]), bad_model)
    assert sorted(p.name for p in bad_model.iterdir()) == [f"{HELENA}.onnx.json"]

    # configuracao trocada: nada e gravado e o modelo nem chega a ser pedido
    served.clear()
    bad_cfg = tmp_path / "config-trocada"
    with pytest.raises(ValueError, match="não confere"):
        download((good[0], "f" * 64), bad_cfg)
    assert list(bad_cfg.iterdir()) == [] and served == [PIPER_VOICE_URLS[HELENA][1]]

    # a nova tentativa, com o arquivo certo, completa o que faltava
    onnx_again, _cfg = download(good, bad_model)
    assert onnx_again.read_bytes() == model


def test_vozes_oficiais_baixam_como_antes_e_voz_de_fora_e_recusada(tmp_path: Path) -> None:
    """voz/troca-de-voz-na-pista: sem hash cadastrado nada e conferido; nome fora da lista nao baixa."""

    def fake_urlopen(req, timeout=45.0):
        return _FakeResp(b"qualquer-coisa")

    with (
        patch.object(model_paths, "get_writable_piper_dir", return_value=tmp_path),
        patch.object(model_paths.urllib.request, "urlopen", side_effect=fake_urlopen) as opened,
    ):
        onnx_path, cfg_path = model_paths.download_piper_voice("pt_BR-cadu-medium")
        assert onnx_path.read_bytes() == cfg_path.read_bytes() == b"qualquer-coisa"
        calls = opened.call_count
        for outside in ("pt_BR-helena-high", "helena", "", "../pt_BR-helena-medium"):
            with pytest.raises(ValueError, match="não autorizada"):
                model_paths.download_piper_voice(outside)
        assert opened.call_count == calls


def test_helena_por_comando_nunca_e_baixada(app: RaceEngineerApp, monkeypatch) -> None:
    """voz/troca-de-voz-na-pista: sem o modelo no disco o comando recusa e diz onde baixar; instalado, troca."""
    downloads: list[str] = []
    monkeypatch.setattr("src.main.download_piper_voice", lambda name: downloads.append(name))
    monkeypatch.setattr("src.main.list_voice_catalog", lambda: _catalog("pt_BR-faber-medium"))
    done, reply = app._apply_voice_switch_action("helena")
    assert done is False and downloads == []
    assert reply.startswith("A voz Helena ainda não foi baixada, e na pista eu não baixo: baixe em Configurações")
    selected: list[tuple[str, bool]] = []
    monkeypatch.setattr(app, "select_voice", lambda vid, download_if_missing=True, speak_sample=False: selected.append((vid, download_if_missing)))
    monkeypatch.setattr("src.main.list_voice_catalog", lambda: _catalog("pt_BR-faber-medium", HELENA))
    assert app._apply_voice_switch_action("Helena") == (True, "voz alterada para Helena")
    assert selected == [(HELENA_ID, False)] and downloads == []


# ------------------------------------------------------------------ voz/voz-feminina-prefere-local


def test_voz_feminina_escolhe_a_helena_instalada_e_senao_a_francisca(app: RaceEngineerApp, monkeypatch) -> None:
    """voz/voz-feminina-prefere-local: a local primeiro; sem ela a Francisca, sem baixar nada."""
    downloads: list[str] = []
    selected: list[tuple[str, bool]] = []
    monkeypatch.setattr("src.main.download_piper_voice", lambda name: downloads.append(name))
    monkeypatch.setattr(app, "select_voice", lambda vid, download_if_missing=True, speak_sample=False: selected.append((vid, download_if_missing)))
    for request in ("feminina", "voz feminina", "mulher", "voz de mulher"):
        selected.clear()
        monkeypatch.setattr("src.main.list_voice_catalog", lambda: _catalog("pt_BR-faber-medium", HELENA))
        assert app._apply_voice_switch_action(request) == (True, "voz alterada para Helena"), request
        monkeypatch.setattr("src.main.list_voice_catalog", lambda: _catalog("pt_BR-faber-medium"))
        assert app._apply_voice_switch_action(request) == (True, "voz alterada para Francisca"), request
        assert selected == [(HELENA_ID, False), ("edge:pt-BR-FranciscaNeural", False)] and downloads == []
    # "voz masculina" nao muda: continua a Faber
    selected.clear()
    monkeypatch.setattr("src.main.list_voice_catalog", lambda: _catalog("pt_BR-faber-medium", HELENA))
    assert app._apply_voice_switch_action("masculina") == (True, "voz alterada para Faber")
    # sem nenhuma feminina disponivel (sem internet e sem a Helena): recusa dizendo o que fazer, sem baixar
    offline_only = [{**v, "installed": v["voice"] == "pt_BR-faber-medium"} for v in VOICE_CATALOG]
    monkeypatch.setattr("src.main.list_voice_catalog", lambda: offline_only)
    done, reply = app._apply_voice_switch_action("feminina")
    assert done is False and downloads == [] and "Helena ainda não foi baixada" in reply
    assert [(a.name, a.params) for a in CommandRouter.parse_local_actions("troca para a voz feminina")] == [
        ("set_voice", {"voice": "feminina"}),
    ]
