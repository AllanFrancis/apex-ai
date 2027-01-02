from __future__ import annotations

from collections.abc import Callable
import html
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.ai.env_config import GEMINI_STUDIO_URL
from src.diagnostics.crash_reporter import DISCORD_INVITE_URL
from src.telemetry.game import IRACING, LMU, game_name
from src.ui import help_content
from src.ui.desktop.assets import FONT_FAMILY, load_app_fonts
from src.ui.vocabulary import DEMO_MODE_LABEL
from src.updater.integrity import IntegrityStatus, verify_self_integrity
from src.version import __version__, get_resource_path

if TYPE_CHECKING:
    from src.main import RaceEngineerApp

_DOCS_IMG_DIR = get_resource_path("docs", "images")
_BANNER_PADDOCK = get_resource_path("assets", "branding", "banner_paddock47.jpg")
_BANNER_APEX = get_resource_path("assets", "branding", "apex_ai_banner.png")


# interface/ajuda-por-jogo: os trechos que mudam com o jogo; o resto da Ajuda e igual nos dois
_TEXTS: dict[str, dict[str, str]] = {
    IRACING: {
        "lead": "O Apex AI lê a telemetria oficial da SDK do iRacing a 60 Hz e transforma seu segundo monitor em um "
        "Pit Wall completo, projeta overlays transparentes no monitor principal e executa comandos de box, "
        "chat e estratégia sem você precisar tirar a mão do volante.",
        "hud": "Mostra diagnóstico real do carro (reparos, água, óleo, brake bias), pneus, delta ao vivo, "
        "grid BO2 com bandeiras e ±iR, cálculo de combustível, atalhos de 1 clique e transcrição do rádio.",
        "box": "Comandos de box por voz ou clique em 0 ms.",
        "alerts": "combustível, chuva, incidentes, bandeiras, retorno à pista",
        "extras": "Telemetria 60 Hz, Auto-Fuel,",
        "ai_topics": "undercut, ritmo, rivais, clima, SOF, ±iR",
        "offline": "os comandos de box, o chat,",
        "box_title": "1. COMANDOS DE BOX POR VOZ (OU CLIQUE NO PAINEL)",
        "box_demos": "offline_box_exclusive offline_fuel_tires offline_wet_repair",
        "alert_demos": "offline_fuel_low offline_rejoin_hold",
        "standings": "Grid, bandeiras, logos das montadoras e ±iR ao vivo.",
        "relative": "Carros à frente/atrás com cor de volta e SOF.",
        "ai_scope": "estratégia, rivais, clima, curvas, SOF e histórico",
        "row_box": "Comandos de Box e Chat por voz/clique",
        "row_data": "Telemetria 60 Hz, Auto-Fuel, Curvas e OBS",
        "spotter": "que o spotter nativo do iRacing já fala (como Bandeira Azul e Última Volta).",
    },
    LMU: {
        "lead": "O Apex AI lê a telemetria oficial do Le Mans Ultimate e transforma seu segundo monitor em um "
        "Pit Wall completo, projeta overlays transparentes no monitor principal e aconselha combustível, "
        "energia virtual e pneus sem você precisar tirar a mão do volante.",
        "hud": "Mostra dano, água, óleo e balanço de freio, pneus medidos na pista, delta ao vivo, "
        "classificação com bandeiras, combustível, energia virtual e transcrição do rádio.",
        "box": "Conselho de box por voz: litros, energia virtual e pneus.",
        "alerts": "combustível, energia virtual, chuva, punições, bandeiras, retorno à pista",
        "extras": "Telemetria ao vivo,",
        "ai_topics": "undercut, ritmo, rivais, clima, energia virtual",
        "offline": "o conselho de box,",
        "box_title": "1. CONSELHO DE BOX POR VOZ",
        "box_demos": "offline_box_advice offline_energy",
        "alert_demos": "offline_fuel_low offline_energy_low offline_rejoin_hold",
        "standings": "Grid, bandeiras e logos das montadoras ao vivo.",
        "relative": "Carros à frente/atrás com cor de volta.",
        "ai_scope": "estratégia, rivais, clima, curvas e histórico",
        "row_box": "Conselho de Box por voz",
        "row_data": "Telemetria ao vivo, Curvas e OBS",
        "spotter": "que o próprio jogo já fala.",
    },
}


