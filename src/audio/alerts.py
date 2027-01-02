from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import IntEnum
import random
import re


class AlertPriority(IntEnum):
    """Prioridade na fila de radio (menor numero = maior prioridade)."""

    CRITICAL = 0  # Combustivel critico, aviso de box imediato
    HIGH = 1      # Combustivel baixo, chuva, limite de incidentes, confirmacao de pit
    NORMAL = 2    # Rival nos boxes, resposta sob demanda da IA
    LOW = 3       # Melhor volta pessoal, dicas de ritmo/ABS


@dataclass(frozen=True, slots=True)
class FixedAlert:
    alert_id: str
    text: str
    priority: AlertPriority
    cooldown_sec: float = 20.0
    category: str = "general"
    one_shot: bool = False  # a regra nao dispara de novo: interromper a fala adia o aviso em vez de descarta-lo


FIXED_ALERTS: dict[str, FixedAlert] = {
    "fuel_low": FixedAlert(
        alert_id="fuel_low",
        text="Atenção, combustível baixo.",
        priority=AlertPriority.HIGH,
        cooldown_sec=45.0,
        category="fuel",
        one_shot=True,
    ),
    "fuel_critical": FixedAlert(
        alert_id="fuel_critical",
        text="Combustível crítico! Box nesta volta.",
        priority=AlertPriority.CRITICAL,
        cooldown_sec=25.0,
        category="fuel",
    ),
    # So no Le Mans Ultimate (alertas/cada-aviso-no-seu-jogo)
    "energy_low": FixedAlert(
        alert_id="energy_low",
        text="Atenção, energia virtual baixa.",
        priority=AlertPriority.HIGH,
        cooldown_sec=45.0,
        category="fuel",
        one_shot=True,
    ),
    "energy_critical": FixedAlert(
        alert_id="energy_critical",
        text="Energia virtual crítica! Box nesta volta.",
        priority=AlertPriority.CRITICAL,
        cooldown_sec=25.0,
        category="fuel",
    ),
    "full_course_yellow": FixedAlert(
        alert_id="full_course_yellow",
        text="Amarela geral. Reduza e mantenha a posição.",
        priority=AlertPriority.HIGH,
        cooldown_sec=20.0,
        category="flags",
        one_shot=True,
    ),
    "fcy_pits_closed": FixedAlert(
        alert_id="fcy_pits_closed",
        text="Amarela geral, box fechado. Não pare agora.",
        priority=AlertPriority.HIGH,
        cooldown_sec=20.0,
        category="flags",
    ),
    "fcy_pits_open": FixedAlert(
        alert_id="fcy_pits_open",
        text="Box aberto na amarela geral.",
        priority=AlertPriority.HIGH,
        cooldown_sec=20.0,
        category="flags",
    ),
    "fcy_last_lap": FixedAlert(
        alert_id="fcy_last_lap",
        text="Última volta da amarela geral. Prepare a relargada.",
        priority=AlertPriority.HIGH,
        cooldown_sec=20.0,
        category="flags",
    ),
    "fcy_resume": FixedAlert(
        alert_id="fcy_resume",
        text="Fim da amarela geral. Pista em bandeira verde.",
        priority=AlertPriority.HIGH,
        cooldown_sec=20.0,
        category="flags",
    ),
    "track_limits": FixedAlert(
        alert_id="track_limits",
        text="Atenção, você está perto de uma punição por limites de pista.",
        priority=AlertPriority.HIGH,
        cooldown_sec=20.0,
        category="incidents",
    ),
    "penalty_pending": FixedAlert(
        alert_id="penalty_pending",
        text="Atenção, você recebeu uma punição. Verifique como cumprir.",
        priority=AlertPriority.CRITICAL,
        cooldown_sec=30.0,
        category="flags",
    ),
    "best_lap": FixedAlert(
        alert_id="best_lap",
        text="Melhor volta pessoal! Excelente ritmo.",
        priority=AlertPriority.LOW,
        cooldown_sec=30.0,
        category="pace",
    ),
    "incident_warning": FixedAlert(
        alert_id="incident_warning",
        text="Mais um incidente registrado. Mantenha o carro limpo.",
        priority=AlertPriority.NORMAL,
        cooldown_sec=20.0,
        category="incidents",
    ),
    "incident_near_limit": FixedAlert(
        alert_id="incident_near_limit",
        text="Atenção, você está perto do limite de incidentes. Evite off-tracks.",
        priority=AlertPriority.CRITICAL,
        cooldown_sec=45.0,
        category="incidents",
    ),
    "rain_starting": FixedAlert(
        alert_id="rain_starting",
        text="Começando a garoar na pista. Atenção à aderência.",
        priority=AlertPriority.HIGH,
        cooldown_sec=60.0,
        category="weather",
        one_shot=True,
    ),
    "track_wet": FixedAlert(
        alert_id="track_wet",
        text="Pista ficando molhada. Avalie troca para pneus de chuva.",
        priority=AlertPriority.HIGH,
        cooldown_sec=60.0,
        category="weather",
        one_shot=True,
    ),
    "track_drying": FixedAlert(
        alert_id="track_drying",
        text="Pista secando. Fique atento ao momento de voltar para slicks.",
        priority=AlertPriority.NORMAL,
        cooldown_sec=60.0,
        category="weather",
        one_shot=True,
    ),
    "rival_ahead_pit": FixedAlert(
        alert_id="rival_ahead_pit",
        text="Carro da frente entrou nos boxes. Ar limpo, acelera!",
        priority=AlertPriority.NORMAL,
        cooldown_sec=45.0,
        category="rivals",
    ),
    "rival_behind_pit": FixedAlert(
        alert_id="rival_behind_pit",
        text="Carro de trás entrou nos boxes.",
        priority=AlertPriority.LOW,
        cooldown_sec=45.0,
        category="rivals",
    ),
    "pit_confirmed": FixedAlert(
        alert_id="pit_confirmed",
        text="Configuração de box confirmada.",
        priority=AlertPriority.HIGH,
        cooldown_sec=5.0,
        category="pit",
    ),
    # Auto-Fuel: o "serio" com os litros esta em PHRASES; este texto vale sem o dado da lacuna.
    "auto_fuel_set": FixedAlert(
        alert_id="auto_fuel_set",
        text="Combustível automático marcado no box.",
        priority=AlertPriority.HIGH,
        cooldown_sec=5.0,
        category="pit",
    ),
    "auto_fuel_none": FixedAlert(
        alert_id="auto_fuel_none",
        text="Combustível suficiente até o fim. Abastecimento desmarcado.",
        priority=AlertPriority.HIGH,
        cooldown_sec=5.0,
        category="pit",
    ),
    "pit_cleared": FixedAlert(
        alert_id="pit_cleared",
        text="Serviços de box limpos.",
        priority=AlertPriority.HIGH,
        cooldown_sec=5.0,
        category="pit",
    ),
    "abs_heavy": FixedAlert(
        alert_id="abs_heavy",
        text="ABS atuando forte nas freadas. Cuide dos pneus dianteiros.",
        priority=AlertPriority.LOW,
        cooldown_sec=45.0,
        category="pace",
    ),
    "yellow_flag": FixedAlert(
        alert_id="yellow_flag",
        text="Bandeira amarela à frente. Atenção na pista.",
        priority=AlertPriority.HIGH,
        cooldown_sec=20.0,
        category="flags",
        one_shot=True,
    ),
    "blue_flag": FixedAlert(
        alert_id="blue_flag",
        text="Bandeira azul. Carro mais rápido se aproximando.",
        priority=AlertPriority.NORMAL,
        cooldown_sec=25.0,
        category="flags",
    ),
    "white_flag": FixedAlert(
        alert_id="white_flag",
        text="Última volta! Mantenha o foco até a bandeirada.",
        priority=AlertPriority.HIGH,
        cooldown_sec=120.0,
        category="flags",
        one_shot=True,
    ),
    "black_flag": FixedAlert(
        alert_id="black_flag",
        text="Atenção, bandeira preta recebida! Verifique a penalidade.",
        priority=AlertPriority.CRITICAL,
        cooldown_sec=30.0,
        category="flags",
    ),
    "pit_limiter_off": FixedAlert(
        alert_id="pit_limiter_off",
        text="Atenção! Limitador de box desligado, reduza a velocidade!",
        priority=AlertPriority.CRITICAL,
        cooldown_sec=12.0,
        category="pit",
    ),
}


