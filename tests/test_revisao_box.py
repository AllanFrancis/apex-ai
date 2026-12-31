"""Revisao geral, comando de box: relato, pergunta e frase negada nao agem; rodas, volume e litros por extenso."""

from __future__ import annotations

import pytest

from src.actions.command_router import CommandAction, CommandRouter
from src.actions.pit_controller import PitController
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.state import FuelState, PitState, RaceState

LF, RF, LR, RR = 0x01, 0x02, 0x04, 0x08
TIRES, FUEL, WINDSHIELD, REPAIR = 0x0F, 0x10, 0x20, 0x40

@pytest.fixture(autouse=True)
def _serious_openers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Abertura fixa ("Confirmado"): estes testes conferem o que foi feito, nao o sorteio do estilo."""
    from src.audio import alerts as alerts_mod

    monkeypatch.setattr(alerts_mod, "PHRASE_BOOK", alerts_mod.PhraseBook(style="serio"))


FULL_BOX = TIRES | FUEL | WINDSHIELD | REPAIR


def _plan(text: str) -> list[str]:
    """Acoes em forma curta: "fuel 30", "tires lf rf", "chat Boa corrida", "show radar", "volume +20"..."""
    out = []
    for act in CommandRouter.parse_local_actions(text):
        if act.name == "set_fuel":
            out.append(f"fuel {act.params['liters']:g}")
        elif act.name == "change_tires":
            wheels = [w for w in ("lf", "rf", "lr", "rr") if act.params[w]]
            out.append("tires 4" if len(wheels) == 4 else "tires " + " ".join(wheels))
        elif act.name == "clear_tires" and act.params.get("only"):
            out.append("clear_tires " + " ".join(act.params["only"]))
        elif act.name == "send_chat_text":
            out.append(f"chat {act.params['text']}")
        elif act.name == "send_chat_macro":
            out.append(f"macro {act.params['macro_index']}")
        elif act.name == "set_overlay":
            out.append(("show " if act.params["enabled"] else "hide ") + act.params["target"])
        elif act.name == "set_volume":
            out.append(f"volume {act.params['percent']}")
        elif act.name == "adjust_volume":
            out.append(f"volume {act.params['delta']:+d}")
        elif act.name == "set_speech_speed":
            out.append(f"speed {act.params['speed']:g}")
        elif act.name == "set_voice":
            out.append(f"voice {act.params['voice']}")
        elif act.name == "navigate_ui":
            out.append(f"tab {act.params['tab']}")
        else:
            out.append(act.name)
    return out


def _box(flags: int, fuel_l: float):
    client = MockTelemetryClient()
    client.connect()
    client._pit_sv_flags = flags
    client._pit_sv_fuel_l = fuel_l
    pit = PitController(client, audio_player=None, announce_confirmations=False)
    state = RaceState(
        connected=True,
        session_type="Race",
        session_laps_remain=10,
        fuel=FuelState(level_l=5.0, max_capacity_l=60.0, avg_per_lap_l=2.0),
        pit=PitState(pit_sv_flags=flags, pit_sv_fuel_l=fuel_l),
    )
    return client, pit, state


def _run(text: str, *, flags: int = FULL_BOX, fuel_l: float = 40.0, **handlers):
    """Executa a frase num box ja programado e devolve (resposta, flags finais, litros finais, pit)."""
    client, pit, state = _box(flags, fuel_l)
    res = CommandRouter().try_handle_local(text, state, pit, **handlers)
    return res, client._pit_sv_flags, client._pit_sv_fuel_l, pit


def _untouched(text: str, *, flags: int = FULL_BOX, fuel_l: float = 40.0) -> None:
    """A frase nao tem acao local, vai para a IA e deixa o box como estava."""
    assert _plan(text) == []
    res, end_flags, end_fuel, pit = _run(text, flags=flags, fuel_l=fuel_l)
    assert res.handled is False
    assert (end_flags, end_fuel) == (flags, fuel_l)
    assert pit.history == []


# box/relato-nao-e-pedido
@pytest.mark.parametrize(
    "text",
    [
        "estou gastando 3 litros por volta",
        "tenho 12 litros no tanque",
        "o consumo é de 3 litros por volta",
        "sobraram 10 litros",
        "o líder colocou 40 litros na parada",
        "ele colocou 30 litros",
        "faltam 5 litros",
        "estou com 8 litros",
        "ele botou 25 litros de gasolina",
        "o cara da frente abasteceu 50 litros",
    ],
)
def test_relato_de_litros_nao_marca_abastecimento(text: str) -> None:
    _untouched(text)


# box/relato-nao-e-pedido: o pedido vizinho continua valendo, mesmo ao lado de um relato
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("coloca 30 litros", ["fuel 30"]),
        ("30 litros", ["fuel 30"]),
        ("abastece 12 litros", ["fuel 12"]),
        ("tem que colocar 30 litros", ["fuel 30"]),
        ("faltam 10 voltas, coloca 30 litros", ["fuel 30"]),
        ("tenho 5 litros, coloca 30 litros", ["fuel 30"]),
        ("tô com 5 litros coloca 30", ["fuel 30"]),
        ("estou gastando 3 litros por volta, coloca 30 litros", ["fuel 30"]),
    ],
)
def test_pedido_de_litros_ao_lado_de_relato(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/relato-nao-e-pedido: "mais N" soma ao que ja esta marcado, e a conta e da IA
@pytest.mark.parametrize(
    "text",
    [
        "coloca mais 5 litros",
        "bota mais 10 litros de gasolina",
        "aumenta o combustível em 5 litros",
        "coloca 20 litros a mais",
        "tira 10 litros",
        "diminui o combustível em 5 litros",
    ],
)
def test_pedido_relativo_de_litros_nao_vira_total(text: str) -> None:
    _untouched(text)


# box/relato-nao-e-pedido
def test_litros_absolutos_ao_lado_do_relativo() -> None:
    assert _plan("coloca 5 litros") == ["fuel 5"]
    assert _plan("aumenta o volume e coloca 30 litros") == ["fuel 30", "volume +15"]
    _, flags, fuel_l, _ = _run("coloca 5 litros")
    assert (flags, fuel_l) == (FULL_BOX, 5.0)


# box/relato-nao-e-pedido: o Auto-Fuel e uma funcao, nao o servico de abastecimento
@pytest.mark.parametrize("text", ["desliga o auto fuel", "desativa o abastecimento automático", "desliga o autofuel"])
def test_desligar_auto_fuel_nao_desmarca_combustivel(text: str) -> None:
    assert "clear_fuel" not in _plan(text)
    _, flags, fuel_l, _ = _run(text)
    assert (flags, fuel_l) == (FULL_BOX, 40.0)


# box/relato-nao-e-pedido
def test_desligar_o_abastecimento_ainda_desmarca() -> None:
    assert _plan("desliga o abastecimento") == ["clear_fuel"]
    assert _plan("desliga o auto fuel e troca os pneus") == ["tires 4"]
    _, flags, _, _ = _run("desliga o abastecimento")
    assert flags == FULL_BOX & ~FUEL


# box/negacao-desmarca
@pytest.mark.parametrize(
    "text",
    [
        "tô sem combustível",
        "vou ficar sem combustível",
        "fiquei sem gasolina",
        "estou sem pneu",
        "tô sem pneu traseiro",
        "não quero ficar sem combustível",
    ],
)
def test_relato_de_falta_nao_desmarca(text: str) -> None:
    _untouched(text)


# box/negacao-desmarca: "sem" diante do servico continua recusando
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("troca pneus sem combustível", ["clear_fuel", "tires 4"]),
        ("sem combustível", ["clear_fuel"]),
        ("sem pneu", ["clear_tires"]),
        ("tô sem combustível, coloca 30 litros", ["fuel 30"]),
    ],
)
def test_sem_como_recusa_continua_desmarcando(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/desfazer-e-overlay-com-negacao
@pytest.mark.parametrize(
    "text",
    [
        "não desfaz",
        "não precisa desfazer",
        "não quero desfazer",
        "não reverte",
        "dá pra desfazer?",
        "posso desfazer depois?",
        "quero saber se consigo desfazer",
    ],
)
def test_desfazer_negado_ou_perguntado_nao_desfaz(text: str) -> None:
    calls: list[int] = []

    def revert() -> tuple[bool, str]:
        calls.append(1)
        return True, "revertido"

    assert _plan(text) == []
    res, flags, fuel_l, _ = _run(text, revert_handler=revert)
    assert calls == []
    assert res.handled is False
    assert (flags, fuel_l) == (FULL_BOX, 40.0)


# box/desfazer-e-overlay-com-negacao: o pedido e a correcao com virgula continuam desfazendo
@pytest.mark.parametrize("text", ["desfaz", "reverte", "pode desfazer", "desfaz isso por favor", "não, desfaz", "não era isso, desfaz"])
def test_desfazer_pedido_continua_desfazendo(text: str) -> None:
    calls: list[int] = []

    def revert() -> tuple[bool, str]:
        calls.append(1)
        return True, "revertido"

    assert _plan(text) == ["revert_last_action"]
    res, _, _, _ = _run(text, revert_handler=revert)
    assert calls == [1]
    assert res.handled is True


# box/desfazer-e-overlay-com-negacao
@pytest.mark.parametrize(
    "text",
    [
        "não tira o radar",
        "não mostra o radar",
        "para de mostrar o relative",
        "como ativa o radar?",
        "por que o radar não abre",
        "onde abre o mapa",
        "não trava os overlays",
    ],
)
def test_overlay_negado_ou_perguntado_nao_age(text: str) -> None:
    seen: list[dict] = []
    assert _plan(text) == []
    res, _, _, _ = _run(text, overlay_handler=seen.append)
    assert seen == []
    assert res.handled is False


# box/desfazer-e-overlay-com-negacao: cada verbo vale para o seu trecho
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("tira o radar", ["hide radar"]),
        ("mostra o radar", ["show radar"]),
        ("não, tira o radar", ["hide radar"]),
        ("tira o radar, tá?", ["hide radar"]),
        ("liga o radar e desliga o grid", ["show radar", "hide standings"]),
        ("esconde o radar e mostra o mapa da pista", ["hide radar", "show track_map"]),
        ("liga o radar e o grid", ["show standings", "show radar"]),
        ("desliga o radar e o grid", ["hide standings", "hide radar"]),
        ("trava os overlays", ["set_overlays_locked"]),
    ],
)
def test_overlay_pedido_vale_para_o_proprio_trecho(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/chat-so-com-pedido
@pytest.mark.parametrize(
    "text",
    [
        "não manda nada no chat",
        "me avisa quando tiver carro na direita",
        "me avisa se alguém vier pela esquerda",
        "valeu, pode tirar do chat",
    ],
)
def test_chat_sem_pedido_nao_envia(text: str) -> None:
    assert _plan(text) == []
    res, _, _, pit = _run(text)
    assert res.handled is False
    assert pit.history == []


# box/chat-so-com-pedido
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("coloca 30 litros e avisa no chat", ["fuel 30"]),  # "coloca" e de box; sem recado, nada vai ao chat
        ("escreve no chat 10 minutos", ["chat 10 minutos"]),
        ("manda no chat 2 voltas pro box", ["chat 2 voltas pro box"]),
        ("avisa no chat que vou colocar 30 litros", ["chat Vou colocar 30 litros"]),
        ("manda no chat que vou trocar os pneus", ["chat Vou trocar os pneus"]),
        ("manda no chat boa corrida", ["chat Boa corrida"]),
        ("não, manda no chat boa corrida", ["chat Boa corrida"]),
        ("troca os pneus e manda no chat boa corrida", ["tires 4", "chat Boa corrida"]),
        ("chat 3", ["macro 3"]),
        ("manda no chat 3", ["macro 3"]),
        ("macro 10", ["macro 10"]),
        ("manda a macro número 4", ["macro 4"]),
        ("pede desculpa no chat", ["macro 5"]),
        ("valeu no chat", ["macro 6"]),
        ("manda valeu no chat", ["macro 6"]),
    ],
)
def test_chat_com_pedido_envia_so_o_recado(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/chat-so-com-pedido: o recado do chat nao mexe no plano do box
@pytest.mark.parametrize("text", ["avisa no chat que vou colocar 30 litros", "manda no chat que vou trocar os pneus"])
def test_recado_do_chat_nao_muda_o_box(text: str) -> None:
    _, flags, fuel_l, pit = _run(text, flags=FUEL, fuel_l=40.0)
    assert (flags, fuel_l) == (FUEL, 40.0)
    assert [r for r in pit.history if r.command_type == "pit"] == []


# box/pergunta-nao-age
@pytest.mark.parametrize(
    "text",
    ["o combustível pro final tá ok?", "combustível pra terminar a corrida dá?", "dá pra trocar os pneus"],
)
def test_pergunta_nao_muda_o_plano(text: str) -> None:
    _untouched(text, flags=FUEL, fuel_l=40.0)


# box/pergunta-nao-age: o pedido vizinho continua agindo
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("combustível pro final", ["set_fuel_auto"]),
        ("abastece pro final", ["set_fuel_auto"]),
        ("troca os pneus", ["tires 4"]),
        ("coloca 30 litros, tá ok?", ["fuel 30"]),
        ("vou trocar os pneus, tá?", ["tires 4"]),
    ],
)
def test_pedido_ao_lado_da_pergunta_age(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/rodas-por-trecho
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("troca os pneus traseiros e o pneu dianteiro esquerdo", ["tires lf lr rr"]),
        ("troca os pneus dianteiros e o traseiro direito", ["tires lf rf rr"]),
        ("troca o pneu dianteiro esquerdo e o pneu traseiro direito", ["tires lf rr"]),
        ("troca os pneus traseiros e o dianteiro esquerdo e 20 litros", ["fuel 20", "tires lf lr rr"]),
        # um trecho so, ou lado dividido entre os dois eixos: leitura de antes
        ("troca o pneu dianteiro esquerdo", ["tires lf"]),
        ("troca os pneus dianteiros", ["tires lf rf"]),
        ("troca os pneus dianteiro e traseiro esquerdos", ["tires lf lr"]),
        ("troca os pneus dianteiros e traseiros", ["tires 4"]),
    ],
)
def test_rodas_de_cada_trecho_se_somam(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/rodas-por-trecho: recusar um eixo deixa os outros como estavam
@pytest.mark.parametrize(
    ("text", "start", "end"),
    [
        ("tira os pneus dianteiros", TIRES, LR | RR),
        ("tira os pneus traseiros", TIRES, LF | RF),
        ("tira o pneu dianteiro esquerdo", TIRES, RF | LR | RR),
        ("não troca os pneus dianteiros", TIRES, LR | RR),
        ("tira os pneus dianteiros", LF | RF, 0),  # nao sobra nenhum: desmarca a troca
        ("tira os pneus dianteiros", LR | RR, LR | RR),  # ja estavam fora
        ("tira os pneus dianteiros", 0, 0),
        ("tira os pneus", TIRES, 0),
        ("tira os pneus dianteiros e traseiros", TIRES, 0),
    ],
)
def test_recusar_um_eixo_deixa_os_outros_marcados(text: str, start: int, end: int) -> None:
    res, flags, fuel_l, _ = _run(text, flags=start | FUEL | WINDSHIELD)
    assert res.handled is True
    assert flags == end | FUEL | WINDSHIELD
    assert fuel_l == 40.0


# box/rodas-por-trecho
def test_recusa_de_eixo_diz_o_que_ficou() -> None:
    assert _plan("tira os pneus dianteiros") == ["clear_tires lf rf"]
    res, _, _, _ = _run("tira os pneus dianteiros")
    assert "troca mantida só nos pneus traseiros" in res.reply
    res, _, _, _ = _run("tira os pneus")
    assert "troca de pneus desmarcada" in res.reply


# box/pneus-sem-dizer-quais
@pytest.mark.parametrize("text", ["coloca 25 psi nos pneus", "coloca 170 kpa nos pneus", "aumenta a pressão dos pneus"])
def test_pressao_dos_pneus_nao_marca_troca(text: str) -> None:
    assert _plan(text) == []
    _, flags, _, _ = _run(text, flags=FUEL)
    assert flags == FUEL


# box/pneus-sem-dizer-quais
def test_pedido_de_pneus_ao_lado_da_pressao() -> None:
    assert _plan("coloca pneus novos") == ["tires 4"]
    assert _plan("coloca os quatro pneus") == ["tires 4"]


# box/volume-relativo
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("aumenta o volume em 20", ["volume +20"]),
        ("aumenta o volume em 10 por cento", ["volume +10"]),
        ("abaixa o volume em 10 por cento", ["volume -10"]),
        ("diminui o volume em 5%", ["volume -5"]),
        ("aumenta o volume em 150", ["volume +100"]),
        ("abaixa o volume que tá alto", ["volume -15"]),
        ("aumenta o volume que tá baixo", ["volume +15"]),
        ("o volume tá muito alto", ["volume -15"]),
        ("o volume tá muito baixo", ["volume +15"]),
        # alvo dito sem verbo de ajuste continua sendo alvo
        ("volume em 50", ["volume 50"]),
        ("coloca o volume em 70", ["volume 70"]),
        ("aumenta o volume para 80", ["volume 80"]),
        ("volume alto", ["volume 90"]),
        ("deixa o volume alto", ["volume 90"]),
        ("deixa o volume baixo", ["volume 30"]),
        ("aumenta o volume", ["volume +15"]),
        ("abaixa o volume", ["volume -15"]),
    ],
)
def test_volume_relativo_e_alvo(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/volume-relativo
def test_volume_relativo_soma_ao_volume_atual() -> None:
    volume = {"pct": 50}

    def handler(mode: str, value: int) -> int:
        volume["pct"] = value if mode == "set" else max(0, min(100, volume["pct"] + value))
        return volume["pct"]

    _run("aumenta o volume em 20", volume_handler=handler)
    assert volume["pct"] == 70
    _run("abaixa o volume em 10 por cento", volume_handler=handler)
    assert volume["pct"] == 60
    _run("o volume tá muito alto", volume_handler=handler)
    assert volume["pct"] == 45
    _run("volume em 20", volume_handler=handler)
    assert volume["pct"] == 20


# box/litros-por-extenso
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("coloca um litro", ["fuel 1"]),
        ("coloca quinze litros", ["fuel 15"]),
        ("vinte e um litros", ["fuel 21"]),
        ("coloca trinta litros", ["fuel 30"]),
        ("coloca quarenta e cinco litros", ["fuel 45"]),
        ("coloca cem litros", ["fuel 100"]),
        ("abastece cento e cinquenta litros", ["fuel 150"]),
        ("coloca trinta litros e troca os pneus", ["fuel 30", "tires 4"]),
        ("troca os quatro pneus e coloca vinte litros", ["fuel 20", "tires 4"]),
        # acima de cento e cinquenta o roteador local nao le
        ("coloca cento e cinquenta e um litros", []),
        ("coloca duzentos e trinta litros", []),
        # o numero por extenso que nao e de litros fica como esta
        ("troca os quatro pneus", ["tires 4"]),
    ],
)
def test_litros_por_extenso(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/litros-por-extenso
def test_litros_por_extenso_chegam_ao_box() -> None:
    _, flags, fuel_l, _ = _run("coloca trinta litros e troca os pneus", flags=0, fuel_l=0.0)
    assert (flags, fuel_l) == (TIRES | FUEL, 30.0)


# Menores da revisao (box-menores) -----------------------------------------------------------------


@pytest.mark.parametrize("liters", [float("nan"), float("inf"), float("-inf")])
def test_set_fuel_recusa_valor_nao_finito(liters: float) -> None:
    client, pit, state = _box(FUEL, 40.0)
    rec = pit.set_fuel(liters)
    assert rec.sent_to_sim is False and rec.command_type == "refused"
    assert pit.history == []
    assert (client._pit_sv_flags, client._pit_sv_fuel_l) == (FUEL, 40.0)

    errors: list[str] = []
    executed = CommandRouter.execute_actions([CommandAction("set_fuel", {"liters": liters})], state, pit, out_errors=errors)
    assert executed == errors == ["Não marquei o combustível: não entendi a quantidade, diga algo como 'coloca 30 litros'"]
    assert (client._pit_sv_flags, client._pit_sv_fuel_l) == (FUEL, 40.0)


def test_set_fuel_finito_continua_arredondando_para_cima() -> None:
    client, pit, _ = _box(0, 0.0)
    pit.set_fuel(30.2)
    assert (client._pit_sv_flags, client._pit_sv_fuel_l) == (FUEL, 31.0)


def test_nome_de_piloto_nao_troca_a_voz() -> None:
    assert _plan("quero passar o antonio pra ganhar a posição") == []
    assert _plan("troca a voz para o antonio") == ["voice antonio"]
    assert _plan("muda a voz pro cadu") == ["voice cadu"]


def test_pedir_ajuda_no_meio_da_ordem_nao_abre_a_tela() -> None:
    assert _plan("me ajuda, coloca 30 litros") == ["fuel 30"]
    assert _plan("abre a ajuda") == ["tab help"]
    assert _plan("quero ver o manual") == ["tab help"]
    assert _plan("vai pra tela de ajuda") == ["tab help"]


def test_velocidade_da_fala_em_porcentagem_no_fim_da_frase() -> None:
    assert _plan("velocidade da fala em 120%") == ["speed 1.2"]
    assert _plan("velocidade da fala em 120% agora") == ["speed 1.2"]
    assert _plan("velocidade da fala 1.3") == ["speed 1.3"]


# box/desfazer-e-overlay-com-negacao: overlay conhecido em frase negada nao vira "nao encontrei esse overlay"
def test_overlay_conhecido_negado_vai_para_a_ia() -> None:
    res, _, _, _ = _run("não tira o overlay de radar")
    assert res.handled is False
    res, _, _, _ = _run("mostra o overlay de xyz")
    assert res.handled is True and "Não achei esse overlay" in res.reply


# Regressoes apontadas pela revisao independente ---------------------------------------------------


# box/relato-nao-e-pedido: "para N litros" diz o total; relativo e so "mais N", "N a mais" e "em N"
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("aumenta o combustível para 50 litros", ["fuel 50"]),
        ("reduz o combustível para 30 litros", ["fuel 30"]),
        ("diminui para 20 litros", ["fuel 20"]),
        ("aumenta pra 60 litros", ["fuel 60"]),
        ("reduz pra 30 litros e troca os pneus", ["fuel 30", "tires 4"]),
    ],
)
def test_para_n_litros_marca_o_total(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/relato-nao-e-pedido: com pedido relativo na frase, nada dela e feito aqui
@pytest.mark.parametrize(
    "text",
    [
        "troca os pneus e coloca mais 5 litros",
        "coloca 20 litros a mais e limpa o para-brisa",
        "sobe o combustível em 5 litros e tira o radar",
    ],
)
def test_pedido_relativo_leva_a_frase_inteira_para_a_ia(text: str) -> None:
    _untouched(text, flags=FUEL, fuel_l=40.0)


# box/relato-nao-e-pedido: o verbo de relato so vale colado ao numero; depois da pausa e pedido
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("tem pouco combustível, 30 litros", ["fuel 30"]),
        ("falta combustível, 40 litros", ["fuel 40"]),
        ("sobrou pouco, 50 litros", ["fuel 50"]),
        ("faltam dez voltas, 30 litros", ["fuel 30"]),
        ("tô com pouco combustível, quero 30 litros", ["fuel 30"]),
        ("coloca o mesmo que o líder colocou, 40 litros", ["fuel 40"]),
    ],
)
def test_relato_nao_atravessa_a_pausa(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/litros-por-extenso: o fim de um numero maior ou decimal nao e convertido
@pytest.mark.parametrize("text", ["trinta vírgula cinco litros", "quinhentos e vinte e cinco litros", "mil e cinco litros"])
def test_resto_de_numero_por_extenso_nao_vira_litros(text: str) -> None:
    _untouched(text, flags=FUEL, fuel_l=40.0)


# box/chat-so-com-pedido: so o recado sai da leitura de box; a ordem antes do verbo de chat continua valendo
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("manda 40 litros e avisa no chat que vou parar", ["fuel 40", "chat Vou parar"]),
        ("pede pra trocar os quatro pneus e manda desculpa no chat", ["tires 4", "macro 5"]),
        ("fala pro time trocar os pneus e manda valeu no chat", ["tires 4", "macro 6"]),
        ("manda boa corrida no chat e troca os pneus", ["tires 4", "chat Boa corrida"]),
        ("manda fala comigo no chat", ["chat Fala comigo"]),
    ],
)
def test_ordem_antes_do_recado_continua_valendo(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/negacao-desmarca: decisao sobre a parada desmarca; relato de falta e so primeira pessoa
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("vamos ficar sem pneus nessa parada", ["clear_tires"]),
        ("essa parada vai ficar sem combustível", ["clear_fuel"]),
    ],
)
def test_parada_sem_servico_desmarca(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/chat-so-com-pedido: a negacao que cancela e a do verbo de chat, nao a de dentro do recado
def test_negacao_dentro_do_recado_envia() -> None:
    assert _plan("manda no chat que eu não vou pedir desculpa") == ["chat Eu não vou pedir desculpa"]
    assert _plan("não avisa no chat que vou parar") == []
    assert _plan("não precisa escrever nada no chat") == []


# box/desfazer-e-overlay-com-negacao: "quando" nao e pergunta, e ordem depois da oracao continua agindo
def test_quando_no_comeco_nao_e_pergunta_de_overlay() -> None:
    assert _plan("quando eu entrar no box mostra o radar") == ["show radar"]
    assert _plan("onde abre o mapa") == []
    assert _plan("como ativa o radar?") == []
