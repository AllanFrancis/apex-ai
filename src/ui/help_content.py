"""Conteudo da Ajuda: a fonte unica das demonstracoes e dos comandos de exemplo, por jogo.

A tela React (`/api/help/demos`) e o dialogo antigo (`help_dialog.py`) desenham o que esta aqui, e o teste
manda cada exemplo pelo roteador local. O texto de uma demonstracao nunca e escrito neste arquivo: sai do
catalogo de falas, do catalogo de alertas ou da resposta do proprio roteador, no estilo do engenheiro.
So as respostas da IA sao exemplo escrito, e vao marcadas como tal.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
import logging
from typing import Any

from src.actions import spoken
from src.actions.command_router import VALID_OVERLAY_IDS, CommandRouter, RoutedExecution
from src.actions.pit_controller import PitController
from src.ai.providers import PROVIDER_CATALOG
from src.audio import alerts
from src.audio.tts_client import VOICE_CATALOG
from src.obs.overlay_text import overlay_name
from src.rules.alert_catalog import ALERT_CATALOG, example_phrase
from src.telemetry.game import IRACING, LMU, game_name
from src.telemetry.lmu_mock import LMUMockClient
from src.telemetry.mock_client import MockTelemetryClient

ROUTE_LOCAL = "local"  # vira acao no box, nos overlays, na tela, na voz ou no chat, sem IA
ROUTE_FACTUAL = "factual"  # pergunta respondida com a telemetria, sem IA
ROUTE_AI = "ai"  # so a IA responde; o roteador local nao pega

KIND_PHRASE = "phrase"  # fala do catalogo `PHRASES`
KIND_ALERT = "alert"  # frase de exemplo de um alerta de `ALERT_CATALOG`
KIND_COMMAND = "command"  # resposta do roteador local ao comando do exemplo
KIND_AI = "ai"  # exemplo escrito: a resposta real da IA muda com a corrida

AI_EXAMPLE_NOTE = "Exemplo de resposta: a IA responde com os dados da sua corrida, então o texto muda."
REPEAT_BUTTON_LABEL = "Ouvir de novo"  # `REPLAY_LABEL` de frontend/src/config/radioFeed.ts


@dataclass(frozen=True)
class HelpExample:
    """Uma frase que a Ajuda ensina, com o efeito que ela promete e o teste confere."""

    say: str
    does: str
    route: str
    # acoes que o roteador local tira da frase, na ordem: (nome, parametros)
    actions: tuple[tuple[str, dict[str, Any]], ...] = ()
    # pedacos que a resposta falada precisa trazer, na telemetria simulada
    reply_has: tuple[str, ...] = ()


@dataclass(frozen=True)
class HelpGroup:
    id: str
    title: str
    examples: tuple[HelpExample, ...]
    note: str = ""


@dataclass(frozen=True)
class HelpDemo:
    id: str
    category: str  # intro | offline | ai
    title: str
    kind: str
    prompt: str = ""  # o que aparece sob o titulo quando nao ha frase do piloto
    effect: str = ""
    phrase_key: str = ""  # KIND_PHRASE
    rule_id: str = ""  # KIND_ALERT
    example: HelpExample | None = None  # KIND_COMMAND
    ai_say: str = ""  # KIND_AI: a pergunta
    ai_text: str = ""  # KIND_AI: a resposta de exemplo
    fields: dict[str, str] = field(default_factory=dict)
    game: str = IRACING  # de qual simulado sai a resposta de KIND_COMMAND


def _tires(lf: bool, rf: bool, lr: bool, rr: bool) -> tuple[str, dict[str, Any]]:
    return ("change_tires", {"lf": lf, "rf": rf, "lr": lr, "rr": rr})


_ALL_TIRES = _tires(True, True, True, True)

_EX_FUEL_TIRES = HelpExample(
    "Coloca 40 litros e troca os quatro pneus",
    "Marca 40 litros e os quatro pneus no box do iRacing.",
    ROUTE_LOCAL,
    actions=(("set_fuel", {"liters": 40.0}), _ALL_TIRES),
    reply_has=("40 litros e quatro pneus",),
)
_EX_BOX_ONLY_FUEL = HelpExample(
    "Quero entrar no box e apenas abastecer 50 litros",
    "Desmarca pneus, para-brisa e reparo rápido e deixa só os 50 litros. Não envia nada no chat.",
    ROUTE_LOCAL,
    actions=(("clear_all", {}), ("set_fuel", {"liters": 50.0})),
    reply_has=("só 50 litros, o resto do box desmarcado",),
)
_EX_WET_REPAIR = HelpExample(
    "Coloca pneu de chuva e ativa reparo rápido",
    "Troca o composto para chuva, marca os quatro pneus e o reparo rápido.",
    ROUTE_LOCAL,
    actions=(("set_tire_compound", {"compound": "wet"}), _ALL_TIRES, ("fast_repair", {})),
    reply_has=("pneu de chuva, quatro pneus e reparo rápido",),
)
_EX_HIDE_STANDINGS = HelpExample(
    "Oculta o overlay de classificação",
    "Tira o overlay Classificação da tela do jogo.",
    ROUTE_LOCAL,
    actions=(("set_overlay", {"target": "standings", "enabled": False}),),
    reply_has=("classificação ocultada",),
)

# A pergunta que o checklist de primeiro uso manda fazer
FIRST_QUESTION = HelpExample(
    "o combustível dá até o fim?", "Diz se o tanque chega à bandeirada e quanto falta abastecer.",
    ROUTE_FACTUAL, reply_has=("até o fim",),
)

HELP_GROUPS: tuple[HelpGroup, ...] = (
    HelpGroup(
        "box",
        "Box e pneus",
        (
            HelpExample(
                "coloca 40 litros", "Marca 40 litros de combustível.", ROUTE_LOCAL,
                actions=(("set_fuel", {"liters": 40.0}),), reply_has=("40 litros",),
            ),
            HelpExample(
                "coloca 10 galões", "Converte para litros e marca 38 litros.", ROUTE_LOCAL,
                actions=(("set_fuel", {"liters": 37.9}),), reply_has=("38 litros",),
            ),
            HelpExample(
                "combustível até o fim", "Calcula e marca os litros para chegar à bandeirada.", ROUTE_LOCAL,
                actions=(("set_fuel_auto", {}),), reply_has=("litros até o fim",),
            ),
            HelpExample(
                "só 30 litros sem pneus", "Desmarca o resto do box e deixa só os 30 litros.", ROUTE_LOCAL,
                actions=(("clear_all", {}), ("set_fuel", {"liters": 30.0})),
                reply_has=("só 30 litros, o resto do box desmarcado",),
            ),
            HelpExample(
                "trocar pneu dianteiro direito", "Marca só o pneu dianteiro direito.", ROUTE_LOCAL,
                actions=(_tires(False, True, False, False),), reply_has=("pneu dianteiro direito",),
            ),
            HelpExample(
                "combustível até o fim e troca só os pneus dianteiros",
                "Marca os litros até o fim e os dois pneus dianteiros.", ROUTE_LOCAL,
                actions=(("set_fuel_auto", {}), _tires(True, True, False, False)),
                reply_has=("litros até o fim e pneus dianteiros",),
            ),
            _EX_WET_REPAIR,
            HelpExample(
                "desmarca tudo no box", "Limpa todos os serviços marcados.", ROUTE_LOCAL,
                actions=(("clear_all", {"requested": True}),), reply_has=("box limpo",),
            ),
            HelpExample(
                "o que tem no box?", "Diz o que está marcado para a parada.", ROUTE_FACTUAL,
                reply_has=("no box",),
            ),
            HelpExample(
                "tenho reparo rápido?", "Diz os incidentes, o reparo pendente e os reparos rápidos que restam.",
                ROUTE_FACTUAL, reply_has=("reparo rápido", "incidentes"),
            ),
        ),
    ),
    HelpGroup(
        "undo",
        "Desfazer, desistir e interromper",
        (
            HelpExample(
                "reverter", "Desfaz o último ajuste de box, overlay, tela, volume ou voz.", ROUTE_LOCAL,
                actions=(("revert_last_action", {}),),
            ),
            HelpExample(
                "esquece", "Desiste da frase: o engenheiro responde “Beleza, ignorado.” e não mexe em nada.",
                ROUTE_LOCAL, reply_has=("Beleza, ignorado.",),
            ),
        ),
        note=(
            "Para interromper a fala do engenheiro, diga “Apex” por cima dela ou aperte o Push-to-Talk: "
            "ele para na hora e ouve você."
        ),
    ),
    HelpGroup(
        "overlays",
        "Overlays e telas",
        (
            HelpExample(
                "ativar overlay frente e trás", "Mostra o overlay Frente & Trás.", ROUTE_LOCAL,
                actions=(("set_overlay", {"target": "gap_rivals", "enabled": True}),),
                reply_has=("overlay frente e trás ativado",),
            ),
            HelpExample(
                "ocultar mapa", "Tira o Mapa da Pista da tela do jogo.", ROUTE_LOCAL,
                actions=(("set_overlay", {"target": "track_map", "enabled": False}),),
                reply_has=("mapa da pista ocultado",),
            ),
            HelpExample(
                "mostrar a legenda do rádio", "Mostra a Legenda do Rádio.", ROUTE_LOCAL,
                actions=(("set_overlay", {"target": "apex_ai", "enabled": True}),),
                reply_has=("legenda do rádio ativada",),
            ),
            HelpExample(
                "esconde todos os overlays", "Oculta todos os overlays de uma vez.", ROUTE_LOCAL,
                actions=(("set_overlay", {"target": "all", "enabled": False}),),
                reply_has=("todos os overlays ocultados",),
            ),
            HelpExample(
                "destrava os overlays", "Libera os overlays para arrastar; “trava os overlays” prende de novo.",
                ROUTE_LOCAL, actions=(("set_overlays_locked", {"locked": False}),),
                reply_has=("overlays destravados",),
            ),
            HelpExample(
                "abrir telemetria", "Abre a tela Telemetria do app.", ROUTE_LOCAL,
                actions=(("navigate_ui", {"tab": "telemetry"}),), reply_has=("tela Telemetria aberta",),
            ),
            HelpExample(
                "abrir painel All-in-One", "Abre o Painel All-in-One.", ROUTE_LOCAL,
                actions=(("navigate_ui", {"tab": "allinone"}),), reply_has=("Painel All-in-One",),
            ),
        ),
    ),
    HelpGroup(
        "voice",
        "Voz, volume e chat",
        (
            HelpExample(
                "volume em 60%", "Põe o volume do engenheiro em 60 por cento.", ROUTE_LOCAL,
                actions=(("set_volume", {"percent": 60}),), reply_has=("volume em",),
            ),
            HelpExample(
                "tira do mudo", "Devolve o volume de antes de silenciar.", ROUTE_LOCAL,
                actions=(("set_volume", {"percent": -1}),), reply_has=("volume em",),
            ),
            HelpExample(
                "falar mais rápido", "Acelera a fala do engenheiro.", ROUTE_LOCAL,
                actions=(("adjust_speech_speed", {"delta": 0.15}),),
            ),
            HelpExample(
                "trocar voz para Cadu", "Troca a voz do engenheiro pelo nome.", ROUTE_LOCAL,
                actions=(("set_voice", {"voice": "cadu"}),),
            ),
            HelpExample(
                "troca para voz feminina", "Troca para uma voz feminina (ou “voz masculina”).", ROUTE_LOCAL,
                actions=(("set_voice", {"voice": "feminina"}),),
            ),
            HelpExample(
                "manda boa noite no chat", "Escreve “Boa noite” no chat do iRacing.", ROUTE_LOCAL,
                actions=(("send_chat_text", {"text": "Boa noite"}),), reply_has=("Boa noite", "chat"),
            ),
        ),
    ),
    HelpGroup(
        "questions",
        "Perguntas respondidas sem IA",
        (
            HelpExample(
                "como está minha posição na classe?", "Diz a posição, a volta e quanto falta.", ROUTE_FACTUAL,
                reply_has=("Você está em P",),
            ),
            FIRST_QUESTION,
            HelpExample(
                "quanto combustível eu tenho?", "Diz os litros no tanque e para quantas voltas dão.",
                ROUTE_FACTUAL, reply_has=("litros no tanque",),
            ),
            HelpExample(
                "qual a diferença pro carro da frente?", "Diz a distância, em segundos, para o carro da frente.",
                ROUTE_FACTUAL, reply_has=("Carro da frente", "segundo"),
            ),
            HelpExample(
                "qual a pressão dos pneus?", "Diz o composto e a pressão fria dos pneus.", ROUTE_FACTUAL,
                reply_has=("pressão fria",),
            ),
            HelpExample(
                "qual o balanço de freio?", "Diz o balanço de freio atual.", ROUTE_FACTUAL,
                reply_has=("Balanço de freio em",),
            ),
        ),
    ),
    HelpGroup(
        "ai",
        "Só com IA",
        (
            HelpExample(
                "repete",
                "Por voz, o engenheiro explica a última resposta com outras palavras; sem IA, repete a última fala. "
                f"Para ouvir o texto exato outra vez, use o botão “{REPEAT_BUTTON_LABEL}” no rádio do Pit Wall.",
                ROUTE_AI,
            ),
        ),
    ),
)

HELP_DEMOS: tuple[HelpDemo, ...] = (
    HelpDemo(
        "intro", "intro", "Teste do rádio", KIND_PHRASE,
        prompt="Como o engenheiro soa no seu rádio", effect="A frase de teste de voz, na voz e no estilo escolhidos.",
        phrase_key="voice_test",
    ),
    HelpDemo(
        "offline_fuel_low", "offline", "Alerta de combustível baixo", KIND_ALERT,
        prompt="Automático (sem IA)", rule_id="fuel_low",
    ),
    HelpDemo(
        "offline_rejoin_hold", "offline", "Retorno à pista: aguardar", KIND_ALERT,
        prompt="Automático ao sair da pista", rule_id="rejoin_voice",
    ),
    HelpDemo("offline_fuel_tires", "offline", "Abastecer e trocar pneus", KIND_COMMAND, example=_EX_FUEL_TIRES),
    HelpDemo("offline_box_exclusive", "offline", "Só combustível no box", KIND_COMMAND, example=_EX_BOX_ONLY_FUEL),
    HelpDemo("offline_wet_repair", "offline", "Pneu de chuva e reparo rápido", KIND_COMMAND, example=_EX_WET_REPAIR),
    HelpDemo("offline_overlay_hide", "offline", "Overlays por voz", KIND_COMMAND, example=_EX_HIDE_STANDINGS),
    HelpDemo(
        "ai_undercut", "ai", "Estratégia de undercut", KIND_AI,
        ai_say="Vale a pena parar agora pro undercut no P3?",
        ai_text="P3 está dois décimos mais lento. Parar agora abre uma janela limpa de undercut.",
        effect="Cruza ritmo, combustível e distâncias da telemetria com o provedor de IA ativo.",
    ),
    HelpDemo(
        "ai_corners", "ai", "Análise de curvas", KIND_AI,
        ai_say="Onde estou perdendo mais tempo na volta?",
        ai_text="Maior perda na curva 3 por frear cedo demais. Ganho estimado de 0,35 s.",
        effect="Usa o mapeamento de curvas da sessão: entrada, apex e saída.",
    ),
    HelpDemo(
        "ai_memory_tires", "ai", "Memória da conversa", KIND_AI,
        ai_say="E eles aguentam até o fim do stint?",
        ai_text="Você já rodou 12 voltas neste jogo. Ainda mantém ritmo estável até o box.",
        effect="Usa as últimas falas do rádio para entender perguntas de continuação.",
    ),
    HelpDemo(
        "ai_sof_box", "ai", "SOF, iRating e plano de box", KIND_AI,
        ai_say="Qual o SOF e o que tá programado no box?",
        ai_text="SOF em 2.200. No box estão marcados 45 litros sem troca de pneus.",
        effect="Junta duas perguntas numa resposta, com o que está marcado no simulador.",
    ),
)


# interface/ajuda-por-jogo: no Le Mans Ultimate o engenheiro aconselha e quem marca e o piloto
_LMU_BOX_ADVICE = HelpExample(
    "quanto coloco de combustível?", "Diz quantos litros, quanta energia virtual e qual pneu marcar no menu do box.",
    ROUTE_FACTUAL, reply_has=("Marque você no menu do box", "litros"),
)
_LMU_ENERGY = HelpExample(
    "como está a energia virtual?", "Diz a energia e os litros que restam, com as voltas de cada um.",
    ROUTE_FACTUAL, reply_has=("de energia virtual", "litros no tanque"),
)
_LMU_BOX_GROUP = HelpGroup(
    "box",
    "Conselho de box",
    (
        _LMU_BOX_ADVICE,
        HelpExample(
            "qual pneu eu uso?", "Diz se vale trocar os pneus, e por quais, junto com o resto da parada.",
            ROUTE_FACTUAL, reply_has=("no menu do box", "pneus"),
        ),
        HelpExample(
            "o que vamos fazer no box?", "Resume a parada que o engenheiro recomenda agora.", ROUTE_FACTUAL,
            reply_has=("Marque você no menu do box",),
        ),
    ),
    note="O engenheiro faz a conta e você marca: no Le Mans Ultimate só o piloto mexe no menu de box.",
)
_LMU_QUESTIONS = HelpGroup(
    "questions",
    "Perguntas respondidas sem IA",
    (
        HelpExample(
            "como está minha posição na classe?", "Diz a posição, a volta e quanto falta.", ROUTE_FACTUAL,
            reply_has=("Você está em P",),
        ),
        HelpExample(
            FIRST_QUESTION.say, "Diz se dá para chegar à bandeirada e, se não der, o que marcar no box.",
            ROUTE_FACTUAL, reply_has=("Sem parar não chega",),
        ),
        _LMU_ENERGY,
        HelpExample(
            "tem punição?", "Diz as punições a cumprir e os pontos de limite de pista.", ROUTE_FACTUAL,
            reply_has=("punição", "Limites de pista"),
        ),
        HelpExample(
            "como estão os pneus?", "Diz o composto e a roda mais gasta, medidos na pista.", ROUTE_FACTUAL,
            reply_has=("Você está com pneu", "roda mais gasta"),
        ),
        HelpExample(
            "o carro tem dano?", "Diz o dano, as temperaturas e o combustível.", ROUTE_FACTUAL, reply_has=("danos",),
        ),
        HelpExample(
            "quem está ao volante?", "Diz quem da equipe está pilotando.", ROUTE_FACTUAL, reply_has=("ao volante",),
        ),
        HelpExample(
            "qual o balanço de freio?", "Diz o balanço de freio atual.", ROUTE_FACTUAL,
            reply_has=("Balanço de freio em",),
        ),
    ),
)


def _lmu_group(group: HelpGroup) -> HelpGroup:
    """O grupo do iRacing como ele vale no LMU: sem o box por comando nem o chat."""
    if group.id == "box":
        return _LMU_BOX_GROUP
    if group.id == "questions":
        return _LMU_QUESTIONS
    if group.id == "undo":
        undo = replace(group.examples[0], does="Desfaz o último ajuste de overlay, tela, volume ou voz.")
        return replace(group, examples=(undo, *group.examples[1:]))
    if group.id == "voice":
        kept = tuple(ex for ex in group.examples if not any(name.startswith("send_chat") for name, _ in ex.actions))
        return replace(group, title="Voz e volume", examples=kept)
    return group


_LMU_GROUPS = tuple(_lmu_group(group) for group in HELP_GROUPS)

_ONLY_IRACING_DEMOS = ("offline_fuel_tires", "offline_box_exclusive", "offline_wet_repair", "ai_sof_box")
_LMU_DEMOS: tuple[HelpDemo, ...] = (
    *(replace(demo, game=LMU) for demo in HELP_DEMOS if demo.id not in _ONLY_IRACING_DEMOS),
    HelpDemo(
        "offline_energy_low", "offline", "Alerta de energia virtual baixa", KIND_ALERT,
        prompt="Automático (sem IA)", rule_id="energy_low", game=LMU,
    ),
    HelpDemo("offline_box_advice", "offline", "Conselho de box", KIND_COMMAND, example=_LMU_BOX_ADVICE, game=LMU),
    HelpDemo("offline_energy", "offline", "Energia virtual", KIND_COMMAND, example=_LMU_ENERGY, game=LMU),
    HelpDemo(
        "ai_energy_plan", "ai", "Energia virtual e plano de box", KIND_AI,
        ai_say="Vale a pena economizar energia pra pular uma parada?",
        ai_text="Não compensa agora. A energia dá para 12 voltas e faltam 20, então a parada é certa.",
        effect="Cruza a energia virtual, o combustível e as voltas que faltam com o provedor de IA ativo.",
        game=LMU,
    ),
)


def help_groups(game: str = IRACING) -> tuple[HelpGroup, ...]:
    return _LMU_GROUPS if game == LMU else HELP_GROUPS


def help_demos(game: str = IRACING) -> tuple[HelpDemo, ...]:
    return _LMU_DEMOS if game == LMU else HELP_DEMOS


def find_demo(demo_id: str, game: str = IRACING) -> HelpDemo | None:
    """A demonstracao do jogo ativo; a do outro serve a quem ja a tinha na tela quando o jogo trocou."""
    both = (*help_demos(game), *HELP_DEMOS, *_LMU_DEMOS)
    return next((demo for demo in both if demo.id == demo_id), None)


def game_notes(game: str = IRACING) -> list[str]:
    """O que o piloto precisa saber daquele jogo antes de ir para a pista."""
    if game != LMU:
        return []
    return [
        "No Le Mans Ultimate, ligue “Enable Plugins” em Settings, Gameplay, e reinicie o jogo: "
        "sem isso ele não libera a telemetria.",
        "No Le Mans Ultimate o engenheiro aconselha e você marca: ele diz os litros, a energia virtual e os pneus, "
        "e você põe no menu de box do jogo. Para ele marcar quando você pedir, ligue “Deixar o engenheiro alterar o box” "
        "nas Configurações do jogo, em Alertas, e diga “coloca 60 por cento de energia” ou “troca os quatro pneus”.",
    ]


def all_examples(game: str = IRACING) -> tuple[HelpExample, ...]:
    """Todo comando que a Ajuda ensina: os dos grupos e os das demonstracoes, sem repetir."""
    seen: dict[str, HelpExample] = {}
    for group in help_groups(game):
        for example in group.examples:
            seen.setdefault(example.say, example)
    for demo in help_demos(game):
        if demo.example is not None:
            seen.setdefault(demo.example.say, demo.example)
        if demo.kind == KIND_AI:
            seen.setdefault(demo.ai_say, HelpExample(demo.ai_say, demo.effect, ROUTE_AI))
    return tuple(seen.values())


def run_example(
    say: str,
    effects: list[tuple[Any, ...]] | None = None,
    client: MockTelemetryClient | LMUMockClient | None = None,
    game: str = IRACING,
) -> RoutedExecution:
    """Manda a frase pelo roteador local contra a telemetria simulada; nada chega ao simulador.

    `effects` recebe o que os manipuladores de overlay, tela, volume, velocidade, voz e desfazer receberam;
    `client` e o simulador de mentira, para quem quer olhar o box depois; sem ele, vale o simulado de `game`.
    Sem resposta local, tenta a pergunta factual; `handled=False` quer dizer que a frase iria a IA.
    """
    seen = effects if effects is not None else []
    client = client or (LMUMockClient() if game == LMU else MockTelemetryClient())
    client.connect()
    pit = PitController(client, audio_player=None, announce_confirmations=False)
    state = client.read_state()
    router = CommandRouter()

    def _volume(mode: str, value: int) -> int:
        seen.append(("volume", mode, value))
        return value if mode == "set" and value >= 0 else 60

    def _speed(mode: str, value: float) -> str:
        seen.append(("speed", mode, value))
        return "fala mais rápida" if value > 0 else "fala mais lenta"

    def _voice(name: str) -> tuple[bool, str]:
        seen.append(("voice", name))
        return True, f"voz {name}"

    def _revert() -> tuple[bool, str]:
        seen.append(("revert",))
        return False, spoken.nothing_to_undo(state.game)  # no box de mentira ninguem pediu nada antes

    # O box de mentira nao e pedido do piloto: nao escreve "[MOCK PIT]" no log nem conta como fala dita
    pit_log = logging.getLogger("src.actions.pit_controller")
    level = pit_log.level
    pit_log.setLevel(logging.WARNING)
    try:
        with alerts.PHRASE_BOOK.untouched():
            return _route(router, say, state, pit, seen, _volume, _speed, _voice, _revert)
    finally:
        pit_log.setLevel(level)


def _route(router: CommandRouter, say: str, state: Any, pit: PitController, seen: list[tuple[Any, ...]],
           volume: Any, speed: Any, voice: Any, revert: Any) -> RoutedExecution:
    routed = router.try_handle_local(
        say,
        state,
        pit,
        overlay_handler=lambda patch: seen.append(("overlay", patch)),
        ui_nav_handler=lambda tab, sub: seen.append(("ui", tab, sub)),
        volume_handler=volume,
        speech_speed_handler=speed,
        voice_switch_handler=voice,
        revert_handler=revert,
    )
    if routed.handled:
        return routed
    return router.try_handle_factual_query(say, state)


def demo_text(demo: HelpDemo) -> str:
    """O texto que a demonstracao mostra e toca, tirado de onde o engenheiro tira a fala."""
    chosen = alerts.PHRASE_BOOK
    if demo.kind == KIND_PHRASE:
        return chosen.pick(demo.phrase_key).format(**demo.fields)
    if demo.kind == KIND_ALERT:
        return example_phrase(demo.rule_id, chosen.pick)
    if demo.kind == KIND_COMMAND and demo.example is not None:
        return run_example(demo.example.say, game=demo.game).reply
    return demo.ai_text


def demo_prompt(demo: HelpDemo) -> str:
    if demo.example is not None:
        return f"“{demo.example.say}”"
    return f"“{demo.ai_say}”" if demo.kind == KIND_AI else demo.prompt


def demo_effect(demo: HelpDemo) -> str:
    if demo.kind == KIND_ALERT:
        return ALERT_CATALOG[demo.rule_id].when
    if demo.example is not None:
        return demo.example.does
    return demo.effect


def _short_voice(entry: dict[str, Any]) -> str:
    return str(entry["label"]).split("(")[0].strip()


def help_facts(game: str = IRACING) -> dict[str, Any]:
    """Numeros e nomes que a Ajuda cita, lidos das listas do app em vez de escritos no texto."""
    return {
        "overlays": [overlay_name(oid) for oid in VALID_OVERLAY_IDS],
        "providers": [spec.name for spec in PROVIDER_CATALOG],
        "free_providers": [spec.name for spec in PROVIDER_CATALOG if spec.billing_tier == "free"],
        "offline_voices": [_short_voice(v) for v in VOICE_CATALOG if v.get("mode") == "offline"],
        "online_voices": [_short_voice(v) for v in VOICE_CATALOG if v.get("mode") != "offline"],
        "first_question": FIRST_QUESTION.say,
        "ai_example_note": AI_EXAMPLE_NOTE,
        "game_name": game_name(game),
        "game_notes": game_notes(game),
    }


def join_names(names: list[str], last: str = "e") -> str:
    """"A, B e C": a lista por extenso, com a ultima palavra de ligacao escolhida."""
    if len(names) <= 1:
        return "".join(names)
    return f"{', '.join(names[:-1])} {last} {names[-1]}"


def public_demos(game: str = IRACING) -> list[dict[str, Any]]:
    return [
        {
            "id": demo.id,
            "category": demo.category,
            "title": demo.title,
            "prompt": demo_prompt(demo),
            "text": demo_text(demo),
            "effect": demo_effect(demo),
            "illustrative": demo.kind == KIND_AI,
        }
        for demo in help_demos(game)
    ]


def public_groups(game: str = IRACING) -> list[dict[str, Any]]:
    return [
        {
            "id": group.id,
            "title": group.title,
            "note": group.note,
            "needs_ai": all(example.route == ROUTE_AI for example in group.examples),
            "examples": [{"say": example.say, "does": example.does} for example in group.examples],
        }
        for group in help_groups(game)
    ]