STYLE_SERIOUS = "serio"
STYLE_PARTNER = "parceiro"
STYLE_BANTER = "resenha"
DEFAULT_STYLE = STYLE_PARTNER
# Valor de `audio.engineer_style` -> rotulo das telas (a lista do TypeScript e conferida contra esta).
ENGINEER_STYLE_LABELS: dict[str, str] = {
    STYLE_SERIOUS: "Sério",
    STYLE_PARTNER: "Parceiro",
    STYLE_BANTER: "Resenha",
}
# Sem nome na telemetria o engenheiro diz "piloto". O nome abre uma de cada tres falas, em media:
# como nunca sai em duas seguidas, a chance por fala e 1/2 (media = p / (1 + p) = 1/3).
DRIVER_FALLBACK = "piloto"
NAME_CHANCE = 0.5
# alertas/giria-ligada-ao-aviso: de quantas em quantas vezes o aviso termina com a giria ligada a ele.
SLANG_CLOSE_CHANCE = 1 / 3

# Palavra-chave que abre toda versao sorteada de um alerta critico, e o tamanho maximo dela.
# O estilo "serio" fica de fora: guarda a frase unica de antes.
CRITICAL_KEYWORDS: dict[str, tuple[str, ...]] = {
    "fuel_critical": ("Box", "Tanque", "Combustível"),
    "energy_critical": ("Box", "Energia"),
    "incident_near_limit": ("Incidentes", "Limite"),
    "penalty_pending": ("Punição",),
    "black_flag": ("Bandeira preta",),
    "pit_limiter_off": ("Limitador",),
    "rejoin_hold": ("Aguarde", "Segura", "Espera"),
}
CRITICAL_MAX_WORDS = 8

