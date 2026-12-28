from __future__ import annotations

from unittest.mock import patch

from src.input.ptt import (
    PttInput,
    PushToTalkMonitor,
    capture_next_ptt_binding,
    format_ptt_binding,
    list_ptt_controllers,
    parse_ptt_binding,
    parse_ptt_combo,
)


def test_parse_and_format_single_ptt_bindings() -> None:
    assert parse_ptt_binding("joy:0:btn:5") == ("joy", 0, 5)
    assert format_ptt_binding("joy:0:btn:5") == "Volante #1 · Botão 5"

    assert parse_ptt_combo("joy:0:pov:up") == (PttInput("joy_pov", 0, "up"),)
    assert format_ptt_binding("joy:0:pov:up") == "Volante #1 · D-Pad ↑"

    assert parse_ptt_binding("key:v") == ("key", "v", 0)
    assert format_ptt_binding("key:v") == "Tecla V"

    assert parse_ptt_binding("key:alt_r") == ("key", "alt_r", 0)
    assert format_ptt_binding("key:alt_r") == "Tecla ALT R"

    assert parse_ptt_binding(None) == ("none", "", 0)
    assert format_ptt_binding(None) == "Nenhum botão configurado"
    assert parse_ptt_binding("joy:0:btn:99") == ("none", "", 0)


def test_parse_and_format_combo_ptt_bindings() -> None:
    combo = parse_ptt_combo("joy:0:btn:11+joy:0:btn:1")
    assert combo == (PttInput("joy_btn", 0, 11), PttInput("joy_btn", 0, 1))
    assert parse_ptt_binding("joy:0:btn:11+joy:0:btn:1") == ("combo", "joy:0:btn:11+joy:0:btn:1", 2)
    assert format_ptt_binding("joy:0:btn:11+joy:0:btn:1") == "Volante #1 · Botão 11 + Botão 1"

    assert format_ptt_binding("joy:0:btn:11+joy:0:btn:1+joy:0:pov:up") == "Volante #1 · Botão 11 + Botão 1 + D-Pad ↑"
    assert format_ptt_binding("key:ctrl_l+key:space") == "Teclas CTRL L + SPACE"
    assert format_ptt_binding("joy:0:btn:11+key:v") == "Volante #1 B11 + Tecla V"

    # Qualquer token invalido invalida o combo inteiro
    assert parse_ptt_combo("joy:0:btn:11+joy:0:btn:99") == ()


def test_ptt_monitor_combo_requires_all_buttons() -> None:
    events: list[str] = []
    mon = PushToTalkMonitor(
        binding="joy:0:btn:11+joy:0:btn:1",
        on_press=lambda: events.append("down"),
        on_release=lambda: events.append("up"),
    )
    rsb = PttInput("joy_btn", 0, 11)
    btn_a = PttInput("joy_btn", 0, 1)
    mon._required = frozenset((rsb, btn_a))

    # Segurar so RSB nao dispara
    mon._set_input_state(rsb, True)
    assert events == []
    assert not mon.is_held

    # Segurar so A nao dispara
    mon._set_input_state(rsb, False)
    mon._set_input_state(btn_a, True)
    assert events == []

    # Segurar RSB + A dispara down uma unica vez
    mon._set_input_state(rsb, True)
    mon._set_input_state(btn_a, True)
    assert events == ["down"]
    assert mon.is_held

    # Soltar A encerra o PTT (envia fala) mesmo se RSB continuar segurado
    mon._set_input_state(btn_a, False)
    assert events == ["down", "up"]
    assert not mon.is_held

    # Pressionar A novamente com RSB segurado reativa o PTT
    mon._set_input_state(btn_a, True)
    assert events == ["down", "up", "down"]

    # Soltar os dois dispara up uma unica vez
    mon._apply_batch_states(((rsb, False), (btn_a, False)))
    assert events == ["down", "up", "down", "up"]


def test_capture_combo_sequence_wheel() -> None:
    class _FakeWinMM:
        @staticmethod
        def joyGetNumDevs() -> int:
            return 1

    # Sequencia simulando usuario segurando RSB (btn 11), depois A (btn 1), depois soltando ambos.
    bit_rsb = 1 << 10
    bit_a = 1 << 0
    frames = iter(
        [
            (0, None),  # baseline
            (0, None),
            (bit_rsb, None),  # aperta RSB
            (bit_rsb, None),
            (bit_rsb | bit_a, None),  # aperta A junto com RSB
            (bit_rsb | bit_a, None),
            (bit_rsb, None),  # solta A
            (0, None),  # solta RSB -> confirma combo
        ]
    )
    progress: list[str] = []

    def _fake_read(_winmm, _jid: int):
        return next(frames, (0, None))

    with (
        patch("src.input.ptt._get_winmm", return_value=_FakeWinMM()),
        patch("src.input.ptt._read_joy_state", side_effect=_fake_read),
        patch("src.input.ptt.pynput_kb", None),
    ):
        captured = capture_next_ptt_binding(timeout_sec=3.0, on_progress=progress.append)

    assert captured == "joy:0:btn:11+joy:0:btn:1"
    assert progress == ["joy:0:btn:11", "joy:0:btn:11+joy:0:btn:1"]


