"""Tela React das girias: bloco "Detalhes", aviso ligado e botao "Ouvir" (interface/dicionario-na-tela)."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest

from src.ai import slang as slang_mod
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
    slang_example_text,
    slang_problem,
)
from src.rules.alert_catalog import SLANG_ALERT_KEYS, public_alert_catalog

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
KEYS = ["text", "when", "style", "enabled", "intensity", "emotion", "language", "meaning", "example", "alert"]
BORA = SlangEntry("Bora!", "pista livre").as_dict()


def _source(rel: str) -> str:
    return (SRC / rel).read_text(encoding="utf-8").replace("\r\n", "\n")


def _ts(expr: str) -> Any:
    """Avalia `expr` com as funcoes puras de `frontend/src/config/settingsDraft.ts` em `m`."""
    node = shutil.which("node")
    assert node, "node e necessario para conferir as funcoes puras da interface"
    script = f"import * as m from './frontend/src/config/settingsDraft.ts';console.log(JSON.stringify({expr}))"
    out = subprocess.run(
        [node, "--no-warnings", "--input-type=module-typescript", "-e", script],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=30,
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def _js(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def _catalog() -> dict[str, Any]:
    """O catalogo no formato de `/api/settings/catalog`, so com a parte que a tela das girias le."""
    return {"alerts": public_alert_catalog()}


# ------------------------------------------------------------------ listas e limites


def test_listas_e_limites_dos_detalhes_sao_os_do_python() -> None:
    """interface/dicionario-na-tela: limites 40, 40, 80, 80 e 120 e listas de estilo, intensidade, emocao e idioma iguais nas duas pontas."""
    for name, labels in (
        ("SLANG_STYLES", SLANG_STYLE_LABELS),
        ("SLANG_INTENSITIES", SLANG_INTENSITY_LABELS),
        ("SLANG_EMOTIONS", SLANG_EMOTION_LABELS),
        ("SLANG_LANGUAGES", SLANG_LANGUAGE_LABELS),
    ):
        shown = _ts(f"m.{name}")
        assert [(option["value"], option["label"]) for option in shown] == list(labels.items()), name
    assert _ts("m.SLANG_LIMITS") == {
        "entries": SLANG_MAX_ENTRIES, "text": SLANG_MAX_TEXT, "when": SLANG_MAX_WHEN,
        "meaning": SLANG_MAX_MEANING, "example": SLANG_MAX_EXAMPLE,
    }
    assert (SLANG_MAX_ENTRIES, SLANG_MAX_TEXT, SLANG_MAX_WHEN, SLANG_MAX_MEANING, SLANG_MAX_EXAMPLE) == (40, 40, 80, 80, 120)
    assert _ts("[m.DEFAULT_SLANG_INTENSITY, m.DEFAULT_SLANG_LANGUAGE]") == [
        slang_mod.DEFAULT_INTENSITY, slang_mod.DEFAULT_LANGUAGE,
    ]
    part = _source("components/SlangSection.tsx")
    # cada campo de texto para no limite do app: nao da para digitar o 81o nem o 121o caractere
    assert part.count("maxLength={SLANG_LIMITS.meaning}") == 1 and part.count("maxLength={SLANG_LIMITS.example}") == 1
    assert part.count("maxLength={SLANG_LIMITS.text}") == 2 and part.count("maxLength={SLANG_LIMITS.when}") == 2
    assert part.count("maxLength=") == 6
    for use in ("options={SLANG_INTENSITIES}", "options={SLANG_EMOTIONS}", "options={SLANG_LANGUAGES}"):
        assert part.count(use) == 1, use


def test_linha_nova_nasce_com_os_dez_campos_e_os_padroes() -> None:
    """interface/dicionario-na-tela: a expressao adicionada ja vai no formato que o app guarda, com os padroes dele."""
    added = _ts("m.withNewSlang([], '  Vai   já!  ', ' pista  livre ', 'resenha')")
    assert len(added) == 1 and list(added[0]) == KEYS == list(BORA)  # as 10 chaves, na ordem de as_dict()
    assert added[0] == {
        "text": "Vai já!", "when": "pista livre", "style": "resenha", "enabled": True,
        "intensity": "media", "emotion": "", "language": "pt", "meaning": "", "example": "", "alert": "",
    }
    assert added[0] == SlangEntry("Vai já!", "pista livre", "resenha").as_dict()
    assert slang_problem(added) is None and [e.as_dict() for e in normalize_slang(added)] == added
    # depois de uma linha com todos os detalhes preenchidos, a nova nao herda nada dela
    full = {**BORA, "intensity": "alta", "emotion": "tensao", "language": "en", "meaning": "vai", "example": "Bora, vai!",
            "alert": SLANG_ALERT_KEYS[0]}
    grown = _ts(f"m.withNewSlang({_js([full])}, 'Vai!', 'reta', 'parceiro')")
    assert grown == [full, SlangEntry("Vai!", "reta").as_dict()] and slang_problem(grown) is None
    # recusa deixa a lista como estava
    for text, when in (("", "reta"), ("Vai!", " "), ("bora!", "reta"), ("Vai | já", "reta")):
        assert _ts(f"m.withNewSlang({_js([full])}, {_js(text)}, {_js(when)}, 'parceiro')") == [full]


def test_tudo_o_que_a_tela_oferece_nos_detalhes_o_app_aceita() -> None:
    """interface/dicionario-na-tela e interface/dicionario-validado: cada opcao dos seletores e os textos no limite passam na validacao."""
    offered = _ts(
        "({intensity: m.SLANG_INTENSITIES, emotion: m.SLANG_EMOTIONS, language: m.SLANG_LANGUAGES, style: m.SLANG_STYLES,"
        f" alert: m.slangAlertChoices(m.slangAlertOptions({_js(_catalog())}), '')}})"
    )
    assert sorted(offered) == ["alert", "emotion", "intensity", "language", "style"]
    for field, options in offered.items():
        assert len(options) >= 2, field
        for option in options:
            assert slang_problem([{**BORA, field: option["value"]}]) is None, (field, option)
    # os dois lados de cada limite: o que o maxLength deixa digitar passa, um caractere a mais nao passaria
    for field, limit in (("meaning", SLANG_MAX_MEANING), ("example", SLANG_MAX_EXAMPLE)):
        assert slang_problem([{**BORA, field: "x" * limit}]) is None
        assert slang_problem([{**BORA, field: "x" * (limit + 1)}]) is not None
        assert slang_problem([{**BORA, field: ""}]) is None  # os dois sao opcionais


# ------------------------------------------------------------------ aviso ligado


def test_avisos_oferecidos_sao_os_que_o_catalogo_marca_com_slang_ok() -> None:
    """interface/dicionario-na-tela: o seletor de aviso sai do catalogo, so com as regras `slang_ok`, na ordem dele."""
    catalog = _catalog()
    rules = [rule for group in catalog["alerts"]["groups"] for rule in group["rules"]]
    options = _ts(f"m.slangAlertOptions({_js(catalog)})")
    assert options == [{"value": r["id"], "label": r["label"]} for r in rules if r["slang_ok"]]
    assert {o["value"]: o["label"] for o in options} == dict(slang_alert_options())
    assert {o["value"] for o in options} == set(SLANG_ALERT_KEYS) and len(options) == len(SLANG_ALERT_KEYS)
    refused = [r["id"] for r in rules if not r["slang_ok"]]
    assert refused and not set(refused) & {o["value"] for o in options}  # o critico fica de fora
    for rule_id in refused:
        assert slang_problem([{**BORA, "alert": rule_id}]) is not None  # e o app tambem o recusa
    # so o `true` do app vale: ausente, falso ou de outro tipo nao entra
    fake = {"alerts": {"groups": [
        {"rules": [{"id": "a", "label": "A", "slang_ok": True}, {"id": "b", "label": "B", "slang_ok": False}]},
        {"rules": [{"id": "c", "label": "C"}, {"id": "d", "label": "D", "slang_ok": "true"},
                   {"id": "e", "label": "E", "slang_ok": 1}, {"id": "f", "label": "F", "slang_ok": True}]},
        {"rules": []},
    ]}}
    assert _ts(f"m.slangAlertOptions({_js(fake)})") == [{"value": "a", "label": "A"}, {"value": "f", "label": "F"}]
    assert _ts("m.slangAlertOptions({alerts: {groups: []}})") == []
    assert _ts("m.slangAlertOptions(null)") is None  # catalogo ainda nao chegou
    kinds = _source("config/settingsSections.ts")
    info = kinds[kinds.index("export interface AlertRuleInfo {"):kinds.index("export interface AlertGroupInfo {")]
    assert "  slang_ok: boolean;\n" in info
    view = _source("views/SettingsView.tsx")
    assert view.count("alertOptions={slangAlertOptions(catalog)}") == 1
    assert "const [catalog, setCatalog] = useState<SettingsCatalog | null>(null);" in view


def test_seletor_de_aviso_tem_nenhum_e_sem_catalogo_so_o_valor_atual() -> None:
    """interface/dicionario-na-tela: "Nenhum" vem primeiro; sem catalogo o seletor mostra o valor atual e fica desabilitado."""
    none = {"value": "", "label": "Nenhum"}
    options = [{"value": "best_lap", "label": "Melhor volta"}, {"value": "rain", "label": "Chuva"}]
    choices = lambda opts, current: _ts(f"m.slangAlertChoices({_js(opts)}, {_js(current)})")
    assert choices(options, "") == [none, *options]
    assert choices(options, "rain") == [none, *options]  # o atual ja esta na lista: nao repete
    assert choices(options, "antigo") == [none, *options, {"value": "antigo", "label": "antigo"}]
    assert choices([], "") == [none]
    assert choices(None, "") == [none]
    assert choices(None, "best_lap") == [none, {"value": "best_lap", "label": "best_lap"}]
    part = _source("components/SlangSection.tsx")
    select = part[part.index('label="Aviso ligado"'):part.index("Significado")]
    for piece in (
        "value={item.alert}",
        "options={slangAlertChoices(alertOptions, item.alert)}",
        "onPick={(value) => onPatch({ alert: value })}",
        "disabled={alertOptions === null}",
        "hint={alertOptions === null ? 'A lista de avisos ainda não chegou do app.' : ''}",
    ):
        assert piece in select, piece
    assert "      disabled={disabled}\n" in part  # o seletor desabilita de verdade, nao so muda a cor


# ------------------------------------------------------------------ Ouvir


@pytest.mark.parametrize(
    ("text", "example", "spoken"),
    [
        ("Bora!", "", "Bora!"),
        ("Bora!", "   ", "Bora!"),  # exemplo so com espaco nao e exemplo
        ("Bora!", "Bora, pista livre!", "Bora, pista livre!"),
        ("  Bora   já! ", "", "Bora já!"),
        ("Bora!", "  Bora,   agora! ", "Bora, agora!"),
        ("", "Só o exemplo", "Só o exemplo"),
        ("", "", ""),
        ("  ", " ", ""),
        ("x" * 40, "y" * 120, "y" * 120),
    ],
)
def test_ouvir_fala_o_exemplo_ou_sem_ele_a_expressao(text: str, example: str, spoken: str) -> None:
    """interface/dicionario-na-tela e interface/giria-ouvir: o texto do "Ouvir" e o exemplo; vazio, a expressao; o app aceita o que sai."""
    item = {**BORA, "text": text, "example": example}
    assert _ts(f"m.slangListenText({_js(item)})") == spoken
    if spoken:
        assert slang_example_text(spoken) == spoken
    else:
        with pytest.raises(ValueError):
            slang_example_text(spoken)  # por isso o botao fica desabilitado sem texto


def test_botao_ouvir_manda_o_que_esta_na_tela_e_mostra_a_falha_ao_lado() -> None:
    """interface/dicionario-na-tela e interface/falha-de-chamada-aparece: um pedido por clique, com o texto do rascunho; a recusa aparece na linha."""
    part = _source("components/SlangSection.tsx")
    assert part.count("fetch(") == 1 and "fetch('/api/slang/example', {" in part
    assert "body: JSON.stringify({ text })," in part and "method: 'POST'," in part
    row = part[part.index("{items.map((item, index) => {"):part.index("{items.length === 0 && (")]
    for piece in (
        "const spoken = slangListenText(item);",  # `item` vem do rascunho: vale o que esta na tela, gravado ou nao
        "const mine = listen?.index === index ? listen : null;",
        "onClick={() => void listenTo(index, spoken)}",
        "disabled={!spoken || mine?.kind === 'busy'}",  # interface/botao-sem-acao-desabilitado
        "aria-label={`Ouvir a expressão ${item.text}`}",
        "{mine?.kind === 'busy' ? 'Tocando...' : 'Ouvir'}",
        "{mine?.kind === 'error' && (",
        '<div role="alert" className="ml-7 text-min font-medium" style={{ color: \'var(--accent-bad)\' }}>',
    ):
        assert piece in row, piece
    listen = part[part.index("const listenTo = async"):part.index("  return (\n    <div className=\"panel-inset px-3 py-3")]
    assert "if (listen?.kind === 'busy') return;" in listen
    assert "if (!res.ok || !data?.ok) {" in listen  # 400 e 409 viram aviso com o motivo do app
    assert "typeof data?.error === 'string' && data.error ? data.error : 'Não foi possível falar a expressão.'" in listen
    assert "setListen({ index, kind: 'error', text: why });" in listen
    assert "} catch {" in listen and "Sem resposta do app. Clique em Ouvir para tentar de novo." in listen
    assert "onChange(" not in listen  # ouvir nao grava nem mexe no rascunho
    # remover a linha apaga o aviso de falha, que era dela
    remove = part[part.index("const remove = (index: number) => {"):part.index("const add = () => {")]
    assert "setListen(null);" in remove


# ------------------------------------------------------------------ Detalhes


def test_bloco_detalhes_nasce_fechado_e_grava_pelo_rascunho() -> None:
    """interface/dicionario-na-tela: "Detalhes" fechado por padrao, com intensidade, emocao, idioma, significado, exemplo e aviso, tudo pelo rascunho."""
    part = _source("components/SlangSection.tsx")
    assert "const [openIndex, setOpenIndex] = useState<number | null>(null);" in part  # nenhum aberto ao entrar
    row = part[part.index("{items.map((item, index) => {"):part.index("{items.length === 0 && (")]
    for piece in (
        "const open = openIndex === index;",
        "onClick={() => setOpenIndex(open ? null : index)}",
        "aria-expanded={open}",
        "aria-controls={detailsId}",
        "aria-label={`Detalhes da expressão ${item.text}`}",
        "{open && (\n                <SlangDetails\n",
        "onPatch={(change) => patchItem(index, change)}",
        "alertOptions={alertOptions}",
    ):
        assert piece in row, piece
    details = part[part.index("const SlangDetails"):part.index("export const SlangSection")]
    assert "data-slang-details" in details and "<div id={id} " in details
    for label in ('label="Intensidade"', 'label="Emoção"', 'label="Idioma"', 'label="Aviso ligado"', ">Significado<", ">Exemplo<"):
        assert details.count(label) == 1, label
    for patch in (
        "onPick={(value) => onPatch({ intensity: value })}",
        "onPick={(value) => onPatch({ emotion: value })}",
        "onPick={(value) => onPatch({ language: value })}",
        "onPick={(value) => onPatch({ alert: value })}",
        "onChange={(e) => onPatch({ meaning: e.target.value })}",
        "onChange={(e) => onPatch({ example: e.target.value })}",
    ):
        assert details.count(patch) == 1, patch
    assert "fetch(" not in details and "onPatchSettings" not in part
    # interface armadilha campo-de-texto-sem-altura: todo campo de texto da secao tem altura propria
    inputs = [chunk.split("/>")[0] for chunk in part.split('type="text"')[1:]]
    assert len(inputs) == 6 and all("input-field rounded-lg h-9 px-3" in chunk for chunk in inputs)
    # remover uma linha acima do bloco aberto leva o bloco junto da expressao dele
    remove = part[part.index("const remove = (index: number) => {"):part.index("const add = () => {")]
    assert "setOpenIndex((open) => (open === null || open === index ? null : open > index ? open - 1 : open));" in remove
    # o texto de cima deixou de dizer que os avisos nao mudam aqui
    assert "não mudam aqui" not in part and "liga a\n        expressão a um aviso automático" in part


def test_mudar_um_detalhe_envia_a_lista_inteira_com_os_dez_campos() -> None:
    """interface/dicionario-na-tela e interface/salvar-so-o-que-mudou: detalhe editado vai no salvamento de sempre; sem edicao, vale o app."""
    other = SlangEntry("Vai!", "reta").as_dict()
    base = {"audio": {"volume": 80, "engineer_slang": [BORA, other]}}
    for change in ({"alert": SLANG_ALERT_KEYS[0]}, {"intensity": "alta"}, {"emotion": "tensao"}, {"language": "en"},
                   {"meaning": "vamos"}, {"example": "Bora, pista livre!"}):
        edited = {"audio": {"volume": 80, "engineer_slang": [BORA, {**other, **change}]}}
        sent = _ts(f"m.onlyChanges({_js(edited)}, {_js(base)})")
        assert sent == {"audio": {"engineer_slang": edited["audio"]["engineer_slang"]}}, change
        assert slang_problem(sent["audio"]["engineer_slang"]) is None
        assert all(list(item) == KEYS for item in sent["audio"]["engineer_slang"])
        server = {"audio": {"volume": 50, "engineer_slang": [BORA]}}
        kept = _ts(f"m.refreshDraft({_js(edited)}, {_js(base)}, {_js(server)})")
        assert kept == {"audio": {"volume": 50, "engineer_slang": edited["audio"]["engineer_slang"]}}
    assert _ts(f"m.onlyChanges({_js(base)}, {_js(base)})") == {}