# fala -> estilo -> versoes. Nos alertas de FIXED_ALERTS o estilo "serio" e o `text` do catalogo;
# aqui ele so aparece nas falas com lacuna ({voltas}, {chegada}, {ganho}, {saida}, {perda}, {litros})
# e nas que nao sao alerta (retornos ao piloto, abertura da confirmacao).
# Estilo novo entra como mais uma chave em cada fala, sem mexer em quem sorteia.
PHRASES: dict[str, dict[str, tuple[str, ...]]] = {
    "fuel_low": {
        STYLE_SERIOUS: ("Atenção, combustível baixo. Menos de {voltas}.",),
        STYLE_PARTNER: (
            "Combustível baixo. Dá pra menos de {voltas}.",
            "Tanque baixando. Menos de {voltas} de combustível.",
            "Fica ligado no combustível: menos de {voltas}.",
        ),
    },
    "fuel_critical": {
        STYLE_PARTNER: (
            "Tanque no osso! Box nesta volta.",
            "Box, box! Combustível no fim.",
            "Box nesta volta! Tanque secando.",
            "Combustível crítico! Box agora.",
        ),
    },
    "energy_low": {
        STYLE_SERIOUS: ("Atenção, energia virtual baixa. Menos de {voltas}.",),
        STYLE_PARTNER: (
            "Energia virtual baixa. Dá pra menos de {voltas}.",
            "Energia baixando. Menos de {voltas} pela energia virtual.",
            "Fica ligado na energia virtual: menos de {voltas}.",
        ),
    },
    "energy_critical": {
        STYLE_PARTNER: (
            "Box, box! Energia virtual no fim.",
            "Energia virtual no osso! Box nesta volta.",
            "Box nesta volta! Energia virtual acabando.",
            "Energia crítica! Box agora.",
        ),
    },
    "full_course_yellow": {
        STYLE_PARTNER: (
            "Amarela geral. Tira o pé e segura a posição.",
            "Deu amarela geral. Reduz e mantém a posição.",
            "Amarela na pista toda. Alivia e não ultrapassa.",
        ),
    },
    "fcy_pits_closed": {
        STYLE_PARTNER: (
            "Amarela geral, box fechado. Segura na pista.",
            "Box fechado na amarela geral. Não entra agora.",
            "O box tá fechado. Fica na pista e espera abrir.",
        ),
    },
    "fcy_pits_open": {
        STYLE_PARTNER: (
            "Box aberto! Se for parar, a hora é essa.",
            "Abriu o box na amarela geral. Pensa na parada.",
            "O box abriu. Parar agora custa menos tempo.",
        ),
    },
    "fcy_last_lap": {
        STYLE_PARTNER: (
            "Última volta da amarela geral. Prepara a relargada.",
            "A amarela geral sai na próxima. Esquenta esse pneu.",
            "Última volta atrás da amarela. Fica pronto.",
        ),
    },
    "fcy_resume": {
        STYLE_PARTNER: (
            "Verde! Acabou a amarela geral, acelera.",
            "Pista verde de novo. Vamos!",
            "Fim da amarela geral. Senta a bota!",
        ),
    },
    "track_limits": {
        STYLE_PARTNER: (
            "Limites de pista quase dando punição. Fica dentro da linha.",
            "Tá perto da punição por limite de pista. Cuida da linha.",
            "Mais um limite de pista e vem punição. Segura a onda aí.",
        ),
    },
    "penalty_pending": {
        STYLE_PARTNER: (
            "Punição! Confere o que precisa cumprir.",
            "Punição pra você. Vê como cumprir.",
            "Punição na conta! Olha o tipo dela.",
        ),
    },
    "best_lap": {
        STYLE_PARTNER: (
            "Voltaça! Melhor volta sua.",
            "Aí sim, tá voando!",
            "Melhor volta pessoal! Ritmo bonito.",
            "Boa! Baixou o seu melhor tempo.",
        ),
    },
    "incident_warning": {
        STYLE_PARTNER: (
            "Mais um incidente. Segura a onda aí.",
            "Mais um incidente na conta. Carro limpo agora.",
            "Opa, mais um incidente. Vamos com calma.",
        ),
    },
    "incident_near_limit": {
        STYLE_PARTNER: (
            "Incidentes quase no limite! Segura na pista.",
            "Incidentes! Tá perto do limite, cuidado.",
            "Limite de incidentes chegando! Pista limpa agora.",
        ),
    },
    "rain_starting": {
        STYLE_PARTNER: (
            "Começou a garoar. Olho na aderência.",
            "Tá pingando na pista. Cuidado com a aderência.",
            "Garoa chegando. Vai sentindo a aderência.",
        ),
    },
    "track_wet": {
        STYLE_PARTNER: (
            "Pista molhando. Pensa no pneu de chuva.",
            "A pista tá ficando molhada. Vale pensar em pneu de chuva.",
            "Molhou a pista. Avalia o pneu de chuva.",
        ),
    },
    "track_drying": {
        STYLE_PARTNER: (
            "Pista secando. Fica de olho na hora do slick.",
            "Tá secando. Daqui a pouco é hora de slick.",
            "A pista tá secando. Vai pensando no slick.",
        ),
    },
    "rival_ahead_pit": {
        STYLE_PARTNER: (
            "O da frente foi pro box. Pista limpa, senta a bota!",
            "Carro da frente entrou no box. Ar limpo, acelera!",
            "O da frente parou. Aproveita a pista livre!",
        ),
    },
    "rival_behind_pit": {
        STYLE_PARTNER: (
            "O de trás foi pro box.",
            "Carro de trás entrou no box.",
            "O de trás parou no box.",
        ),
    },
    "pit_confirmed": {
        STYLE_PARTNER: (
            "Box configurado.",
            "Fechado, box no jeito.",
            "Box ajustado.",
            "Beleza, box confirmado.",
        ),
    },
    # Abertura da confirmacao de um pedido: "Fechado: 40 litros e quatro pneus."
    "confirm_open": {
        STYLE_SERIOUS: ("Confirmado",),
        STYLE_PARTNER: ("Fechado", "Tá na mão", "Beleza", "Pronto"),
    },
    "pit_cleared": {
        STYLE_PARTNER: (
            "Box limpo, nada marcado.",
            "Limpei os serviços do box.",
            "Pronto, box zerado.",
        ),
    },
    "auto_fuel_set": {
        STYLE_SERIOUS: ("Combustível automático no box: {litros}.",),
        STYLE_PARTNER: (
            "Marquei {litros} pro box.",
            "Box com {litros} de combustível.",
            "Vai entrar {litros} nessa parada.",
        ),
    },
    "auto_fuel_none": {
        STYLE_PARTNER: (
            "Combustível dá até o fim, tirei o abastecimento.",
            "Não precisa abastecer, o tanque fecha a corrida.",
            "Tanque dá até a bandeirada, sem abastecer.",
        ),
    },
    # Retornos ao piloto quando ele fala e nada acontece (chaves `feedback_*` na fila).
    "not_understood": {
        STYLE_SERIOUS: ("Não entendi. Repita, por favor.",),
        STYLE_PARTNER: (
            "Não peguei, repete?",
            "Não entendi, pode repetir?",
            "Cortou aqui, repete?",
        ),
    },
    "wake_ack": {
        STYLE_SERIOUS: ("Pode falar.",),
        STYLE_PARTNER: (
            "Fala, {piloto}.",
            "Na escuta, {piloto}.",
            "Tô ouvindo, {piloto}.",
        ),
    },
    "ptt_no_sim": {
        STYLE_SERIOUS: ("Simulador desconectado. Entre em uma sessão para falar comigo.",),
        STYLE_PARTNER: (
            "Tô sem o simulador. Entra numa sessão que eu te escuto.",
            "Sem simulador por aqui. Abre uma sessão e me chama.",
            "Ainda não vi o simulador. Entra na pista e fala comigo.",
        ),
    },
    "voice_test": {
        STYLE_SERIOUS: ("Teste de voz. Esta é a voz do seu engenheiro.",),
        STYLE_PARTNER: (
            "Teste de voz. É assim que você vai me ouvir na pista.",
            "Testando o rádio. Se você me ouve bem, tá tudo certo.",
            "Teste de som. Essa é a minha voz no seu rádio.",
        ),
    },
    "mic_test_ok": {
        STYLE_SERIOUS: ("Ouvi você com clareza. O rádio está funcionando.",),
        STYLE_PARTNER: (
            "Te ouvi direitinho. Rádio funcionando.",
            "Chegou limpo aqui. O rádio tá pronto.",
            "Ouvi bem a sua voz. Tá tudo certo com o rádio.",
        ),
    },
    "mic_test_empty": {
        STYLE_SERIOUS: ("Não ouvi nada. Confira o microfone e repita o teste.",),
        STYLE_PARTNER: (
            "Não chegou nada aqui. Confere o microfone e repete o teste.",
            "Fiquei sem te ouvir. Dá uma olhada no microfone e testa outra vez.",
            "Nada por aqui. Vê se o microfone tá certo e fala outra vez.",
        ),
    },
    "ai_offline": {
        STYLE_SERIOUS: ("Estou sem IA no momento. Box e combustível continuam funcionando.",),
        STYLE_PARTNER: (
            "Tô sem IA agora, mas box e combustível seguem comigo.",
            "A IA caiu aqui, mas box e combustível continuam na minha mão.",
            "Fiquei sem IA por enquanto. Box e combustível seguem funcionando.",
        ),
    },
    "ai_offline_no_box": {
        STYLE_SERIOUS: ("Estou sem IA no momento. Combustível, pneus e posição eu continuo informando.",),
        STYLE_PARTNER: (
            "Tô sem IA agora, mas combustível, pneus e posição seguem comigo.",
            "A IA caiu aqui, mas combustível, pneus e posição eu continuo te passando.",
            "Fiquei sem IA por enquanto. Combustível, pneus e posição eu te digo.",
        ),
    },
    "abs_heavy": {
        STYLE_PARTNER: (
            "ABS trabalhando muito na freada. Poupa os pneus da frente.",
            "Tá entrando forte no ABS. Alivia um pouco a freada.",
            "Muito ABS nas freadas. Cuida dos dianteiros.",
        ),
    },
    "yellow_flag": {
        STYLE_PARTNER: (
            "Bandeira amarela à frente. Fica esperto.",
            "Amarela à frente. Atenção na pista.",
            "Bandeira amarela. Olho aberto aí na frente.",
        ),
    },
    "blue_flag": {
        STYLE_PARTNER: (
            "Bandeira azul. Vem carro mais rápido.",
            "Azul pra você. Carro mais rápido chegando.",
            "Bandeira azul. Tem carro rápido encostando.",
        ),
    },
    "white_flag": {
        STYLE_PARTNER: (
            "Última volta! Traz esse carro pra casa.",
            "Última volta! Foco até a bandeirada.",
            "Última volta! Capricha que tá acabando.",
        ),
    },
    "black_flag": {
        STYLE_PARTNER: (
            "Bandeira preta! Confere a penalidade.",
            "Bandeira preta pra você! Olha a penalidade.",
            "Bandeira preta! Veja a punição.",
        ),
    },
    "pit_limiter_off": {
        STYLE_PARTNER: (
            "Limitador! Tira o pé!",
            "Limitador desligado! Reduz!",
            "Limitador! Olha a velocidade do box!",
        ),
    },
    "rejoin_hold": {
        STYLE_SERIOUS: ("Aguarde! Tráfego chegando {chegada}. Segure fora da pista.",),
        STYLE_PARTNER: (
            "Aguarde! Tráfego chegando {chegada}.",
            "Segura aí! Vem carro {chegada}.",
            "Espera! Carro chegando {chegada}.",
        ),
    },
    "rejoin_caution": {
        STYLE_SERIOUS: ("Atenção ao retornar, carro chegando {chegada}.",),
        STYLE_PARTNER: (
            "Atenção na volta pra pista, carro chegando {chegada}.",
            "Cuidado ao voltar, vem carro {chegada}.",
            "Volta com atenção, tem carro {chegada}.",
        ),
    },
    "rejoin_clear": {
        STYLE_SERIOUS: ("Pista livre, pode retornar com segurança.",),
        STYLE_PARTNER: (
            "Pista livre, pode voltar.",
            "Limpou, pode voltar pra pista.",
            "Pista livre. Volta tranquilo.",
        ),
    },
    "coach_gain_exit": {
        STYLE_SERIOUS: ("Ótima passagem nessa curva! Ganhou {ganho} segundos saindo a {saida} por hora.",),
        STYLE_PARTNER: (
            "Que curva! Ganhou {ganho} segundos saindo a {saida} por hora.",
            "Mandou bem nessa curva! {ganho} segundos mais rápido, saindo a {saida} por hora.",
            "Aí sim! Ganhou {ganho} segundos nessa curva, saída a {saida} por hora.",
        ),
    },
    "coach_gain": {
        STYLE_SERIOUS: ("Boa passagem nessa curva! {ganho} segundos mais rápido que o seu padrão.",),
        STYLE_PARTNER: (
            "Boa curva! {ganho} segundos melhor que o seu padrão.",
            "Mandou bem! Ganhou {ganho} segundos nessa curva.",
            "Curva redonda! {ganho} segundos abaixo do seu padrão.",
        ),
    },
    "coach_loss_abs": {
        STYLE_SERIOUS: ("Nessa última curva perdeu {perda} segundos, entrou forte no ABS na freada.",),
        STYLE_PARTNER: (
            "Perdeu {perda} segundos nessa curva, pegou muito ABS na freada.",
            "Foram {perda} segundos nessa curva. Entrou forte no ABS.",
            "Nessa curva ficaram {perda} segundos, freada com muito ABS.",
        ),
    },
    "coach_loss_apex": {
        STYLE_SERIOUS: ("Nessa última curva perdeu {perda} segundos no apex, dá para carregar mais velocidade.",),
        STYLE_PARTNER: (
            "Perdeu {perda} segundos no apex, dá pra levar mais velocidade.",
            "Foram {perda} segundos no apex dessa curva. Cabe mais velocidade.",
            "Nessa curva ficaram {perda} segundos no apex, pode carregar mais.",
        ),
    },
    "coach_loss_exit": {
        STYLE_SERIOUS: ("Nessa última curva perdeu {perda} segundos na saída, atrase menos o acelerador.",),
        STYLE_PARTNER: (
            "Perdeu {perda} segundos na saída, pisa mais cedo.",
            "Foram {perda} segundos na saída dessa curva. Acelera antes.",
            "Nessa curva ficaram {perda} segundos na saída, dá pra acelerar mais cedo.",
        ),
    },
    "coach_loss": {
        STYLE_SERIOUS: ("Nessa última curva saiu do seu padrão, perdeu {perda} segundos.",),
        STYLE_PARTNER: (
            "Perdeu {perda} segundos nessa curva, fugiu do seu padrão.",
            "Foram {perda} segundos nessa última curva. Bola pra frente.",
            "Nessa curva ficaram {perda} segundos fora do seu padrão.",
        ),
    },
}


