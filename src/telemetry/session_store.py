from __future__ import annotations

import argparse
from datetime import datetime
import json
import logging
import os
from pathlib import Path
import re
import statistics
from typing import Any
import unicodedata

from src.telemetry.game import IRACING
from src.telemetry.state import RaceState, format_lap_time


VALID_ENVS = ("online_official", "online_unofficial", "offline", "mock")


_ADOPT_WARNED: set[Path] = set()


def slugify(text: str, max_len: int = 48) -> str:
    nfkd = unicodedata.normalize("NFKD", text.lower())
    ascii_txt = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "_", ascii_txt).strip("_")
    return (slug[:max_len].strip("_")) or "unknown"


logger = logging.getLogger(__name__)

_LAYOUT_SEP = " · "
_MAX_SESSIONS = 100


def _write_json(path: Path, data: dict[str, Any]) -> None:
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, path)


def compose_track_name(display_name: str, config_name: Any) -> str:
    """Nome que identifica a pista no app inteiro: a SDK da o tracado em um campo separado."""
    layout = str(config_name or "").strip()
    return f"{display_name}{_LAYOUT_SEP}{layout}" if layout else display_name


def split_track_name(track_name: str) -> tuple[str, str]:
    """(pista, tracado); o tracado e vazio quando a pista so tem um."""
    base, _, layout = (track_name or "").partition(_LAYOUT_SEP)
    return base, layout


def track_slug(track_name: str) -> str:
    """Slug da pista com o tracado. Cada parte tem o proprio corte: nome longo nao pode engolir o tracado."""
    base, layout = split_track_name(track_name)
    return f"{slugify(base)}_{slugify(layout)}" if layout else slugify(base)


def game_folder(root: Path, game: str) -> Path:
    """Pasta de dados do jogo: a do iRacing e a de sempre, e a dos outros leva o nome do jogo no fim."""
    return root if game == IRACING else root.with_name(f"{root.name}_{game}")