def test_parse_and_format_xinput_and_hid_bindings() -> None:
    assert parse_ptt_combo("xinput:0:btn:rsb+xinput:0:btn:a") == (
        PttInput("xinput_btn", 0, "rsb"),
        PttInput("xinput_btn", 0, "a"),
    )
    assert format_ptt_binding("xinput:0:btn:rsb+xinput:0:btn:a") == "Volante Xbox #1 · RSB + A"
    assert format_ptt_binding("xinput:1:btn:lb") == "Volante Xbox #2 · LB"
    assert parse_ptt_combo("xinput:4:btn:a") == ()

    assert parse_ptt_combo("hid:046d:c262:btn:11+hid:046d:c262:btn:1") == (
        PttInput("hid_btn", "046d:c262", 11),
        PttInput("hid_btn", "046d:c262", 1),
    )
    assert format_ptt_binding("hid:046d:c262:btn:11+hid:046d:c262:btn:1") == "Volante Logitech · Botão 11 + Botão 1"
    assert format_ptt_binding("hid:346e:0002:btn:48") == "Volante Moza · Botão 48"
    assert parse_ptt_combo("hid:346e:0002:btn:129") == ()
    assert parse_ptt_combo("hid:zzzz:0002:btn:1") == ()


def test_capture_xinput_dedupes_against_hid() -> None:
    class _FakeHid:
        def __init__(self, on_change=None) -> None:
            self._on_change = on_change
            self._seq = iter(
                [
                    {},
                    {"046d:c262": frozenset({11})},
                    {"046d:c262": frozenset({11, 1})},
                    {"046d:c262": frozenset()},
                ]
            )

        def start(self) -> bool:
            return True

        def stop(self) -> None:
            return None

        def get_all_pressed(self):
            return next(self._seq, {})

    xi_seq = iter([0, 0x0080, 0x0080 | 0x1000, 0])

    with (
        patch("src.input.ptt._get_winmm", return_value=None),
        patch("src.input.ptt._get_xinput", return_value=object()),
        patch("src.input.ptt._read_xinput_state", side_effect=lambda _xi, slot: next(xi_seq, 0) if slot == 0 else None),
        patch("src.input.ptt._RawHidReader", _FakeHid),
        patch("src.input.ptt.pynput_kb", None),
    ):
        captured = capture_next_ptt_binding(timeout_sec=3.0)

    assert captured == "xinput:0:btn:rsb+xinput:0:btn:a"


def test_capture_hid_only_high_button_number() -> None:
    class _FakeHidOnly:
        def __init__(self, on_change=None) -> None:
            self._seq = iter(
                [
                    {},
                    {"346e:0002": frozenset({48})},
                    {"346e:0002": frozenset({48, 52})},
                    {"346e:0002": frozenset()},
                ]
            )

        def start(self) -> bool:
            return True

        def stop(self) -> None:
            return None

        def get_all_pressed(self):
            return next(self._seq, {})

    with (
        patch("src.input.ptt._get_winmm", return_value=None),
        patch("src.input.ptt._get_xinput", return_value=None),
        patch("src.input.ptt._RawHidReader", _FakeHidOnly),
        patch("src.input.ptt.pynput_kb", None),
    ):
        captured = capture_next_ptt_binding(timeout_sec=3.0)

    assert captured == "hid:346e:0002:btn:48+hid:346e:0002:btn:52"


def test_ptt_monitor_xinput_and_hid_combos() -> None:
    import time

    events: list[str] = []
    xi_state = {"mask": 0}
    mon = PushToTalkMonitor(
        binding="xinput:0:btn:rsb+xinput:0:btn:a",
        on_press=lambda: events.append("down"),
        on_release=lambda: events.append("up"),
    )
    with (
        patch("src.input.ptt._get_xinput", return_value=object()),
        patch("src.input.ptt._read_xinput_state", side_effect=lambda _xi, slot: xi_state["mask"] if slot == 0 else None),
    ):
        assert mon.start() is True
        xi_state["mask"] = 0x0080
        time.sleep(0.05)
        assert events == []
        xi_state["mask"] = 0x0080 | 0x1000
        time.sleep(0.05)
        assert events == ["down"]
        xi_state["mask"] = 0
        time.sleep(0.05)
        assert events == ["down", "up"]
        mon.stop()

    hid_events: list[str] = []
    holder: dict[str, object] = {}

    class _MockHidReader:
        def __init__(self, on_change=None) -> None:
            holder["cb"] = on_change
            self._alive = False

        @property
        def is_running(self) -> bool:
            return self._alive

        def start(self) -> bool:
            self._alive = True
            return True

        def stop(self) -> None:
            self._alive = False

    hmon = PushToTalkMonitor(
        binding="hid:346e:0002:btn:48",
        on_press=lambda: hid_events.append("down"),
        on_release=lambda: hid_events.append("up"),
    )
    with patch("src.input.ptt._RawHidReader", _MockHidReader):
        assert hmon.start() is True
        cb = holder["cb"]
        cb("346e:0002", frozenset({48}))  # type: ignore[misc]
        cb("346e:0002", frozenset())  # type: ignore[misc]
        hmon.stop()
    assert hid_events == ["down", "up"]


def test_list_ptt_controllers_safe() -> None:
    ctrls = list_ptt_controllers()
    assert isinstance(ctrls, list)