# Estilo "resenha": o mais solto. Brinca com a corrida, nunca com o piloto.
_BANTER_PHRASES: dict[str, tuple[str, ...]] = {
    "confirm_open": ("Tá feito", "Deixa comigo", "Mandei ver", "Tá no esquema"),
    "auto_fuel_set": (
        "Já deixei {litros} no esquema pro box.",
        "Box no jeito: {litros} de gasolina.",
        "Separei {litros} pra essa parada.",
    ),
    "auto_fuel_none": (
        "Tanque sobrando, nem precisa de gasolina.",
        "Dá pra ir até o fim sem abastecer, relaxa.",
        "Sem gasolina nessa parada, o tanque aguenta.",
    ),
    "not_understood": (
        "Deu chiado aqui, manda outra vez?",
        "Passou batido, repete aí?",
        "Não captei, fala outra vez?",
    ),
    "wake_ack": (
        "Diga lá, {piloto}.",
        "Manda ver, {piloto}.",
        "Solta a voz, {piloto}.",
    ),
    "ptt_no_sim": (
        "Cadê o simulador? Entra numa sessão que a gente conversa.",
        "Tô no escuro sem o simulador. Abre uma sessão aí.",
        "Sem simulador, sem rádio. Entra na pista e me chama.",
    ),
    "voice_test": (
        "Alô, alô, testando. Essa é a voz que vai te acompanhar na pista.",
        "Som na caixa! É assim que eu falo no seu rádio.",
        "Um, dois, testando. Se ouviu bem, bora pra pista.",
    ),
    "mic_test_ok": (
        "Chegou redondo aqui! Rádio no jeito.",
        "Ouvi tudinho. Rádio afiado, bora acelerar.",
        "Voz limpa por aqui! O rádio tá tinindo.",
    ),
    "mic_test_empty": (
        "Silêncio total por aqui. Confere o microfone e manda outra vez.",
        "Não chegou nem um pio. Olha o microfone e repete aí.",
        "Rádio mudo desse lado. Ajeita o microfone e fala outra vez.",
    ),
    "ai_offline": (
        "A IA foi dar uma volta, mas box e combustível seguem comigo aqui.",
        "A IA tirou uma folga. Box e combustível eu seguro daqui.",
        "A IA saiu do ar. Box e combustível seguem no esquema.",
    ),
    "ai_offline_no_box": (
        "A IA foi dar uma volta, mas combustível, pneus e posição seguem comigo.",
        "A IA tirou uma folga. Combustível, pneus e posição eu seguro daqui.",
        "A IA saiu do ar. Combustível, pneus e posição eu te conto.",
    ),
    "fuel_low": (
        "Ó o tanque baixando: menos de {voltas}.",
        "Gasolina tá indo embora. Dá pra menos de {voltas}.",
        "Tanque pedindo socorro: menos de {voltas}.",
    ),
    "fuel_critical": (
        "Box, box! Tá no cheiro da gasolina.",
        "Tanque na reserva da reserva! Box agora.",
        "Combustível acabando! Vem pro box já.",
        "Box nesta volta! Secou o tanque.",
    ),
    "energy_low": (
        "Ó a energia virtual baixando: menos de {voltas}.",
        "A energia virtual tá indo embora. Dá pra menos de {voltas}.",
        "Energia virtual pedindo socorro: menos de {voltas}.",
    ),
    "energy_critical": (
        "Box, box! A energia virtual tá secando.",
        "Energia virtual no fiapo! Box agora.",
        "Box já! Acabou a energia virtual.",
    ),
    "full_course_yellow": (
        "Amarela geral! Todo mundo na manha, segura a posição.",
        "Pintou amarela geral. Tira o pé e passeia um pouco.",
        "Amarela pra pista toda. Nada de ultrapassar, hein.",
    ),
    "fcy_pits_closed": (
        "Amarela geral e box trancado. Segura na pista.",
        "O box fechou a porta. Espera abrir.",
        "Box fechado na amarela. Nem pensa em entrar agora.",
    ),
    "fcy_pits_open": (
        "Abriu a porteira do box! Se for parar, é agora.",
        "Box liberado! Parada com desconto na amarela.",
        "O box abriu. Boa hora pra fazer a parada.",
    ),
    "fcy_last_lap": (
        "Última volta da amarela geral. Acorda esses pneus!",
        "A amarela geral tá de saída. Prepara o pé direito.",
        "Falta uma volta de amarela. Já já o bicho pega.",
    ),
    "fcy_resume": (
        "Verde, verde! Pau na máquina!",
        "Acabou o passeio. Pista verde, desce a lenha!",
        "Fim da amarela geral. Agora é pra valer!",
    ),
    "track_limits": (
        "A direção de prova tá de olho na linha. Mais um e vem punição.",
        "Tá pendurado nos limites de pista. Carro dentro da linha, hein.",
        "Limite de pista no talo. Não dá sopa pra punição.",
    ),
    "penalty_pending": (
        "Punição! Dá uma olhada no que pediram.",
        "Punição no seu nome! Confere aí.",
        "Punição chegou! Vê como paga.",
    ),
    "best_lap": (
        "Tá voando baixo! Melhor volta sua.",
        "Que volta foi essa? Melhor tempo seu!",
        "Tá inspirado! Cravou a sua melhor volta.",
        "Pau na máquina! Melhor volta pessoal.",
    ),
    "incident_warning": (
        "Eita, mais um incidente. Respira e segue.",
        "Pintou mais um incidente. Cabeça fria aí.",
        "Mais um incidente no placar. Bora de pista limpa.",
    ),
    "incident_near_limit": (
        "Incidentes no talo! Zero toque agora.",
        "Limite de incidentes na porta! Vai de boa.",
        "Incidentes quase estourando! Pista limpa, hein.",
    ),
    "rain_starting": (
        "Ih, começou a pingar. Olho na aderência.",
        "O céu abriu a torneira. Cuidado com a aderência.",
        "Garoa na área. Vai sentindo o grip com carinho.",
    ),
    "track_wet": (
        "Pista virando sabão. Pensa no pneu de chuva.",
        "Molhou de vez. Pneu de chuva tá pedindo passagem.",
        "Pista ensopando. Bota o pneu de chuva na conta.",
    ),
    "track_drying": (
        "Pista secando. Já já é hora do slick.",
        "A pista tá enxugando. Vai pensando no slick.",
        "Secando a pista. Fica esperto na hora do slick.",
    ),
    "rival_ahead_pit": (
        "O da frente foi pro box. Pista livre, pau na máquina!",
        "Carro da frente parou. Ar limpo, desce a lenha!",
        "O da frente entrou no box. Agora é sentar o pé!",
    ),
    "rival_behind_pit": (
        "O de trás foi tomar um café no box.",
        "O de trás encostou no box. Menos um no retrovisor.",
        "Carro de trás parou no box. Sossego no espelho.",
    ),
    "pit_confirmed": (
        "Box no esquema.",
        "Fechou, box tá na mão.",
        "Box redondinho, pode vir.",
        "Tá na mão, box confirmado.",
    ),
    "pit_cleared": (
        "Box zerado, tudo desmarcado.",
        "Limpei geral no box.",
        "Pronto, box sem nada marcado.",
    ),
    "abs_heavy": (
        "O ABS tá fazendo hora extra. Poupa os pneus da frente.",
        "Tá pendurando no ABS. Alivia a freada um tiquinho.",
        "ABS trabalhando dobrado. Cuida dos dianteiros aí.",
    ),
    "yellow_flag": (
        "Amarela à frente. Fica esperto que tem confusão.",
        "Bandeira amarela. Olho vivo aí na frente.",
        "Deu amarela à frente. Vai com jeito.",
    ),
    "blue_flag": (
        "Bandeira azul. Vem um foguete atrás.",
        "Azul pra você. Tem carro rápido colando.",
        "Bandeira azul. Deixa o apressado passar.",
    ),
    "white_flag": (
        "Última volta! Traz essa belezinha pra casa.",
        "Última volta! Capricha que o churrasco tá perto.",
        "Última volta! Segura tudo até a bandeirada.",
    ),
    "black_flag": (
        "Bandeira preta! Dá uma olhada na punição.",
        "Bandeira preta pra você! Confere a penalidade aí.",
        "Bandeira preta! Vê o que pediram.",
    ),
    "pit_limiter_off": (
        "Limitador! Tira o pé já!",
        "Limitador desligado! Segura esse carro!",
        "Limitador! Olha o radar do box!",
    ),
    "rejoin_hold": (
        "Segura a onda! Vem carro {chegada}.",
        "Espera aí! Carro vindo {chegada}.",
        "Aguarde! Tem carro chegando {chegada}.",
    ),
    "rejoin_caution": (
        "Volta na manha, vem carro {chegada}.",
        "Cuidado na volta, tem carro {chegada}.",
        "Vai com jeito pra pista, carro chegando {chegada}.",
    ),
    "rejoin_clear": (
        "Pista livre, pode voltar pro jogo.",
        "Limpou geral, volta pra pista.",
        "Tá livre. Bora de volta.",
    ),
    "coach_gain_exit": (
        "Que curva linda! Ganhou {ganho} segundos saindo a {saida} por hora.",
        "Passou voando! {ganho} segundos mais rápido, saída a {saida} por hora.",
        "Curva de cinema! Ganhou {ganho} segundos, saindo a {saida} por hora.",
    ),
    "coach_gain": (
        "Curvaça! {ganho} segundos melhor que o seu padrão.",
        "Tá inspirado! Ganhou {ganho} segundos nessa curva.",
        "Que capricho! {ganho} segundos abaixo do seu padrão.",
    ),
    "coach_loss_abs": (
        "Ficaram {perda} segundos nessa curva, o ABS trabalhou demais na freada.",
        "Escaparam {perda} segundos ali. Entrou pendurado no ABS.",
        "Foram {perda} segundos nessa curva, freada com ABS de sobra.",
    ),
    "coach_loss_apex": (
        "Ficaram {perda} segundos no apex, cabe mais velocidade aí.",
        "Escaparam {perda} segundos no apex. Pode levar mais embalo.",
        "Foram {perda} segundos no apex, dá pra entrar mais solto.",
    ),
    "coach_loss_exit": (
        "Ficaram {perda} segundos na saída, pé embaixo mais cedo.",
        "Escaparam {perda} segundos na saída. Acelera antes, sem dó.",
        "Foram {perda} segundos na saída, dá pra pisar mais cedo.",
    ),
    "coach_loss": (
        "Ficaram {perda} segundos nessa curva. Acontece, bola pra frente.",
        "Escaparam {perda} segundos ali, fugiu do seu padrão.",
        "Foram {perda} segundos nessa curva. Na próxima você busca.",
    ),
}
for _key, _versions in _BANTER_PHRASES.items():
    PHRASES[_key][STYLE_BANTER] = _versions