class SessionStore:
    """Gerencia o historico persistente organizado por Carro / Pista / Ambiente (Online Oficial vs Offline).

    Estrutura:
      data/sessions/<carro>/<pista>/
        profile.json                              # PBs, consistencia, comparativo Online vs Offline
        online_official/<data>_<tipo>_telemetry.json
        online_official/<data>_<tipo>_radio.jsonl
        online_unofficial/...
        offline/...
    Sessoes em modo mock vao para cache/mock_sessions/ para nunca poluir o historico real.
    As pastas sao do iRacing; cada outro jogo tem as suas, ao lado (telemetria/historico-por-jogo).
    """

    def __init__(
        self,
        base_dir: Path = Path("data/sessions"),
        mock_dir: Path = Path("cache/mock_sessions"),
        game: str = IRACING,
    ) -> None:
        self.base_dir = base_dir
        self.mock_dir = mock_dir
        self.game = game  # o jogo ativo; quem troca de jogo muda aqui

    @property
    def root(self) -> Path:
        """Historico de sessoes reais do jogo ativo."""
        return self._root_for("offline")

    def _root_for(self, environment: str) -> Path:
        return game_folder(self.mock_dir if environment == "mock" else self.base_dir, self.game)

    def car_track_dir(self, car_name: str, track_name: str, environment: str = "offline") -> Path:
        folder = self._root_for(environment) / slugify(car_name) / track_slug(track_name)
        # telemetria/historico-antigo-herdado: tenta ate o tracado ter o proprio profile.json
        if split_track_name(track_name)[1] and not (folder / "profile.json").exists():
            self._adopt_legacy_history(folder, track_name)
        return folder

    @staticmethod
    def _adopt_legacy_history(folder: Path, track_name: str) -> None:
        """Passa para este tracado o historico do carro gravado quando o app so conhecia o nome da pista."""
        legacy = folder.parent / track_slug(split_track_name(track_name)[0])
        try:
            profile = json.loads((legacy / "profile.json").read_text(encoding="utf-8"))
            if not isinstance(profile, dict) or "layout" in profile:
                return  # gravado ja sabendo o tracado: e o historico de outro
            if folder.exists():
                # a sessao em andamento ja criou a pasta numa tentativa recusada: leva arquivo por arquivo
                SessionStore._move_legacy_files(legacy, folder)
            else:
                os.replace(legacy, folder)
            profile["track"], profile["layout"] = track_name, split_track_name(track_name)[1]
            _write_json(folder / "profile.json", profile)
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            if legacy not in _ADOPT_WARNED:  # a tentativa se repete a cada consulta; o aviso, nao
                _ADOPT_WARNED.add(legacy)
                logger.warning("Nao consegui passar o historico antigo de %s para o tracado atual.", legacy.name, exc_info=True)

    @staticmethod
    def _move_legacy_files(legacy: Path, folder: Path) -> None:
        """Leva o conteudo de `legacy` para `folder`, que ja existe. O `profile.json` antigo sai por ultimo:
        se algo for recusado no caminho, ele fica, sem marca, e a proxima chamada continua de onde parou."""
        files = sorted(p for p in legacy.rglob("*") if p.is_file() and p != legacy / "profile.json")
        for src in files:
            dst = folder / src.relative_to(legacy)
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                continue  # nunca troca o que a sessao em andamento ja gravou
            os.replace(src, dst)
        leftovers = [p for p in legacy.rglob("*") if p.is_file() and p != legacy / "profile.json"]
        if leftovers:
            raise OSError(f"{len(leftovers)} arquivo(s) do historico antigo ja existem no tracado")
        os.replace(legacy / "profile.json", folder / "profile.json")
        for sub in sorted((p for p in legacy.rglob("*") if p.is_dir()), reverse=True):
            sub.rmdir()
        legacy.rmdir()

    def env_dir(self, car_name: str, track_name: str, environment: str) -> Path:
        env = environment if environment in VALID_ENVS else "offline"
        if env == "mock":
            return self.car_track_dir(car_name, track_name, "mock")
        return self.car_track_dir(car_name, track_name, env) / env

    def create_session_paths(
        self,
        car_name: str,
        track_name: str,
        environment: str,
        session_type: str,
        timestamp: datetime | None = None,
    ) -> tuple[Path, Path]:
        """Retorna (telemetry_json_path, radio_jsonl_path) para uma nova sessao."""
        ts = (timestamp or datetime.now()).strftime("%Y%m%d_%H%M%S")
        s_slug = slugify(session_type, max_len=24)
        folder = self.env_dir(car_name, track_name, environment)
        folder.mkdir(parents=True, exist_ok=True)
        prefix = f"{ts}_{s_slug}"
        return folder / f"{prefix}_telemetry.json", folder / f"{prefix}_radio.jsonl"

    def load_profile(self, car_name: str, track_name: str, environment: str = "offline") -> dict[str, Any]:
        p_path = self.car_track_dir(car_name, track_name, environment) / "profile.json"
        if p_path.exists():
            try:
                return json.loads(p_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "car": car_name,
            "track": track_name,
            "updated_at": None,
            "buckets": {
                "online_official": self._empty_bucket(),
                "online_unofficial": self._empty_bucket(),
                "offline": self._empty_bucket(),
            },
            "pressure_comparison": {},
            "sessions": [],
        }

    @staticmethod
    def _empty_bucket() -> dict[str, Any]:
        return {
            "sessions_count": 0,
            "clean_laps_total": 0,
            "best_lap_sec": None,
            "avg_clean_lap_sec": None,
            "avg_abs_pct": None,
            "avg_fuel_per_lap_l": None,
            "avg_incidents": None,
        }

    def update_profile_from_session(
        self,
        *,
        car_name: str,
        track_name: str,
        environment: str,
        session_type: str,
        session_file: Path,
        laps: list[dict[str, Any]],
        corner_summary: list[dict[str, Any]],
        incidents: int = 0,
        final_position: int = 0,
        total_cars: int = 0,
    ) -> Path:
        """Atualiza profile.json do par Carro + Pista com estatisticas separadas Online vs Offline."""
        env = environment if environment in VALID_ENVS else "offline"
        ct_dir = self.car_track_dir(car_name, track_name, env)
        ct_dir.mkdir(parents=True, exist_ok=True)
        p_path = ct_dir / "profile.json"

        profile = self.load_profile(car_name, track_name, env)
        profile["game"] = self.game
        profile["car"] = car_name
        profile["track"] = track_name
        profile["layout"] = split_track_name(track_name)[1]
        profile["updated_at"] = datetime.now().isoformat(timespec="seconds")

        clean_laps = [l for l in laps if l.get("clean") and l.get("lap_time_sec")]
        raw_times = [float(l["lap_time_sec"]) for l in clean_laps if float(l["lap_time_sec"]) > 15.0]

        # Protecao contra voltas anomalas (ex.: Active Reset) comparando contra mediana da sessao/perfil
        existing_avgs = [
            float(s["avg_clean_lap_sec"])
            for s in profile.get("sessions", [])
            if s.get("file") != f"{env}/{session_file.name}" and s.get("avg_clean_lap_sec")
        ]
        ref_pool = existing_avgs + raw_times
        ref_median = statistics.median(ref_pool) if ref_pool else None
        if ref_median is not None and ref_median > 20.0:
            min_valid_t = ref_median * 0.65
            clean_laps = [
                l for l in clean_laps if float(l["lap_time_sec"]) >= min_valid_t
            ]
            lap_times = [float(l["lap_time_sec"]) for l in clean_laps]
        else:
            lap_times = raw_times

        fuel_vals = [float(l["fuel_used_l"]) for l in laps if l.get("fuel_used_l")]
        abs_vals = [float(l.get("abs_ratio", 0.0)) * 100.0 for l in clean_laps]

        rel_key = f"{env}/{session_file.name}"
        session_entry = {
            "file": rel_key,
            "date": datetime.now().isoformat(timespec="seconds"),
            "environment": env,
            "session_type": session_type,
            "total_laps": len(laps),
            "clean_laps": len(clean_laps),
            "best_lap_sec": round(min(lap_times), 3) if lap_times else None,
            "avg_clean_lap_sec": round(statistics.mean(lap_times), 3) if lap_times else None,
            "avg_abs_pct": round(statistics.mean(abs_vals), 2) if abs_vals else None,
            "avg_fuel_per_lap_l": round(statistics.mean(fuel_vals), 3) if fuel_vals else None,
            "incidents": int(incidents),
            "final_position": int(final_position),
            "total_cars": int(total_cars),
        }

        sessions = [s for s in profile.get("sessions", []) if s.get("file") != rel_key]
        sessions.append(session_entry)
        sessions.sort(key=lambda s: s.get("date", ""))
        profile["sessions"] = sessions[-_MAX_SESSIONS:]
        # O recorde sobrevive a sessao que sai da lista
        archived = profile.setdefault("archived_best_sec", {})
        for old in sessions[:-_MAX_SESSIONS]:
            if old.get("best_lap_sec"):
                old_env = str(old.get("environment") or "offline")
                archived[old_env] = min(float(old["best_lap_sec"]), archived.get(old_env) or float("inf"))

        buckets = profile.setdefault("buckets", {})
        for b_name in ("online_official", "online_unofficial", "offline"):
            b_sessions = [s for s in profile["sessions"] if s.get("environment") == b_name]
            if not b_sessions:
                buckets[b_name] = {**self._empty_bucket(), "best_lap_sec": archived.get(b_name)}
                continue
            b_bests = [s["best_lap_sec"] for s in b_sessions if s.get("best_lap_sec")]
            b_bests += [archived[b_name]] if archived.get(b_name) else []
            b_avgs = [s["avg_clean_lap_sec"] for s in b_sessions if s.get("avg_clean_lap_sec")]
            b_abs = [s["avg_abs_pct"] for s in b_sessions if s.get("avg_abs_pct") is not None]
            b_fuel = [s["avg_fuel_per_lap_l"] for s in b_sessions if s.get("avg_fuel_per_lap_l")]
            b_inc = [s["incidents"] for s in b_sessions if s.get("incidents") is not None]
            buckets[b_name] = {
                "sessions_count": len(b_sessions),
                "clean_laps_total": sum(int(s.get("clean_laps", 0)) for s in b_sessions),
                "best_lap_sec": round(min(b_bests), 3) if b_bests else None,
                "avg_clean_lap_sec": round(statistics.mean(b_avgs), 3) if b_avgs else None,
                "avg_abs_pct": round(statistics.mean(b_abs), 2) if b_abs else None,
                "avg_fuel_per_lap_l": round(statistics.mean(b_fuel), 3) if b_fuel else None,
                "avg_incidents": round(statistics.mean(b_inc), 2) if b_inc else None,
            }

        on_b = buckets.get("online_official", {})
        off_b = buckets.get("offline", {})
        pressure: dict[str, Any] = {}
        if on_b.get("best_lap_sec") and off_b.get("best_lap_sec"):
            pressure["best_lap_delta_online_vs_offline_sec"] = round(on_b["best_lap_sec"] - off_b["best_lap_sec"], 3)
        if on_b.get("avg_abs_pct") is not None and off_b.get("avg_abs_pct") is not None:
            pressure["abs_delta_online_vs_offline_pct"] = round(on_b["avg_abs_pct"] - off_b["avg_abs_pct"], 2)
        if on_b.get("avg_incidents") is not None and off_b.get("avg_incidents") is not None:
            pressure["incidents_delta_online_vs_offline"] = round(on_b["avg_incidents"] - off_b["avg_incidents"], 2)
        profile["pressure_comparison"] = pressure

        if corner_summary:
            profile["latest_corner_summary"] = corner_summary

        _write_json(p_path, profile)
        return p_path

    def get_recent_avg_fuel(self, car_name: str, track_name: str, environment: str) -> float | None:
        """Consumo medio por volta das ultimas sessoes salvas (mesmo ambiente primeiro; senao, qualquer um)."""
        if environment == "mock" or car_name == "Unknown" or track_name == "Unknown":
            return None
        sessions = [
            s
            for s in self.load_profile(car_name, track_name, environment).get("sessions", [])
            if 0.05 < float(s.get("avg_fuel_per_lap_l") or 0.0) < 25.0
        ]
        pool = [s for s in sessions if s.get("environment") == environment] or sessions
        if not pool:
            return None
        return float(statistics.median(float(s["avg_fuel_per_lap_l"]) for s in pool[-5:]))

    def get_lap_comparison(self, state: RaceState, session_file: Path | None = None) -> dict[str, Any] | None:
        """Compara ultima volta, melhor da sessao e recorde do carro nesta pista, ja calculado para a IA so narrar.

        `session_file` e a sessao em andamento: fica fora do recorde anterior para nao se comparar consigo mesma.
        """
        last = state.timing.last_lap_time_sec or None
        session_best = state.timing.best_lap_time_sec or None

        previous: float | None = None
        if state.session_environment != "mock" and "Unknown" not in (state.car_name, state.track_name):
            profile = self.load_profile(state.car_name, state.track_name, state.session_environment)
            current_key = f"{session_file.parent.name}/{session_file.name}" if session_file is not None else None
            saved = [
                float(s["best_lap_sec"])
                for s in profile.get("sessions", [])
                if s.get("best_lap_sec") and s.get("file") != current_key
            ]
            saved += [float(t) for t in (profile.get("archived_best_sec") or {}).values()]
            previous = min(saved, default=None)

        record = min((t for t in (previous, session_best) if t), default=None)
        if last is None and record is None:
            return None

        verdict: str | None = None
        if last is not None and record is not None:
            diff = last - record
            if abs(diff) < 0.0015:
                verdict = "a última volta é o recorde"
            elif diff > 0:
                verdict = f"{diff:.3f}s mais lenta que o recorde"
            else:
                verdict = f"{-diff:.3f}s mais rápida que o recorde, mas ainda não contabilizada como melhor volta"

        return {
            "ultima_volta": format_lap_time(last) if last else None,
            "melhor_volta_da_sessao": format_lap_time(session_best) if session_best else None,
            "recorde_antes_desta_sessao": format_lap_time(previous) if previous else None,
            "recorde_atual": format_lap_time(record) if record else None,
            "bateu_recorde_nesta_sessao": (session_best < previous) if session_best and previous else None,
            "ultima_volta_vs_recorde": verdict,
        }

    def get_ai_career_context(self, car_name: str, track_name: str, environment: str) -> dict[str, Any] | None:
        """Retorna resumo compacto do historico (PB Online vs Offline) para o Gemini."""
        if environment == "mock" or car_name == "Unknown" or track_name == "Unknown":
            return None
        profile = self.load_profile(car_name, track_name, environment)
        buckets = profile.get("buckets", {})
        on_b = buckets.get("online_official", {})
        off_b = buckets.get("offline", {})
        if not on_b.get("sessions_count") and not off_b.get("sessions_count"):
            return None
        return {
            "pb_online_official_sec": on_b.get("best_lap_sec"),
            "pb_offline_sec": off_b.get("best_lap_sec"),
            "online_sessions": on_b.get("sessions_count", 0),
            "offline_sessions": off_b.get("sessions_count", 0),
            "pressure_comparison": profile.get("pressure_comparison") or {},
        }

    def print_career_report(self) -> None:
        if not self.root.exists():
            print("Nenhuma sessao salva ainda em data/sessions/.")
            return

        profiles = sorted(self.root.glob("*/*/profile.json"))
        if not profiles:
            print("Nenhum perfil encontrado em data/sessions/.")
            return

        print("=== HISTORICO DE CARREIRA (CARRO / PISTA — ONLINE OFICIAL vs OFFLINE) ===")
        for p_path in profiles:
            prof = json.loads(p_path.read_text(encoding="utf-8"))
            print(f"\n[{prof['car']}] @ {prof['track']}")
            for b_key, b_label in (
                ("online_official", "Online Oficial  "),
                ("online_unofficial", "Online Nao-Ofic."),
                ("offline", "Offline / AI    "),
            ):
                b = prof.get("buckets", {}).get(b_key, {})
                if not b.get("sessions_count"):
                    continue
                pb = f"{int(b['best_lap_sec']//60)}:{b['best_lap_sec']%60:06.3f}" if b.get("best_lap_sec") else "--"
                avg = f"{int(b['avg_clean_lap_sec']//60)}:{b['avg_clean_lap_sec']%60:06.3f}" if b.get("avg_clean_lap_sec") else "--"
                print(
                    f"  {b_label}: {b['sessions_count']} sessoes | {b['clean_laps_total']} voltas limpas | "
                    f"PB={pb} | Media={avg} | ABS={b.get('avg_abs_pct')}% | Inc/sessao={b.get('avg_incidents')}"
                )
            pc = prof.get("pressure_comparison") or {}
            if pc:
                print(f"  Pressao (Online vs Offline): {pc}")

    def list_car_track_catalog(self) -> list[dict[str, Any]]:
        """Lista todos os pares Carro + Pista com sessoes registradas em base_dir."""
        if not self.root.exists():
            return []
        catalog: list[dict[str, Any]] = []
        for p_path in sorted(self.root.glob("*/*/profile.json")):
            try:
                prof = json.loads(p_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if not isinstance(prof, dict):
                continue
            track_slug = p_path.parent.name
            car_slug = p_path.parent.parent.name
            sessions = [s for s in (prof.get("sessions") or []) if isinstance(s, dict)]
            buckets = prof.get("buckets") if isinstance(prof.get("buckets"), dict) else {}
            catalog.append(
                {
                    "car": str(prof.get("car") or car_slug),
                    "track": str(prof.get("track") or track_slug),
                    "car_slug": car_slug,
                    "track_slug": track_slug,
                    "sessions_count": len(sessions),
                    "buckets": buckets,
                    "pressure_comparison": prof.get("pressure_comparison") or {},
                    "profile": prof,
                }
            )
        catalog.sort(key=lambda c: (-c["sessions_count"], c["track"].lower(), c["car"].lower()))
        return catalog

    def list_sessions(
        self,
        car_slug: str,
        track_slug: str,
        env_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Lista sessoes de um par Carro/Pista ordenadas da mais recente para a mais antiga."""
        if not car_slug or not track_slug or ".." in (car_slug, track_slug):
            return []
        try:
            base_resolved = self.root.resolve()
            ct_dir = (base_resolved / car_slug / track_slug).resolve()
            ct_dir.relative_to(base_resolved)
        except (OSError, ValueError):
            return []
        p_path = ct_dir / "profile.json"
        if not p_path.is_file():
            return []
        try:
            prof = json.loads(p_path.read_text(encoding="utf-8"))
        except Exception:
            return []
        if not isinstance(prof, dict):
            return []
        out: list[dict[str, Any]] = []
        for s in prof.get("sessions") or []:
            if not isinstance(s, dict):
                continue
            env = str(s.get("environment") or "offline")
            if env_filter and env_filter != "all" and env != env_filter:
                continue
            rel = str(s.get("file") or "")
            tel_path: Path | None = None
            if rel:
                try:
                    cand = (ct_dir / rel).resolve()
                    cand.relative_to(ct_dir)
                    tel_path = cand
                except (OSError, ValueError):
                    tel_path = None
            radio_path: Path | None = None
            if tel_path is not None and tel_path.name.endswith("_telemetry.json"):
                try:
                    r_name = tel_path.name[: -len("_telemetry.json")] + "_radio.jsonl"
                    r_cand = (tel_path.parent / r_name).resolve()
                    r_cand.relative_to(ct_dir)
                    if r_cand.is_file():
                        radio_path = r_cand
                except (OSError, ValueError):
                    radio_path = None
            out.append(
                {
                    **s,
                    "telemetry_path": tel_path,
                    "radio_path": radio_path,
                }
            )
        out.sort(key=lambda x: str(x.get("date") or ""), reverse=True)
        return out

    @staticmethod
    def load_session_telemetry(path: Path | None) -> dict[str, Any]:
        if path is None:
            return {}
        try:
            p = Path(path)
            if not p.is_file():
                return {}
            data = json.loads(p.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    @staticmethod
    def load_session_radio(path: Path | None) -> list[dict[str, Any]]:
        if path is None:
            return []
        rows: list[dict[str, Any]] = []
        try:
            p = Path(path)
            if not p.is_file():
                return []
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                raw = line.strip()
                if not raw:
                    continue
                try:
                    obj = json.loads(raw)
                    if isinstance(obj, dict):
                        rows.append(obj)
                except Exception:
                    continue
        except Exception:
            return []
        return rows

    @staticmethod
    def compute_session_kpis(
        session_data: dict[str, Any],
        profile_data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        laps = [l for l in (session_data.get("laps") or []) if isinstance(l, dict)]
        valid_clean: list[float] = []
        for l in laps:
            raw_t = l.get("lap_time_sec")
            if l.get("clean") and isinstance(raw_t, (int, float)) and float(raw_t) > 15.0:
                valid_clean.append(float(raw_t))
        if len(valid_clean) >= 3:
            med = statistics.median(valid_clean)
            if med > 20.0:
                filtered = [t for t in valid_clean if med * 0.65 <= t <= med * 1.35]
                if filtered:
                    valid_clean = filtered

        best_lap = min(valid_clean) if valid_clean else None
        avg_clean = statistics.mean(valid_clean) if valid_clean else None
        consistency = statistics.stdev(valid_clean) if len(valid_clean) >= 2 else None

        corners = session_data.get("corner_summary") or []
        total_gain = sum(float(c.get("potential_gain_sec") or 0.0) for c in corners)

        pressure_delta: float | None = None
        if isinstance(profile_data, dict):
            pc = profile_data.get("pressure_comparison") or {}
            raw_d = pc.get("best_lap_delta_online_vs_offline_sec")
            if isinstance(raw_d, (int, float)):
                pressure_delta = float(raw_d)

        return {
            "total_laps": len(laps),
            "clean_laps": len(valid_clean),
            "best_lap_sec": round(best_lap, 3) if best_lap is not None else None,
            "avg_clean_lap_sec": round(avg_clean, 3) if avg_clean is not None else None,
            "consistency_sigma_sec": round(consistency, 3) if consistency is not None else None,
            "incidents": int(session_data.get("incidents") or 0),
            "final_position": int(session_data.get("final_position") or 0),
            "total_cars": int(session_data.get("total_cars") or 0),
            "potential_gain_total_sec": round(total_gain, 3),
            "pressure_delta_sec": round(pressure_delta, 3) if pressure_delta is not None else None,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Visualizador de historico por Carro / Pista (Online vs Offline)")
    parser.add_argument("--dir", type=Path, default=Path("data/sessions"), help="Diretorio de sessoes")
    args = parser.parse_args()
    SessionStore(base_dir=args.dir).print_career_report()


if __name__ == "__main__":
    main()
