"""Fotografias do `LMU_Data` montadas a partir das estruturas, para testar o leitor do LMU sem o jogo."""

from __future__ import annotations

import math
from typing import Any

from src.telemetry.lmu_client import LMUClient
from src.telemetry.lmu_shared_memory import LMUObjectOut

LAP_M = 5000.0
CLASSES = ("Hypercar", "Hypercar", "LMP2", "LMGT3", "LMGT3", "LMGT3")
PLAYER = 4  # indice do piloto: P5 geral, P2 no LMGT3


def frame(cars: int = 6, *, et: float = 1000.0, session: int = 10, phase: int = 5) -> LMUObjectOut:
    """Corrida em verde: cada carro 100 m atras do anterior, na volta 11, e o piloto no meio do LMGT3."""
    data = LMUObjectOut()
    data.generic.gameVersion = 1502
    info = data.scoring.scoringInfo
    info.mTrackName = "Autódromo de Teste".encode()
    info.mSession, info.mGamePhase = session, phase
    info.mCurrentET, info.mEndET = et, et + 1800.0
    info.mMaxLaps = 2_147_483_647
    info.mLapDist, info.mNumVehicles = LAP_M, cars
    info.mInRealtime = True
    info.mPlayerName = b"Piloto 05"
    info.mAmbientTemp, info.mTrackTemp = 21.5, 33.25
    info.mSectorFlag[:] = [11, 11, 11]
    info.mTrackLimitsStepsPerPoint, info.mTrackLimitsStepsPerPenalty = 4, 20
    data.telemetry.activeVehicles = cars
    data.telemetry.playerHasVehicle = True
    data.telemetry.playerVehicleIdx = PLAYER
    for i in range(cars):
        _fill_car(data, i, et)
    return data


def _fill_car(data: LMUObjectOut, i: int, et: float) -> None:
    car, tel = data.scoring.vehScoringInfo[i], data.telemetry.telemInfo[i]
    car.mID = tel.mID = 20 + i
    car.mDriverName = f"Piloto {i + 1:02d}".encode()
    car.mVehicleName = f"Equipe {i + 1} 2025 #{90 + i}:WEC".encode()
    car.mVehicleClass = CLASSES[i % len(CLASSES)].encode()
    car.mTotalLaps, car.mPlace, car.mQualification = 10, i + 1, i + 1
    car.mLapDist = 2500.0 - 100.0 * i
    car.mTrackEdge = 6.0
    car.mLastLapTime, car.mBestLapTime = 101.0 + i, 100.0 + i
    car.mEstimatedLapTime = 100.0
    car.mTimeIntoLap = car.mLapDist / LAP_M * 100.0
    car.mIsPlayer = i == PLAYER
    car.mPos.z = -car.mLapDist  # longe uns dos outros
    for struct in (car, tel):
        for axis, name in enumerate("xyz"):
            setattr(struct.mOri[axis], name, 1.0)
    tel.mElapsedTime, tel.mLapStartET = et, et - 50.0
    tel.mVehicleModel = f"Modelo {i + 1}".encode()
    tel.mLocalVel.z = -50.0
    tel.mFuel, tel.mFuelCapacity = 60.0, 100.0
    tel.mVirtualEnergy = 0.75
    tel.mEngineMaxRPM, tel.mEngineRPM, tel.mGear = 9000.0, 7000.0, 4
    tel.mRearBrakeBias = 0.46
    for w, wheel in enumerate(tel.mWheels):
        wheel.mTemperature[:] = [358.15, 363.15, 368.15]
        wheel.mWear = 0.9 - w * 0.1
        wheel.mCompoundType = 1


def player(data: LMUObjectOut) -> tuple[Any, Any]:
    """(pontuacao, telemetria) do carro do piloto."""
    return data.scoring.vehScoringInfo[PLAYER], data.telemetry.telemInfo[PLAYER]


def move(data: LMUObjectOut, seconds: float) -> None:
    """Anda os relogios do jogo, sem mover os carros."""
    data.scoring.scoringInfo.mCurrentET += seconds
    for tel in data.telemetry.telemInfo[: data.telemetry.activeVehicles]:
        tel.mElapsedTime += seconds


def turn(struct: Any, heading_deg: float) -> None:
    """Vira o carro: 0 aponta para +x do mundo, 90 para +z, visto de cima."""
    a = math.radians(heading_deg)
    rows = ((math.sin(a) * -1.0, 0.0, -math.cos(a)), (0.0, 1.0, 0.0), (math.cos(a), 0.0, -math.sin(a)))
    for row, values in zip(struct.mOri, rows):
        row.x, row.y, row.z = values


class FakeGame:
    """O jogo do ponto de vista do leitor: processo, memoria publicada (ou nao) e relogio do PC."""

    def __init__(self, data: LMUObjectOut | None) -> None:
        self.data = data
        self.running = True
        self.error: Exception | None = None
        self.now = 100.0
        self.opened = self.closed = 0

    def open(self) -> FakeGame | None:
        if self.error is not None:
            raise self.error
        if self.data is None:
            return None
        self.opened += 1
        return self

    def read(self) -> LMUObjectOut:
        assert self.data is not None
        return LMUObjectOut.from_buffer_copy(bytes(self.data))

    def close(self) -> None:
        self.closed += 1

    def client(self) -> LMUClient:
        return LMUClient(open_memory=self.open, game_running=lambda: self.running, clock=lambda: self.now)