def normalize_style(value: object) -> str:
    """O estilo pedido, ou o de fabrica quando o valor nao e um dos tres."""
    style = str(value or "").strip().lower()
    return style if style in ENGINEER_STYLE_LABELS else DEFAULT_STYLE


_NAME_TOKEN_RE = re.compile(r"[^\W\d_]+(?:[-'][^\W\d_]+)*")


def first_name(full_name: object) -> str:
    """Primeiro nome para a fala; "" quando nao ha nome de gente (vazio, "Car #12", so numeros)."""
    text = str(full_name or "").strip()
    if not text or "#" in text:
        return ""
    token = text.split()[0]
    if not 2 <= len(token) <= 20 or not _NAME_TOKEN_RE.fullmatch(token):
        return ""
    if token.isupper() or token.islower():  # "JEAN-LUC" -> "Jean-Luc"; "McQueen" fica como veio
        return re.sub(r"[^\W\d_]+", lambda part: part.group().capitalize(), token)
    return token


def player_first_name(state: object) -> str:
    """Primeiro nome do carro do jogador na telemetria (classificacao e, na falta, o relativo)."""
    for entries in (getattr(state, "standings", None), getattr(state, "relative", None)):
        for entry in entries or ():
            if getattr(entry, "is_player", False):
                return first_name(getattr(entry, "driver_name", ""))
    return ""