class _ImagePreviewCard(QFrame):
    """Card visual para exibir prints reais do HUD, overlays ou configuracoes com legenda."""

    def __init__(
        self,
        title: str,
        caption: str,
        image_path: Path,
        max_width: int = 680,
        max_height: int = 340,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.image_loaded = False
        self.setObjectName("imgCard")
        self.setStyleSheet(
            "QFrame#imgCard { background: #131922; border: 1px solid #263344; border-radius: 9px; }"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)

        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("color: #eef3f8; font-size: 12px; font-weight: 800; border: none;")
        lay.addWidget(lbl_title)

        img_lbl = QLabel()
        img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        img_lbl.setStyleSheet(
            "background: #0b0f14; border: 1px solid #1f2a38; border-radius: 6px; padding: 4px;"
        )
        pix = QPixmap(str(image_path)) if image_path.is_file() else QPixmap()
        if not pix.isNull():
            scaled = pix.scaled(
                max_width,
                max_height,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            img_lbl.setPixmap(scaled)
            self.image_loaded = True
        else:
            img_lbl.setText(f"[Imagem indisponível: {image_path.name}]")
            img_lbl.setStyleSheet("color: #64748b; padding: 18px; background: #0b0f14; border-radius: 6px;")
        lay.addWidget(img_lbl)

        if caption:
            lbl_cap = QLabel(caption)
            lbl_cap.setWordWrap(True)
            lbl_cap.setStyleSheet("color: #95a4b8; font-size: 11px; border: none;")
            lay.addWidget(lbl_cap)


class HelpGuideDialog(QDialog):
    """Guia visual interativo e sonoro (estilo documentacao) do Apex AI."""

    def __init__(
        self,
        app: RaceEngineerApp,
        on_open_api_settings: Callable[[], None] | None = None,
        on_check_updates: Callable[[], str] | None = None,
        integrity_status: IntegrityStatus | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.app = app
        self._on_open_api_settings = on_open_api_settings
        self._on_check_updates = on_check_updates
        self._integrity_status = integrity_status or verify_self_integrity()
        self._nav_buttons: list[QPushButton] = []
        self._image_cards: list[_ImagePreviewCard] = []
        self._audio_buttons: list[QPushButton] = []
        fam = load_app_fonts()
        ico_path = get_resource_path("assets", "branding", "apex_ai.ico")
        if ico_path.is_file():
            self.setWindowIcon(QIcon(str(ico_path)))

        self.setWindowTitle(f"Ajuda & Manual Interativo — Apex AI v{__version__}")
        self.resize(1060, 750)
        self.setMinimumSize(900, 620)
        self.setStyleSheet(
            f"""
            QDialog {{ background: #0e1319; color: #eef3f8; font-family: '{fam}', '{FONT_FAMILY}', 'Segoe UI'; }}
            QFrame#sidebar {{
                background: #121821; border-right: 1px solid #243040;
            }}
            QFrame#footerBar {{
                background: #121821; border-top: 1px solid #243040;
            }}
            QScrollArea {{ border: none; background: transparent; }}
            QPushButton {{
                background: #1d2734; color: #eef3f8; border: 1px solid #2f3e52;
                border-radius: 6px; padding: 7px 13px; font-size: 11.5px; font-weight: 700;
            }}
            QPushButton:hover {{ background: #273547; border-color: #56c8ff; }}
            QPushButton.audioBtn {{
                background: #153447; color: #7dd3fc; border: 1px solid #2b6a94;
                border-radius: 6px; padding: 5px 11px; font-size: 11px; font-weight: 800;
            }}
            QPushButton.audioBtn:hover {{ background: #1c4761; border-color: #56c8ff; color: #ffffff; }}
            QPushButton.ctaPrimary {{
                background: #13689c; color: #ffffff; border: 1px solid #38bdf8;
                border-radius: 6px; padding: 8px 14px; font-size: 11.5px; font-weight: 800;
            }}
            QPushButton.ctaPrimary:hover {{ background: #197cb8; }}
            QPushButton.ctaAmber {{
                background: #d97706; color: #0e1217; border: none;
                border-radius: 6px; padding: 8px 14px; font-size: 11.5px; font-weight: 800;
            }}
            QPushButton.ctaAmber:hover {{ background: #f59e0b; }}
            QPushButton.ctaGreen {{
                background: #16794b; color: #ffffff; border: 1px solid #2fd675;
                border-radius: 6px; padding: 8px 14px; font-size: 11.5px; font-weight: 800;
            }}
            QPushButton.ctaGreen:hover {{ background: #1d965d; }}
            """
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)

        body_row.addWidget(self._build_sidebar())

        self._pages = QStackedWidget()
        self._pages.setStyleSheet("background: #0e1319;")
        self._fill_pages()
        body_row.addWidget(self._pages, 1)

        outer.addLayout(body_row, 1)
        outer.addWidget(self._build_footer())

        self._select_page(0)
        self.refresh_ai_status()
        self._game_timer = QTimer(self)
        self._game_timer.timeout.connect(self.sync_game)
        self._game_timer.start(1000)
        self.finished.connect(self._game_timer.stop)

    def _fill_pages(self) -> None:
        """Desenha as cinco paginas para o jogo ativo."""
        self._game: str = getattr(self.app, "active_game", IRACING)
        self._game_name = game_name(self._game)
        self._texts = _TEXTS.get(self._game, _TEXTS[IRACING])
        self._image_cards.clear()
        self._audio_buttons.clear()
        for build in (self._build_page_overview, self._build_page_offline, self._build_page_with_ai,
                      self._build_page_voice_obs, self._build_page_quickstart):
            self._pages.addWidget(self._wrap_scroll(build()))

    def sync_game(self) -> None:
        """O jogo trocou com a Ajuda aberta: redesenha, na mesma pagina."""
        if getattr(self.app, "active_game", IRACING) == self._game:
            return
        page = self._pages.currentIndex()
        while self._pages.count():
            old = self._pages.widget(0)
            self._pages.removeWidget(old)
            old.deleteLater()
        self._fill_pages()
        self._select_page(page)

    # ---------- Estrutura geral ----------

    def _build_sidebar(self) -> QFrame:
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(226)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(14, 18, 14, 16)
        lay.setSpacing(6)

        lbl_brand = QLabel(f"APEX AI  v{__version__}")
        lbl_brand.setStyleSheet("color: #56c8ff; font-size: 15px; font-weight: 900; letter-spacing: 1px;")
        lbl_sub = QLabel("Manual Interativo do Piloto")
        lbl_sub.setStyleSheet("color: #8fa0b5; font-size: 11px; font-weight: 600; margin-bottom: 6px;")
        lay.addWidget(lbl_brand)
        lay.addWidget(lbl_sub)

        self._lbl_side_status = QLabel()
        self._lbl_side_status.setWordWrap(True)
        lay.addWidget(self._lbl_side_status)
        lay.addSpacing(8)

        nav_items = (
            ("1. Visão Geral", "O que é e como funciona"),
            ("2. Sem IA (Offline)", "Grátis · 0 ms · Box e Overlays"),
            ("3. Com IA (multi-provedor)", "Estratégia e conversa livre"),
            ("4. Voz, Volante && OBS", "Wake Word, PTT e Live"),
            ("5. Guia Rápido && Discord", "Checklist e Paddock 47"),
        )
        for idx, (title, sub) in enumerate(nav_items):
            btn = QPushButton(f"{title}\n{sub}")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=idx: self._select_page(i))
            self._nav_buttons.append(btn)
            lay.addWidget(btn)

        lay.addStretch()

        if self._on_check_updates is not None:
            self._btn_check_upd = QPushButton("Verificar Atualizações")
            self._btn_check_upd.setCursor(Qt.CursorShape.PointingHandCursor)
            self._btn_check_upd.clicked.connect(self._run_manual_update_check)
            lay.addWidget(self._btn_check_upd)

        ver_ok = self._integrity_status.verified
        tip_card = QFrame()
        tip_card.setStyleSheet(
            f"QFrame {{ background: {'#16202d' if ver_ok else '#301418'}; "
            f"border: 1px solid {'#26364a' if ver_ok else '#b91c1c'}; border-radius: 8px; }}"
        )
        tl = QVBoxLayout(tip_card)
        tl.setContentsMargins(10, 9, 10, 9)
        tl.setSpacing(4)
        t1 = QLabel("INTEGRIDADE & ATALHO" if ver_ok else "ALERTA DE INTEGRIDADE")
        t1.setStyleSheet(
            f"color: {'#4ade80' if ver_ok else '#fca5a5'}; font-size: 9.5px; font-weight: 800; letter-spacing: 0.7px; border: none;"
        )
        t2 = QLabel(f"{self._integrity_status.detail}\nAtalho: F1 abre esta Ajuda.")
        t2.setWordWrap(True)
        t2.setStyleSheet("color: #b7c6d8; font-size: 10px; border: none;")
        tl.addWidget(t1)
        tl.addWidget(t2)
        lay.addWidget(tip_card)
        return side

    def _run_manual_update_check(self) -> None:
        if self._on_check_updates is None:
            return
        self._btn_check_upd.setEnabled(False)
        self._btn_check_upd.setText("Verificando...")
        self._lbl_audio_status.setText("Consultando GitHub Releases oficial...")
        try:
            msg = self._on_check_updates()
            self._lbl_audio_status.setText(msg)
        finally:
            self._btn_check_upd.setEnabled(True)
            self._btn_check_upd.setText("Verificar Atualizações")

    def _build_footer(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("footerBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(16, 10, 16, 10)
        lay.setSpacing(10)

        self._lbl_audio_status = QLabel("🔊 Clique em qualquer botão 'Ouvir' para escutar exemplos reais na voz do engenheiro.")
        self._lbl_audio_status.setStyleSheet("color: #9bb0c7; font-size: 11px; font-weight: 600;")
        lay.addWidget(self._lbl_audio_status, 1)

        self._btn_footer_api = QPushButton("Configurar Chave API")
        self._btn_footer_api.setProperty("class", "ctaAmber")
        self._btn_footer_api.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_footer_api.clicked.connect(self._trigger_api_settings)
        lay.addWidget(self._btn_footer_api)

        btn_close = QPushButton("Fechar")
        btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_close.clicked.connect(self.accept)
        lay.addWidget(btn_close)
        return bar

    @staticmethod
    def _wrap_scroll(content: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        return scroll

    def _select_page(self, index: int) -> None:
        self._pages.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            if i == index:
                btn.setStyleSheet(
                    "QPushButton { background: #14354c; color: #ffffff; border: 1px solid #38bdf8; "
                    "border-radius: 7px; padding: 9px 10px; text-align: left; font-size: 11.5px; font-weight: 800; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background: #161d27; color: #9fb0c4; border: 1px solid #243040; "
                    "border-radius: 7px; padding: 9px 10px; text-align: left; font-size: 11.5px; font-weight: 700; }"
                    "QPushButton:hover { background: #1d2735; color: #eef3f8; border-color: #3d526b; }"
                )

    def refresh_ai_status(self) -> None:
        configured = self.app.strategist.is_configured
        if configured:
            masked = self.app.strategist.get_api_key_masked()
            label = str(self.app.strategist.get_providers_public_state().get("active_provider_label") or "")
            self._lbl_side_status.setText(f"● IA ATIVA{f' · {label}' if label else ''}\nChave {masked}")
            self._lbl_side_status.setStyleSheet(
                "background: #112a1f; color: #4ade80; border: 1px solid #22874f; "
                "border-radius: 7px; padding: 7px 9px; font-size: 10.5px; font-weight: 800;"
            )
            self._btn_footer_api.setText("Gerenciar Chave API")
            self._btn_footer_api.setStyleSheet(
                "background: #1f2936; color: #eef3f8; border: 1px solid #324052; "
                "border-radius: 6px; padding: 8px 14px; font-size: 11.5px; font-weight: 700;"
            )
        else:
            self._lbl_side_status.setText("○ Modo Offline Ativo\nSem chave de IA")
            self._lbl_side_status.setStyleSheet(
                "background: #291e0e; color: #fbbf24; border: 1px solid #b45309; "
                "border-radius: 7px; padding: 7px 9px; font-size: 10.5px; font-weight: 800;"
            )
            self._btn_footer_api.setText("Configurar Chave API")
            self._btn_footer_api.setStyleSheet(
                "background: #d97706; color: #0e1217; border: none; "
                "border-radius: 6px; padding: 8px 14px; font-size: 11.5px; font-weight: 800;"
            )

    def _trigger_api_settings(self) -> None:
        if self._on_open_api_settings is not None:
            self._on_open_api_settings()
            self.refresh_ai_status()

    # ---------- Helpers visuais de documento ----------

    @staticmethod
    def _page_container() -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        w.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(24, 20, 24, 24)
        lay.setSpacing(14)
        return w, lay

    @staticmethod
    def _hero_header(badge: str, badge_color: str, title: str, subtitle: str) -> QFrame:
        box = QFrame()
        box.setStyleSheet(
            "QFrame { background: #141c26; border: 1px solid #263446; border-radius: 10px; }"
        )
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(5)

        b = QLabel(badge)
        b.setStyleSheet(
            f"color: {badge_color}; font-size: 10px; font-weight: 900; letter-spacing: 1px; border: none;"
        )
        t = QLabel(title)
        t.setWordWrap(True)
        t.setStyleSheet("color: #ffffff; font-size: 19px; font-weight: 900; border: none;")
        s = QLabel(subtitle)
        s.setWordWrap(True)
        s.setStyleSheet("color: #b4c2d4; font-size: 12.5px; line-height: 1.4; border: none;")

        lay.addWidget(b)
        lay.addWidget(t)
        lay.addWidget(s)
        return box

    @staticmethod
    def _section_title(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet(
            "color: #56c8ff; font-size: 12px; font-weight: 900; letter-spacing: 0.9px; margin-top: 4px;"
        )
        return lbl

    def _make_example_card(
        self,
        *,
        tag: str,
        tag_bg: str,
        tag_fg: str,
        pilot_says: str,
        engineer_reply: str,
        what_happens: str,
        demo_id: str | None = None,
    ) -> QFrame:
        card = QFrame()
        card.setStyleSheet(
            "QFrame { background: #141b24; border: 1px solid #253243; border-radius: 9px; }"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 11, 14, 11)
        lay.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)
        badge = QLabel(tag)
        badge.setStyleSheet(
            f"background: {tag_bg}; color: {tag_fg}; border-radius: 4px; "
            "padding: 2px 8px; font-size: 10px; font-weight: 800; border: none;"
        )
        top.addWidget(badge)
        top.addStretch()

        if engineer_reply:
            btn = QPushButton("🔊 Ouvir exemplo")
            btn.setProperty("class", "audioBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(
                lambda _=False, txt=engineer_reply, did=demo_id, b=btn: self.play_audio_sample(
                    txt, demo_id=did, button=b
                )
            )
            self._audio_buttons.append(btn)
            top.addWidget(btn)
        lay.addLayout(top)

        if pilot_says:
            lbl_p = QLabel(f"🎙️ Você fala:  \"{pilot_says}\"")
            lbl_p.setWordWrap(True)
            lbl_p.setStyleSheet("color: #eef3f8; font-size: 12.5px; font-weight: 800; border: none;")
            lay.addWidget(lbl_p)

        lbl_e = QLabel(f"📻 Engenheiro {'responde' if pilot_says else 'fala'}:  \"{engineer_reply}\"")
        lbl_e.setWordWrap(True)
        lbl_e.setStyleSheet("color: #7dd3fc; font-size: 12px; font-weight: 600; border: none;")
        lay.addWidget(lbl_e)

        if what_happens:
            lbl_w = QLabel(f"→ {what_happens}")
            lbl_w.setWordWrap(True)
            lbl_w.setStyleSheet("color: #95a4b8; font-size: 11px; border: none;")
            lay.addWidget(lbl_w)

        return card

    def _demo_card(self, demo: help_content.HelpDemo, tag_bg: str, tag_fg: str) -> QFrame:
        """interface/ajuda-antiga-mesma-fonte: o cartao da demonstracao, com a fala real no estilo de agora."""
        is_ai = demo.kind == help_content.KIND_AI
        effect = help_content.demo_effect(demo)
        return self._make_example_card(
            tag=demo.title.upper(),
            tag_bg=tag_bg,
            tag_fg=tag_fg,
            pilot_says=demo.example.say if demo.example is not None else demo.ai_say,
            engineer_reply=help_content.demo_text(demo),
            what_happens=f"{effect} {help_content.AI_EXAMPLE_NOTE}" if is_ai else effect,
            demo_id=demo.id,
        )

    def _group_box(self, group: help_content.HelpGroup) -> QFrame:
        """Os comandos de um grupo da Ajuda, como a tela nova os lista: a frase e o que ela faz."""
        lines = [f"<b>{html.escape(group.title.upper())}</b>"]
        lines += [f"• <b>“{html.escape(ex.say)}”</b>: {html.escape(ex.does)}" for ex in group.examples]
        if group.note:
            lines.append(html.escape(group.note))
        return self._info_box("<br>".join(lines))

    def play_audio_sample(
        self,
        text: str,
        *,
        demo_id: str | None = None,
        button: QPushButton | None = None,
    ) -> bool:
        """Toca a frase do exemplo na voz ativa, pela fila do radio, fora do feed e do contexto da IA."""
        try:
            played = self.app.speak_help_demo(text, demo_id or "avulso")
        except Exception as exc:
            self._lbl_audio_status.setText(f"⚠ Não foi possível reproduzir o exemplo: {exc}")
            return False
        if not played:
            self._lbl_audio_status.setText(
                "⚠ Não toquei o exemplo: a voz está ocupada com ele ou não está configurada. "
                "Espere terminar ou confira a voz em Configurações."
            )
            return False

        short = text if len(text) <= 88 else text[:85] + "..."
        self._lbl_audio_status.setText(f"🔊 Tocando no rádio: \"{short}\"")
        if button is not None:
            orig = button.text()
            button.setText("🔊 Tocando...")
            restore = QTimer(button)  # morre com o botao, se o jogo trocar antes
            restore.setSingleShot(True)
            restore.timeout.connect(lambda b=button, t=orig: b.setText(t))
            restore.start(2200)
        return True

    # ---------- Página 1: Visão Geral ----------

    def _build_page_overview(self) -> QWidget:
        page, lay = self._page_container()
        facts = help_content.help_facts()

        lay.addWidget(
            self._hero_header(
                "DOCUMENTAÇÃO INTERATIVA · APEX AI",
                "#56c8ff",
                f"Seu Engenheiro de Corrida nativo para {self._game_name}",
                self._texts["lead"],
            )
        )
        notes = help_content.game_notes(self._game)
        if notes:
            lay.addWidget(self._info_box("<br>".join(f"• {html.escape(note)}" for note in notes)))

        # Teste de som imediato
        sound_bar = QFrame()
        sound_bar.setStyleSheet(
            "QFrame { background: #132533; border: 1px solid #24577a; border-radius: 9px; }"
        )
        sb_lay = QHBoxLayout(sound_bar)
        sb_lay.setContentsMargins(14, 10, 14, 10)
        sb_lay.setSpacing(12)
        sb_txt = QLabel(
            "🎧 Teste o som do rádio agora: escute como o engenheiro fala com você durante a corrida."
        )
        sb_txt.setWordWrap(True)
        sb_txt.setStyleSheet("color: #d7ecf9; font-size: 12px; font-weight: 700; border: none;")
        sb_lay.addWidget(sb_txt, 1)

        intro_text = help_content.demo_text(next(d for d in help_content.help_demos(self._game) if d.id == "intro"))
        btn_intro = QPushButton("🔊 Ouvir o teste do rádio")
        btn_intro.setProperty("class", "ctaPrimary")
        btn_intro.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_intro.clicked.connect(lambda: self.play_audio_sample(intro_text, demo_id="intro", button=btn_intro))
        self._audio_buttons.append(btn_intro)
        sb_lay.addWidget(btn_intro)
        lay.addWidget(sound_bar)

        # Print principal do Pit Wall
        hud_card = _ImagePreviewCard(
            "Painel de Pit Wall (Monitor 2)",
            self._texts["hud"],
            _DOCS_IMG_DIR / "pitwall_hud.png",
            max_width=660,
            max_height=340,
        )
        self._image_cards.append(hud_card)
        lay.addWidget(hud_card)

        # Resumo visual dos 2 modos
        lay.addWidget(self._section_title("DOIS MODOS DE USO — VOCÊ ESCOLHE"))
        cmp_row = QHBoxLayout()
        cmp_row.setSpacing(12)

        off_card = QFrame()
        off_card.setStyleSheet(
            "QFrame { background: #141c24; border: 1px solid #2a5f42; border-radius: 9px; }"
        )
        ol = QVBoxLayout(off_card)
        ol.setContentsMargins(14, 12, 14, 12)
        ol.setSpacing(5)
        ol.addWidget(self._badge_lbl("SEM IA · MODO OFFLINE (100% GRÁTIS)", "#4ade80"))
        ol.addWidget(
            self._body_lbl(
                "• Funciona assim que você abre o programa (sem precisar criar conta nem chave API).\n"
                f"• {self._texts['box']}\n"
                "• Liga, desliga, trava e destrava overlays por voz.\n"
                f"• Alertas automáticos ({self._texts['alerts']}).\n"
                f"• {self._texts['extras']} {len(facts['overlays'])} overlays "
                f"({help_content.join_names(facts['overlays'])}), modo bandeja e OBS Studio."
            )
        )
        btn_go_off = QPushButton("Ver exemplos Sem IA →")
        btn_go_off.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_go_off.clicked.connect(lambda: self._select_page(1))
        ol.addWidget(btn_go_off)
        cmp_row.addWidget(off_card, 1)

        ai_card = QFrame()
        ai_card.setStyleSheet(
            "QFrame { background: #141b26; border: 1px solid #2b6a94; border-radius: 9px; }"
        )
        al = QVBoxLayout(ai_card)
        al.setContentsMargins(14, 12, 14, 12)
        al.setSpacing(5)
        al.addWidget(self._badge_lbl("COM IA · MULTI-PROVEDOR (CONVERSA LIVRE)", "#56c8ff"))
        al.addWidget(
            self._body_lbl(
                f"• Aceita {help_content.join_names(facts['providers'])}; nesta interface antiga as "
                "Configurações guardam a chave do Google Gemini, e os outros são cadastrados na interface nova.\n"
                f"• Pergunte qualquer coisa em português natural ({self._texts['ai_topics']}).\n"
                "• Memória das últimas falas: entende perguntas curtas de continuação.\n"
                "• Analisa suas curvas e compara seu ritmo online oficial vs treino offline.\n"
                "• Responde com os números da telemetria da sua corrida."
            )
        )
        btn_go_ai = QPushButton("Ver exemplos Com IA →")
        btn_go_ai.setProperty("class", "ctaPrimary")
        btn_go_ai.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_go_ai.clicked.connect(lambda: self._select_page(2))
        al.addWidget(btn_go_ai)
        cmp_row.addWidget(ai_card, 1)
        lay.addLayout(cmp_row)

        lay.addStretch()
        return page

    # ---------- Página 2: Sem IA (Modo Offline) ----------

    def _build_page_offline(self) -> QWidget:
        page, lay = self._page_container()
        demos = {d.id: d for d in help_content.help_demos(self._game)}

        lay.addWidget(
            self._hero_header(
                "MODO OFFLINE · SEM CHAVE DE API",
                "#4ade80",
                "O que você já pode fazer SEM IA (100% grátis)",
                f"Mesmo sem nenhuma chave de IA, o Apex AI executa no próprio PC {self._texts['offline']} "
                "o controle de overlays, os alertas automáticos e o aviso de retorno à pista.",
            )
        )

        lay.addWidget(self._section_title(self._texts["box_title"]))
        for demo_id in self._texts["box_demos"].split():
            lay.addWidget(self._demo_card(demos[demo_id], "#143322", "#4ade80"))

        lay.addWidget(self._section_title("2. OVERLAYS TRANSPARENTES NO MONITOR 1 (CONTROLE POR VOZ)"))
        ov_grid = QGridLayout()
        ov_grid.setSpacing(10)
        ov_specs = (
            ("Classificação", self._texts["standings"], "overlay_standings.png"),
            ("Relativo", self._texts["relative"], "overlay_relative.png"),
            ("Pedais e Volante", "Gráfico ao vivo de acelerador, freio, ABS e volante.", "overlay_inputs.png"),
            ("Spotter e Retorno", "Sinaliza lado ocupado e tempo para voltar à pista.", "overlay_rejoin.png"),
        )
        for idx, (title, cap, fname) in enumerate(ov_specs):
            card = _ImagePreviewCard(title, cap, _DOCS_IMG_DIR / fname, max_width=305, max_height=150)
            self._image_cards.append(card)
            ov_grid.addWidget(card, idx // 2, idx % 2)
        lay.addLayout(ov_grid)
        lay.addWidget(self._demo_card(demos["offline_overlay_hide"], "#142b3d", "#7dd3fc"))

        lay.addWidget(self._section_title("3. ALERTAS AUTOMÁTICOS E RETORNO À PISTA (COM ÁUDIO)"))
        for demo_id in self._texts["alert_demos"].split():
            colors = ("#3d171c", "#fca5a5") if demo_id == "offline_rejoin_hold" else ("#3b2610", "#fbbf24")
            lay.addWidget(self._demo_card(demos[demo_id], *colors))

        # interface/ajuda-antiga-mesma-fonte: os mesmos grupos de comandos da tela nova
        lay.addWidget(self._section_title("4. TODOS OS COMANDOS QUE FUNCIONAM SEM IA"))
        for group in help_content.help_groups(self._game):
            if any(ex.route != help_content.ROUTE_AI for ex in group.examples):
                lay.addWidget(self._group_box(group))

        lay.addStretch()
        return page

    # ---------- Página 3: Com IA ----------

    def _build_page_with_ai(self) -> QWidget:
        page, lay = self._page_container()
        facts = help_content.help_facts()

        lay.addWidget(
            self._hero_header(
                "MODO COM IA · MULTI-PROVEDOR · CONVERSA LIVRE",
                "#56c8ff",
                "O que você desbloqueia COM A IA",
                f"O Apex AI aceita {help_content.join_names(facts['providers'])}, com plano gratuito em "
                f"{help_content.join_names(facts['free_providers'])}. Com uma chave cadastrada ele passa a entender "
                f"perguntas abertas sobre {self._texts['ai_scope']}, respondendo com os "
                "dados da telemetria.",
            )
        )

        # Barra de acao direta para configurar chave API
        cta_box = QFrame()
        cta_box.setStyleSheet(
            "QFrame { background: #142230; border: 1px solid #2b6a94; border-radius: 9px; }"
        )
        cl = QVBoxLayout(cta_box)
        cl.setContentsMargins(14, 11, 14, 11)
        cl.setSpacing(8)
        cl.addWidget(
            self._body_lbl(
                "<b>Ativação em 30 segundos (sem editar .env):</b> nesta interface antiga as Configurações guardam "
                "a chave do Google Gemini: abra o Google AI Studio, copie sua chave gratuita e cole. Os outros "
                "provedores são cadastrados na interface nova."
            )
        )
        cta_btns = QHBoxLayout()
        cta_btns.setSpacing(8)
        btn_cfg_api = QPushButton("Colar Chave API agora")
        btn_cfg_api.setProperty("class", "ctaPrimary")
        btn_cfg_api.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_cfg_api.clicked.connect(self._trigger_api_settings)
        cta_btns.addWidget(btn_cfg_api)

        btn_studio = QPushButton("Abrir Google AI Studio (Chave Grátis)")
        btn_studio.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_studio.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(GEMINI_STUDIO_URL)))
        cta_btns.addWidget(btn_studio)
        cta_btns.addStretch()
        cl.addLayout(cta_btns)
        lay.addWidget(cta_box)

        lay.addWidget(self._section_title("EXEMPLOS COM A IA (CLIQUE EM 'OUVIR' PARA TESTAR)"))
        ai_colors = (("#15324a", "#7dd3fc"), ("#143322", "#4ade80"), ("#1f2547", "#c4b5fd"), ("#362612", "#fcd34d"))
        ai_demos = [d for d in help_content.help_demos(self._game) if d.category == "ai"]
        for idx, demo in enumerate(ai_demos):
            lay.addWidget(self._demo_card(demo, *ai_colors[idx % len(ai_colors)]))
        for group in help_content.help_groups(self._game):
            if all(ex.route == help_content.ROUTE_AI for ex in group.examples):
                lay.addWidget(self._group_box(group))

        # Tabela comparativa direta
        lay.addWidget(self._section_title("RESUMO RÁPIDO: SEM IA vs COM IA"))
        tbl = QFrame()
        tbl.setStyleSheet("QFrame { background: #131922; border: 1px solid #263344; border-radius: 9px; }")
        gl = QGridLayout(tbl)
        gl.setContentsMargins(14, 12, 14, 12)
        gl.setHorizontalSpacing(14)
        gl.setVerticalSpacing(8)
        headers = ("Recurso", "Sem IA (Offline)", "Com IA")
        for col, h in enumerate(headers):
            hl = QLabel(h)
            hl.setStyleSheet("color: #56c8ff; font-size: 11px; font-weight: 900; border: none;")
            gl.addWidget(hl, 0, col)

        rows = (
            (self._texts["row_box"], "✅ Sim (0 ms)", "✅ Sim (0 ms)"),
            ("Overlays transparentes + controle por voz", "✅ Sim (0 ms)", "✅ Sim (0 ms)"),
            ("Alertas automáticos + retorno à pista por voz", "✅ Sim", "✅ Sim"),
            (self._texts["row_data"], "✅ Sim", "✅ Sim"),
            ("Perguntas livres de estratégia e ritmo", "⚡ Respostas locais básicas", "✅ Análise completa"),
            ("Memória de conversa contínua no rádio", "⚡ Limitada", "✅ Últimas 6 falas"),
            ("Pós-corrida: Minhas Corridas & Debriefing", "📊 Gráficos + resumo local", "✅ Debriefing IA + voz"),
        )
        for r_idx, (feat, c_off, c_ai) in enumerate(rows, start=1):
            l0 = QLabel(feat)
            l0.setStyleSheet("color: #dce6f2; font-size: 11.5px; font-weight: 700; border: none;")
            l1 = QLabel(c_off)
            l1.setStyleSheet("color: #9bb0c7; font-size: 11px; border: none;")
            l2 = QLabel(c_ai)
            l2.setStyleSheet("color: #4ade80; font-size: 11px; font-weight: 700; border: none;")
            gl.addWidget(l0, r_idx, 0)
            gl.addWidget(l1, r_idx, 1)
            gl.addWidget(l2, r_idx, 2)
        lay.addWidget(tbl)

        lay.addStretch()
        return page

    # ---------- Página 4: Voz, Volante (PTT) & OBS ----------

    def _build_page_voice_obs(self) -> QWidget:
        page, lay = self._page_container()
        fuel_question = html.escape(help_content.FIRST_QUESTION.say)

        lay.addWidget(
            self._hero_header(
                "VOZ, VOLANTE & TRANSMISSÃO",
                "#56c8ff",
                "Push-to-Talk no Volante, Wake Word e OBS Studio",
                "Configure do jeito mais confortável para o seu cockpit: chame o engenheiro por voz ou mapeie "
                "um botão (ou combinação como RSB + A) direto no volante.",
            )
        )

        ptt_card = _ImagePreviewCard(
            "Configurações de Voz & Push-to-Talk (botão único ou combo)",
            "Em Config → Voz & Push-to-Talk você escolhe entre Wake Word ('Apex' / 'Engenheiro'), "
            "Push-to-Talk (segurar botão no volante/teclado para falar) ou Híbrido (os dois juntos).",
            _DOCS_IMG_DIR / "settings_ptt.png",
            max_width=520,
            max_height=340,
        )
        self._image_cards.append(ptt_card)
        lay.addWidget(ptt_card)

        lay.addWidget(self._section_title("DICAS DE MICROFONE PARA ZERO FALHA NA PISTA"))
        lay.addWidget(
            self._info_box(
                "• <b>Push-to-Talk (Recomendado em corrida):</b> clique em <i>Gravar Botão / Combo</i> nas Configurações e "
                "aperte 1 ou mais botões no volante (ex: RSB + A). É instantâneo, não depende de silêncio e ignora barulho de motor.\n"
                f"• <b>Wake Word ('Apex' ou 'Engenheiro'):</b> fale tudo numa frase só (ex: <i>'Apex, {fuel_question}'</i>). "
                "Para interromper o engenheiro, diga 'Apex' por cima da fala ou aperte o Push-to-Talk.\n"
                f"• <b>Apenas quando conectado:</b> com o {self._game_name} fechado, microfone e IA ficam em standby automático para não gastar tokens."
            )
        )

        lay.addWidget(self._section_title("OBS STUDIO — OVERLAYS TRANSPARENTES SOBRE CAPTURA DE JOGO"))
        lay.addWidget(
            self._info_box(
                "A Captura de Jogo do OBS não enxerga janelas flutuantes do Windows. Por isso o Apex AI já traz um "
                "servidor local pronto para OBS:\n"
                "1. Abra <b>Config → OBS Studio</b> e ative o <b>Modo Preview no OBS</b> para posicionar com o jogo fechado.\n"
                "2. No OBS, clique em <b>+ → Navegador</b>, marque <b>Arquivo local</b> e cole o caminho copiado (pasta <code>obs/</code>).\n"
                "3. Use a Largura × Altura indicadas ao lado de cada overlay. Os overlays aparecem e somem sozinhos ao abrir/fechar o Apex AI, sem nunca precisar atualizar o cache!"
            )
        )

        lay.addStretch()
        return page

    # ---------- Página 5: Guia Rápido & Comunidade ----------

    def _build_page_quickstart(self) -> QWidget:
        page, lay = self._page_container()

        lay.addWidget(
            self._hero_header(
                "CHECKLIST ANTES DE IR PARA A PISTA",
                "#4ade80",
                "3 passos para correr sem dor de cabeça",
                "Siga este checklist rápido na primeira vez que configurar seu simulador com o Apex AI.",
            )
        )

        lay.addWidget(
            self._info_box(
                f"<b>Passo 1 — Vídeo do {self._game_name}:</b> nas opções gráficas do {self._game_name}, use modo <b>Windowed / Borderless</b> "
                "(sem bordas) para que os overlays transparentes do Monitor 1 flutuem por cima do jogo.\n\n"
                "<b>Passo 2 — Evite vozes duplicadas:</b> em <b>Config → Alertas Automáticos</b>, deixe desligados os avisos "
                f"{self._texts['spotter']}\n\n"
                "<b>Passo 3 — Teste sem entrar na corrida:</b> use o atalho <code>abrir_engenheiro_mock.bat</code> para "
                f"testar voz, botões, overlays e alertas no {DEMO_MODE_LABEL} antes de entrar numa corrida oficial!"
            )
        )

        lay.addWidget(self._section_title("COMUNIDADE OFICIAL — PADDOCK 47"))
        paddock_card = _ImagePreviewCard(
            "Paddock 47 — Comunidade Brasileira de Simulação e Corridas",
            "Tire dúvidas, mande sugestões de novas features, acompanhe atualizações do Apex AI e corra com a galera "
            "no Discord oficial do Paddock 47!",
            _BANNER_PADDOCK,
            max_width=640,
            max_height=260,
        )
        self._image_cards.append(paddock_card)
        lay.addWidget(paddock_card)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_discord = QPushButton("Entrar no Discord do Paddock 47")
        btn_discord.setProperty("class", "ctaGreen")
        btn_discord.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_discord.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DISCORD_INVITE_URL)))
        btn_row.addWidget(btn_discord)
        btn_row.addStretch()
        lay.addLayout(btn_row)

        lay.addStretch()
        return page

    @staticmethod
    def _badge_lbl(text: str, color: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: 900; letter-spacing: 0.6px; border: none;")
        return lbl

    @staticmethod
    def _body_lbl(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color: #cbd5e1; font-size: 11.5px; line-height: 1.45; border: none;")
        return lbl

    @staticmethod
    def _info_box(html_text: str) -> QFrame:
        box = QFrame()
        box.setStyleSheet("QFrame { background: #141b24; border: 1px solid #263344; border-radius: 9px; }")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(14, 12, 14, 12)
        lbl = QLabel(html_text)
        lbl.setWordWrap(True)
        lbl.setTextFormat(Qt.TextFormat.RichText)
        lbl.setStyleSheet("color: #cfdbe8; font-size: 12px; line-height: 1.45; border: none;")
        lay.addWidget(lbl)
        return box
