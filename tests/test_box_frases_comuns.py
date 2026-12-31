"""Frases comuns de corrida no comando de box: negacao, pergunta, "limpa tudo e...", litros falados."""

from __future__ import annotations

import pytest

from src.actions.command_router import CommandRouter
from src.actions.pit_controller import PitController
from src.telemetry.mock_client import MockTelemetryClient
from src.telemetry.state import FuelState, PitState, RaceState

FUEL, WINDSHIELD, REPAIR = 0x10, 0x20, 0x40

@pytest.fixture(autouse=True)
def _serious_openers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Abertura fixa ("Confirmado"): estes testes conferem o que foi feito, nao o sorteio do estilo."""
    from src.audio import alerts as alerts_mod

    monkeypatch.setattr(alerts_mod, "PHRASE_BOOK", alerts_mod.PhraseBook(style="serio"))


FULL_BOX = 0x0F | FUEL | WINDSHIELD | REPAIR


def _plan(text: str) -> list[str]:
    """Acoes em forma curta: "fuel 30", "tires LF RF", "clear_tires"..."""
    out = []
    for act in CommandRouter.parse_local_actions(text):
        if act.name == "set_fuel":
            out.append(f"fuel {act.params['liters']:g}")
        elif act.name == "change_tires":
            wheels = [w for w in ("lf", "rf", "lr", "rr") if act.params[w]]
            out.append("tires 4" if len(wheels) == 4 else "tires " + " ".join(wheels))
        elif act.name == "set_tire_compound":
            out.append(f"compound {act.params['compound']}")
        else:
            out.append(act.name)
    return out


def _run(text: str, *, flags: int = FULL_BOX, fuel_l: float = 45.0, avg: float | None = None):
    """Executa a frase num box ja programado e devolve (resposta, flags finais, litros finais, pit)."""
    client = MockTelemetryClient()
    client.connect()
    client._pit_sv_flags = flags
    client._pit_sv_fuel_l = fuel_l
    pit = PitController(client, audio_player=None, announce_confirmations=False)
    state = RaceState(
        connected=True,
        session_type="Race",
        session_laps_remain=10,
        fuel=FuelState(level_l=5.0, max_capacity_l=60.0, avg_per_lap_l=avg),
        pit=PitState(pit_sv_flags=flags, pit_sv_fuel_l=fuel_l),
    )
    res = CommandRouter().try_handle_local(text, state, pit)
    return res, client._pit_sv_flags, client._pit_sv_fuel_l, pit


# box/negacao-desmarca
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("sem reparo rápido", ["clear_fast_repair"]),
        ("desliga o reparo rápido", ["clear_fast_repair"]),
        ("não precisa de reparo rápido", ["clear_fast_repair"]),
        ("desmarca o para-brisa", ["clear_windshield"]),
        ("sem limpar o para-brisa", ["clear_windshield"]),
        ("não limpa o para-brisa", ["clear_windshield"]),
        ("sem trocar pneu", ["clear_tires"]),
        ("não quero trocar os quatro pneus", ["clear_tires"]),
        ("cancela a troca de pneus", ["clear_tires"]),
        ("não coloca pneu de chuva", ["clear_tires"]),
        ("não coloca 30 litros", ["clear_fuel"]),
        ("tira o combustível", ["clear_fuel"]),
        ("desmarca os 30 litros", ["clear_fuel"]),
        # a negacao segue pela lista, ate outro verbo
        ("desmarca os pneus e o para-brisa", ["clear_tires", "clear_windshield"]),
        ("não troca pneu nem abastece", ["clear_fuel", "clear_tires"]),
        ("sem pneu, coloca 30 litros e reparo rápido", ["fuel 30", "clear_tires", "fast_repair"]),
        ("não troca os pneus mas faz o reparo rápido", ["clear_tires", "fast_repair"]),
        ("desmarca o reparo rápido e 30 litros", ["fuel 30", "clear_fast_repair"]),
        ("não coloca pneu de chuva, coloca de pista seca", ["compound dry", "tires 4"]),
        ("não deixa trocar os pneus", ["clear_tires"]),
        ("não coloca slick", ["clear_tires"]),
        ("nada de combustível", ["clear_fuel"]),
        ("em vez de 30 litros coloca 40 litros", ["fuel 40"]),
        # "nao" com pausa e correcao; depois do servico, nega o servico
        ("não, troca os quatro pneus", ["tires 4"]),
        ("os quatro pneus não, coloca 30 litros", ["fuel 30", "clear_tires"]),
        ("não deu tempo, troca os quatro pneus", ["tires 4"]),
        # "nao tira" e "nao mexe" nao agem
        ("não tira o combustível", []),
        ("não mexe nos pneus", []),
        ("troca os pneus sem tirar o combustível", ["tires 4"]),
        # pedidos continuam pedidos
        ("limpa o para-brisa", ["tearoff_windshield"]),
        ("limpa o vidro e troca os quatro pneus", ["tires 4", "tearoff_windshield"]),
        ("ativa o reparo rápido", ["fast_repair"]),
        ("coloca mais ou menos 30 litros", ["fuel 30"]),
        ("desmarca por favor os pneus", ["clear_tires"]),
    ],
)
def test_negacao_desmarca(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/negacao-desmarca: cada servico usa o proprio comando da SDK e os vizinhos ficam
@pytest.mark.parametrize(
    ("text", "command", "flag"),
    [("desmarca o para-brisa", "clear_ws", WINDSHIELD), ("sem reparo rápido", "clear_fr", REPAIR)],
)
def test_desmarcar_so_o_servico_citado(text: str, command: str, flag: int) -> None:
    res, flags, fuel_l, pit = _run(text)
    assert [h.action for h in pit.history] == [command]
    assert flags == FULL_BOX & ~flag
    assert fuel_l == 45.0
    assert "desmarcad" in res.reply


# box/negacao-desmarca: overlay com nome de servico nao e servico de box
def test_negar_overlay_nao_mexe_no_box() -> None:
    assert _plan("desativa o overlay de combustível") == ["set_overlay"]


# box/ia-lista-fechada
def test_ia_pode_desmarcar_para_brisa_e_reparo() -> None:
    raw = [{"name": "clear_windshield", "params": {}}, {"name": "clear_fast_repair"}, {"name": "clear_engine"}]
    assert [a.name for a in CommandRouter.validate_raw_actions(raw)] == ["clear_windshield", "clear_fast_repair"]


# box/pergunta-nao-age
@pytest.mark.parametrize(
    "text",
    [
        "devo trocar os quatro pneus?",
        "devo trocar os quatro pneus",
        "será que troco os quatro pneus",
        "quantas voltas dá com 20 litros?",
        "com 20 litros, quantas voltas dá?",
        "20 litros dá até o fim?",
        "devo trocar os quatro pneus, abastecer 30 litros?",
        "vale a pena trocar os pneus e abastecer 30 litros",
        "preciso trocar os quatro pneus?",
        "como estão os pneus dianteiros?",
        "tem combustível até o fim?",
        "e se eu trocar os quatro pneus",
        "devo limpar tudo?",
    ],
)
def test_pergunta_nao_mexe_no_box(text: str) -> None:
    res, flags, fuel_l, pit = _run(text)
    assert not res.handled
    assert pit.history == []
    assert (flags, fuel_l) == (FULL_BOX, 45.0)


# box/pergunta-nao-age: pedido educado e ordem junto de pergunta continuam agindo
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("pode trocar os quatro pneus?", ["tires 4"]),
        ("tem como colocar 30 litros?", ["fuel 30"]),
        ("preciso trocar os quatro pneus", ["tires 4"]),
        ("quanto de combustível eu tenho e já abastece 30 litros", ["fuel 30"]),
        ("devo parar? troca os quatro pneus", ["tires 4"]),
        ("troca os pneus e quantas voltas dá com 20 litros", ["tires 4"]),
        ("tá chovendo, coloca pneu de chuva", ["compound wet", "tires 4"]),
    ],
)
def test_ordem_junto_de_pergunta(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/pneus-sem-dizer-quais
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("troca os pneus", ["tires 4"]),
        ("quero trocar de pneu", ["tires 4"]),
        ("faz a troca de pneus", ["tires 4"]),
        ("troca os pneus e abastece 30 litros", ["fuel 30", "tires 4"]),
        ("troca os pneus da frente", ["tires lf rf"]),
        ("troca os pneus do lado direito", ["tires rf rr"]),
        ("troca os pneus dianteiros e traseiros", ["tires 4"]),
        ("desgaste dos pneus", []),
        ("coloca 30 litros e como tá os pneus", ["fuel 30"]),
        ("muda a pressão dos pneus", []),
        ("quero economizar os pneus", []),
    ],
)
def test_pneus_sem_dizer_quais(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/litros-falados
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("coloca 30,5 litros", ["fuel 30.5"]),
        ("abastece 30.5", ["fuel 30.5"]),
        ("coloca 30 vírgula 5 litros", ["fuel 30.5"]),
        ("10 galões", ["fuel 37.9"]),
        ("abastece 1 galão", ["fuel 3.8"]),
        ("abastece 20 voltas", []),
        ("abastece 50 por cento", []),
        ("abastece 20", ["fuel 20"]),
        ("tira 10 litros", []),
        ("troca pneu 4, 30 litros", ["fuel 30", "tires 4"]),
    ],
)
def test_litros_falados(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/litros-falados, box/litros-inteiros-para-cima, box/limite-de-litros
def test_resposta_fala_o_valor_enviado() -> None:
    for text, sent in (("coloca 30,5 litros", 31), ("coloca 10 galões", 38), ("coloca 1000 litros", 60)):
        res, _, fuel_l, _ = _run(text)
        assert fuel_l == sent
        assert f"{sent} litros" in res.reply


# box/limpar-tudo-com-ressalva
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("limpa tudo", ["clear_all"]),
        ("limpa tudo e abastece 40 litros", ["clear_all", "fuel 40"]),
        ("cancela o box e troca os pneus", ["clear_all", "tires 4"]),
        ("limpa tudo e não troca os pneus", ["clear_all"]),
        ("limpa tudo e aumenta o volume", ["clear_all"]),
        ("limpa tudo e limpa o para-brisa", ["clear_all", "tearoff_windshield"]),
        ("não, limpa tudo", ["clear_all"]),
        ("não limpa tudo", []),
        ("limpa tudo menos os pneus", ["clear_fuel", "clear_windshield", "clear_fast_repair"]),
        ("limpa tudo e mantém o combustível", ["clear_tires", "clear_windshield", "clear_fast_repair"]),
        ("limpa tudo mas não tira o combustível", ["clear_tires", "clear_windshield", "clear_fast_repair"]),
        ("desmarca tudo, deixa só o reparo rápido", ["clear_all", "fast_repair"]),
    ],
)
def test_limpar_tudo_com_ressalva(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/limpar-tudo-com-ressalva: o servico mantido fica exatamente como estava
def test_limpar_tudo_menos_preserva_o_que_estava() -> None:
    _, flags, fuel_l, _ = _run("limpa tudo menos os pneus", flags=0x03 | FUEL | REPAIR)
    assert (flags, fuel_l) == (0x03, 0.0)


# box/ordem-de-precedencia: limpar vem antes dos servicos; desistencia e desfazer vencem tudo
def test_ordem_de_precedencia() -> None:
    _, flags, fuel_l, pit = _run("abastece 40 litros e limpa tudo no box")
    assert pit.history[0].action == "clear"
    assert (flags, fuel_l) == (FUEL, 40.0)
    assert _plan("limpa tudo e abastece 40 litros, esquece") == []
    assert _plan("desfaz e abastece 40 litros") == ["revert_last_action"]
    assert _plan("o que está programado, limpa tudo e abastece 40 litros") == []


# box/apenas-limpa-antes
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("apenas tira o combustível", ["clear_fuel"]),
        ("tira só o combustível", ["clear_fuel"]),
        ("desmarca apenas os pneus", ["clear_tires"]),
        ("apenas troca os pneus", ["clear_all", "tires 4"]),
        ("apenas troca os pneus, sem combustível", ["clear_all", "tires 4"]),
        ("só os pneus", ["clear_all", "tires 4"]),
        ("só o para-brisa", ["clear_all", "tearoff_windshield"]),
        ("troca só os dianteiros", ["tires lf rf"]),
        ("troca só o pneu traseiro direito", ["tires rr"]),
        ("não abastece, só troca os pneus", ["clear_all", "tires 4"]),
        (
            "apenas troca os pneus e não mexe no combustível",
            ["tires 4", "clear_windshield", "clear_fast_repair"],
        ),
    ],
)
def test_apenas_limpa_antes(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/apenas-limpa-antes
def test_apenas_tira_combustivel_preserva_o_resto() -> None:
    _, flags, _, _ = _run("apenas tira o combustível")
    assert flags == FULL_BOX & ~FUEL


# box/combustivel-uma-acao
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("não coloca 30 litros, coloca 40", ["fuel 40"]),
        ("coloca 30 litros não, 40 litros", ["fuel 40"]),
        ("abastece pro fim, 30 litros", ["set_fuel_auto"]),
        ("não abastece", ["clear_fuel"]),
        ("não abastece 30 litros", ["clear_fuel"]),
    ],
)
def test_combustivel_uma_acao(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/combustivel-ate-o-fim
def test_apenas_abastece_pro_fim_sem_media_nao_mexe_no_box() -> None:
    res, flags, fuel_l, pit = _run("apenas abastece pro fim")
    assert res.handled
    assert pit.history == []
    assert (flags, fuel_l) == (FULL_BOX, 45.0)
    assert "média de consumo" in res.reply
    assert "Confirmado" not in res.reply
    # box/auto-fuel-cede-ao-piloto e box/pausa-do-auto-fuel-por-sinal: nada mudou, entao nao pausa o Auto-Fuel
    assert res.pauses_auto_fuel is False


# box/combustivel-ate-o-fim
def test_apenas_abastece_pro_fim_com_media() -> None:
    res, flags, fuel_l, pit = _run("apenas abastece pro fim", avg=2.5)
    assert pit.history[0].action == "clear"
    assert flags == FUEL
    assert fuel_l == 22.0  # 10,8 voltas * 2,5 L - 5 L no tanque
    assert res.reply.startswith("Confirmado")


# box/combustivel-ate-o-fim: sem media, o outro servico entra e o combustivel marcado nao se perde
def test_apenas_pneus_e_abastece_pro_fim_sem_media() -> None:
    res, flags, fuel_l, _ = _run("apenas troca os pneus e abastece pro fim")
    assert flags == 0x0F | FUEL
    assert fuel_l == 45.0
    assert "quatro pneus" in res.reply
    assert "média de consumo" in res.reply

    _, flags, fuel_l, _ = _run("apenas troca os pneus e abastece pro fim", flags=WINDSHIELD, fuel_l=0.0)
    assert (flags, fuel_l) == (0x0F, 0.0)


# Achados da revisao: frases em que a leitura agia ao contrario do que foi dito.
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # box/composto-troca-quatro
        ("quero pneu de chuva", ["compound wet", "tires 4"]),
        ("só pneu de chuva", ["clear_all", "compound wet", "tires 4"]),
        ("troca os slicks por pneu de chuva", ["compound wet", "tires 4"]),
        # box/pneus-sem-dizer-quais: pneu so citado
        ("coloca 30 litros, os pneus estão bons", ["fuel 30"]),
        ("coloca 30 litros os pneus estão bons", ["fuel 30"]),
        ("coloca 30 litros e pneus", ["fuel 30", "tires 4"]),
        ("coloca 30 litros, pneu não precisa", ["fuel 30", "clear_tires"]),
        ("troca os pneus traseiros, os dianteiros não", ["tires lr rr"]),
        ("troca os pneus traseiros os dianteiros não", ["tires lr rr"]),
        ("troca os pneus da frente, os de trás não", ["tires lf rf"]),
        ("troca os pneus dianteiros, os traseiros estão bons", ["tires lf rf"]),
        ("troca os pneus, menos os dianteiros", ["tires lr rr"]),
        ("só o pneu dianteiro esquerdo", ["tires lf"]),
        # box/negacao-desmarca: relato, ressalva, dupla negacao e limite nao sao recusa
        ("não tenho combustível", []),
        ("não vai dar combustível", []),
        ("não vou chegar com esse combustível", []),
        ("não tenho mais pneu", []),
        ("não aguento mais esses pneus", []),
        ("não mexe nos pneus nem no combustível", []),
        ("não tira o reparo rápido nem os pneus", []),
        ("não tira o vidro nem troca os pneus", ["clear_tires"]),
        ("não deixa de trocar os pneus", ["tires 4"]),
        ("não vou parar sem trocar os pneus", []),
        ("não quero ficar sem combustível", []),
        ("não coloca mais que 30 litros", ["fuel 30"]),
        ("não passa de 30 litros", ["fuel 30"]),
        ("deixa de trocar os pneus", ["clear_tires"]),
        ("reparo rápido não precisa", ["clear_fast_repair"]),
        ("o para-brisa não precisa limpar", ["clear_windshield"]),
        ("troca os quatro pneus, reparo rápido não precisa", ["tires 4", "clear_fast_repair"]),
        ("30 litros, não precisa trocar pneu", ["fuel 30", "clear_tires"]),
        ("dispensa o reparo rápido", ["clear_fast_repair"]),
        ("nunca troca os quatro pneus", ["clear_tires"]),
        ("não saio sem os quatro pneus", []),
        ("não me deixa sair sem 30 litros", []),
        ("sem dó troca os quatro pneus", ["tires 4"]),
        ("troca os quatro pneus menos o dianteiro esquerdo", ["tires rf lr rr"]),
        ("não troca só os dianteiros, troca os quatro pneus", ["tires 4"]),
        ("não só os dianteiros, troca os quatro pneus", ["tires 4"]),
        ("não quero sem pneu, coloca 1.000 litros", ["fuel 1000", "clear_tires"]),
        # box/negacao-desmarca: a recusa acaba quando comeca outro pedido
        ("sem combustível, quatro pneus", ["clear_fuel", "tires 4"]),
        ("desmarca o combustível e os quatro pneus", ["clear_fuel", "clear_tires"]),
        ("sem pneu, combustível até o fim", ["set_fuel_auto", "clear_tires"]),
        ("sem pneu, com reparo rápido", ["clear_tires", "fast_repair"]),
        ("sem pneu, reparo rápido", ["clear_tires", "fast_repair"]),
        ("sem pneu e reparo rápido", ["clear_tires", "clear_fast_repair"]),
        ("desmarca os pneus, o vidro e o reparo rápido", ["clear_tires", "clear_windshield", "clear_fast_repair"]),
        ("sem dano, quatro pneus e 30 litros", ["fuel 30", "tires 4"]),
        ("combustível não quatro pneus", ["clear_fuel", "tires 4"]),
        ("combustível não, pneu sim", ["clear_fuel", "tires 4"]),
        # box/negacao-desmarca: a transcricao costuma perder a virgula
        ("não eu quero trocar os quatro pneus", ["tires 4"]),
        ("não espera troca os quatro pneus", ["tires 4"]),
        ("não deu tempo troca os quatro pneus", ["tires 4"]),
        ("não não, troca os quatro pneus", ["tires 4"]),
        ("sem dano troca os quatro pneus", ["tires 4"]),
        # box/pergunta-nao-age
        ("vou trocar os quatro pneus, tá?", ["tires 4"]),
        ("preciso de quatro pneus e 30 litros, ok?", ["fuel 30", "tires 4"]),
        ("qual a minha posição coloca 30 litros", ["fuel 30"]),
        ("quantas voltas faltam troca os quatro pneus", ["tires 4"]),
        ("quantas voltas dá se coloca 20 litros", []),
        ("dá pra ir sem trocar os pneus?", []),
        ("dá pra terminar sem abastecer?", []),
        ("se eu não abastecer chego no fim?", []),
        ("vai precisar trocar os pneus?", []),
        ("que volta eu troco os pneus?", []),
        ("como faço pra trocar os pneus", []),
        ("me avisa quando for trocar os pneus", []),
        ("todo mundo tá trocando os pneus", []),
        ("troco os pneus?", []),
        ("falta muito pra trocar os pneus?", []),
        ("com 30 litros eu termino a corrida?", []),
        # box/ordem-de-precedencia: overlay e servico se somam
        ("tira o radar e troca os pneus", ["tires 4", "set_overlay"]),
        ("tira o radar e o combustível", ["clear_fuel", "set_overlay"]),
        ("desliga o combustível flutuante", []),
        # box/limpar-tudo-com-ressalva, box/combustivel-uma-acao
        ("limpa tudo e deixa 30 litros", ["clear_all", "fuel 30"]),
        ("coloca 30 não 40 litros", ["fuel 40"]),
        ("coloca 30 litros não 40", ["fuel 40"]),
        ("não só pneu, combustível também", ["tires 4"]),
    ],
)
def test_achados_da_revisao(text: str, expected: list[str]) -> None:
    assert _plan(text) == expected


# box/combustivel-ate-o-fim: limpar foi pedido, entao limpa mesmo sem media
def test_limpa_tudo_e_abastece_pro_fim_sem_media() -> None:
    res, flags, fuel_l, _ = _run("limpa tudo e abastece pro fim")
    assert (flags, fuel_l) == (0, 0.0)
    assert "média de consumo" in res.reply
    _, flags, fuel_l, _ = _run("limpa tudo, troca os pneus e abastece pro fim")
    assert (flags, fuel_l) == (0x0F, 0.0)


# box/litros-inteiros-para-cima: a fala do calculo tambem e o valor enviado
def test_calculo_fala_o_valor_enviado() -> None:
    res, _, fuel_l, _ = _run("abastece até o fim", avg=2.53)
    assert fuel_l == 23.0
    assert "23 litros" in res.reply