def is_critical_phrase(key: str) -> bool:
    alert = FIXED_ALERTS.get(key)
    return key in CRITICAL_KEYWORDS or (alert is not None and alert.priority == AlertPriority.CRITICAL)


def _lower_first(text: str) -> str:
    """Minuscula no comeco para a frase seguir o nome; sigla ("ABS") fica como esta."""
    first_word = text.split(maxsplit=1)[0] if text.strip() else ""
    if len(first_word) > 1 and first_word.isupper():
        return text
    return text[:1].lower() + text[1:]


def phrase_versions(key: str, style: str = DEFAULT_STYLE) -> tuple[str, ...]:
    """Versoes de uma fala no estilo pedido; sem elas, as do parceiro e, por fim, a do serio."""
    by_style = PHRASES.get(key, {})
    wanted = (STYLE_SERIOUS,) if style == STYLE_SERIOUS else (style, STYLE_PARTNER, STYLE_SERIOUS)
    for candidate in wanted:
        if by_style.get(candidate):
            return by_style[candidate]
    if key in FIXED_ALERTS:
        return (FIXED_ALERTS[key].text,)
    raise KeyError(f"Fala desconhecida: {key}")


class PhraseBook:
    """Sorteia a versao de cada fala sem repetir a ultima que foi marcada como dita.

    Guarda tambem o estilo do engenheiro e o primeiro nome do piloto: e daqui que as frases
    fixas, o prompt da IA e a voz Gemini leem os dois.
    """

    def __init__(self, style: str = DEFAULT_STYLE, rng: random.Random | None = None) -> None:
        self.style = style
        # None: ninguem informou o piloto, e as frases saem sem tratamento. O app informa a cada
        # leitura da telemetria, com "" quando nao ha nome; ai vale "piloto".
        self._driver_name: str | None = None
        # todo nome ja informado: o que vai para arquivo e limpo de todos, nao so do piloto de agora
        self.known_names: set[str] = set()
        self._rng = rng or random.Random()
        self._last: dict[str, str] = {}
        self._named_last = False
        # Girias ligadas a cada aviso: chave -> ((expressao, estilo minimo), ...). Quem preenche e o
        # dicionario (`SlangBook.entries`); este modulo nao o importa.
        self.closers: dict[str, tuple[tuple[str, str], ...]] = {}
        self._last_closer: dict[str, str] = {}

    @property
    def driver_name(self) -> str | None:
        return self._driver_name

    @driver_name.setter
    def driver_name(self, name: str | None) -> None:
        self._driver_name = name
        if name:
            self.known_names.add(name)

    @property
    def driver_call(self) -> str:
        """Como chamar o piloto: o primeiro nome ou "piloto"."""
        return self.driver_name or DRIVER_FALLBACK

    def pick(self, key: str) -> str:
        versions = phrase_versions(key, self.style)
        fresh = [v for v in versions if v != self._last.get(key)]
        return self._rng.choice(fresh or list(versions))

    def mark(self, key: str, version: str, named: bool = False) -> None:
        """A fila aceitou: guarda a versao dita e se ela levou o nome (fala recusada nao conta)."""
        self._last[key] = version
        self._named_last = named

    @contextmanager
    def untouched(self) -> Iterator[None]:
        """O que for sorteado e marcado aqui dentro nao conta como dito (texto de exemplo da Ajuda)."""
        saved = dict(self._last), self._named_last
        try:
            yield
        finally:
            self._last, self._named_last = saved

    def address(self, key: str, text: str, chance: float | None = None) -> str:
        """Poe o nome na frente de parte das falas: nunca no critico, no "serio" ou em duas seguidas.

        So decide; quem entrega a fala avisa em `mark(..., named=)` se ela entrou na fila.
        `chance` troca a de fabrica (`NAME_CHANCE`) para quem tem a sua, como a resposta sem IA.
        """
        if self.driver_name is None or self.style == STYLE_SERIOUS or is_critical_phrase(key):
            return text
        if self._named_last or self._rng.random() >= (NAME_CHANCE if chance is None else chance):
            return text
        call = self.driver_call
        return f"{call[:1].upper()}{call[1:]}, {_lower_first(text)}"

    def closers_for(self, key: str, text: str = "") -> list[str]:
        """As girias ligadas a `key` que cabem no estilo de agora e que `text` ainda nao contem."""
        if self.style == STYLE_SERIOUS or is_critical_phrase(key):
            return []
        said = text.casefold()
        return [
            expression
            for expression, min_style in self.closers.get(key, ())
            if (min_style == STYLE_PARTNER or self.style == STYLE_BANTER)
            and expression.casefold().rstrip("!.") not in said
        ]

    def closing(self, key: str, text: str, chance: float | None = None) -> str:
        """alertas/giria-ligada-ao-aviso: `text`, as vezes fechado com uma giria ligada ao aviso `key`.

        Nunca no critico nem no "serio", nunca a que a frase ja traz e nunca a mesma duas vezes seguidas
        quando ha outra. `chance` 1.0 fecha sempre que houver giria (resposta local de melhor volta).
        """
        options = self.closers_for(key, text)
        if not options or self._rng.random() >= (SLANG_CLOSE_CHANCE if chance is None else chance):
            return text
        fresh = [option for option in options if option != self._last_closer.get(key)]
        chosen = self._rng.choice(fresh or options)
        self._last_closer[key] = chosen
        return f"{text} {chosen}"

    def say(self, key: str, enqueue: Callable[[str], bool], **fields: str) -> str:
        """Sorteia, preenche as lacunas e entrega a `enqueue`; so marca como dita se a fila aceitou."""
        version = self.pick(key)
        plain = version.format(**fields)
        text = self.address(key, plain)
        if enqueue(text):
            self.mark(key, version, named=text != plain)
        return text


PHRASE_BOOK = PhraseBook()


def scrub_driver_name(text: str) -> str:
    """Troca o primeiro nome do piloto por "piloto" no que vai para arquivo (dado pessoal)."""
    # Todos os nomes ja vistos (a fala pode ser gravada depois de a sessao cair) e com a grafia
    # exata: sem isso, piloto "Max" trocaria o `max(a, b)` de um traceback.
    for name in sorted(PHRASE_BOOK.known_names, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", DRIVER_FALLBACK, text)
    return text
