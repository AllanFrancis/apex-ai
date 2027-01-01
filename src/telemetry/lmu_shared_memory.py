"""Estruturas da memoria compartilhada nativa do Le Mans Ultimate (`LMU_Data`), em ctypes.

Declaracoes copiadas de TinyPedal/pyLMUSharedMemory (https://github.com/TinyPedal/pyLMUSharedMemory),
commit 8d6d46e08f912e1c8995be60b16e3ddc720950ce, arquivos `lmu_data.py` e `_common.py`, com a licenca abaixo.
Mudou em relacao a origem: sairam os comentarios dos campos e a parte que abre a memoria (`mmap` com nome cria o
mapeamento; o Apex usa `named_mapping.py`). O significado e a unidade de cada campo usado estao em `lmu_convert.py`.
Para atualizar depois de uma versao nova do jogo, copie as declaracoes de novo; nao corrija campo a campo.

MIT License

Copyright (c) 2021 Tony Whitley
Copyright (c) 2025 Xiang

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

from __future__ import annotations

import ctypes

MAPPING_NAME = "LMU_Data"
MAX_VEHICLES = 104
MAX_PATH_LENGTH = 260


def typedstruct(pack=None):
    """Monta `_fields_` a partir das anotacoes da classe."""

    def wrap(cls):
        if pack is not None:
            cls._pack_ = pack
        cls._fields_ = [(k, cls.__dict__[k]) for k in cls.__annotations__]
        return cls

    return wrap


def _t(v):
    return v


# InternalsPlugin
@typedstruct(pack=4)
class LMUVect3(ctypes.Structure):
    __slots__ = ()

    x: float = _t(ctypes.c_double)
    y: float = _t(ctypes.c_double)
    z: float = _t(ctypes.c_double)


@typedstruct(pack=4)
class LMUWheel(ctypes.Structure):
    __slots__ = ()

    mSuspensionDeflection: float = _t(ctypes.c_double)
    mRideHeight: float = _t(ctypes.c_double)
    mSuspForce: float = _t(ctypes.c_double)
    mBrakeTemp: float = _t(ctypes.c_double)
    mBrakePressure: float = _t(ctypes.c_double)
    mRotation: float = _t(ctypes.c_double)
    mLateralPatchVel: float = _t(ctypes.c_double)
    mLongitudinalPatchVel: float = _t(ctypes.c_double)
    mLateralGroundVel: float = _t(ctypes.c_double)
    mLongitudinalGroundVel: float = _t(ctypes.c_double)
    mCamber: float = _t(ctypes.c_double)
    mLateralForce: float = _t(ctypes.c_double)
    mLongitudinalForce: float = _t(ctypes.c_double)
    mTireLoad: float = _t(ctypes.c_double)
    mGripFract: float = _t(ctypes.c_double)
    mPressure: float = _t(ctypes.c_double)
    mTemperature: list[float] = _t(ctypes.c_double * 3)
    mWear: float = _t(ctypes.c_double)
    mTerrainName: bytes = _t(ctypes.c_char * 16)
    mSurfaceType: int = _t(ctypes.c_ubyte)
    mFlat: bool = _t(ctypes.c_bool)
    mDetached: bool = _t(ctypes.c_bool)
    mStaticUndeflectedRadius: int = _t(ctypes.c_ubyte)
    mVerticalTireDeflection: float = _t(ctypes.c_double)
    mWheelYLocation: float = _t(ctypes.c_double)
    mToe: float = _t(ctypes.c_double)
    mTireCarcassTemperature: float = _t(ctypes.c_double)
    mTireInnerLayerTemperature: list[float] = _t(ctypes.c_double * 3)
    mOptimalTemp: float = _t(ctypes.c_float)
    mCompoundIndex: int = _t(ctypes.c_ubyte)
    mCompoundType: int = _t(ctypes.c_ubyte)
    mExpansion: list[int] = _t(ctypes.c_ubyte * 18)


@typedstruct(pack=4)
class LMUVehicleTelemetry(ctypes.Structure):
    __slots__ = ()

    mID: int = _t(ctypes.c_int)
    mDeltaTime: float = _t(ctypes.c_double)
    mElapsedTime: float = _t(ctypes.c_double)
    mLapNumber: int = _t(ctypes.c_int)
    mLapStartET: float = _t(ctypes.c_double)
    mVehicleName: bytes = _t(ctypes.c_char * 64)
    mTrackName: bytes = _t(ctypes.c_char * 64)
    mPos: LMUVect3 = _t(LMUVect3)
    mLocalVel: LMUVect3 = _t(LMUVect3)
    mLocalAccel: LMUVect3 = _t(LMUVect3)
    mOri: list[LMUVect3] = _t(LMUVect3 * 3)
    mLocalRot: LMUVect3 = _t(LMUVect3)
    mLocalRotAccel: LMUVect3 = _t(LMUVect3)
    mGear: int = _t(ctypes.c_int)
    mEngineRPM: float = _t(ctypes.c_double)
    mEngineWaterTemp: float = _t(ctypes.c_double)
    mEngineOilTemp: float = _t(ctypes.c_double)
    mClutchRPM: float = _t(ctypes.c_double)
    mUnfilteredThrottle: float = _t(ctypes.c_double)
    mUnfilteredBrake: float = _t(ctypes.c_double)
    mUnfilteredSteering: float = _t(ctypes.c_double)
    mUnfilteredClutch: float = _t(ctypes.c_double)
    mFilteredThrottle: float = _t(ctypes.c_double)
    mFilteredBrake: float = _t(ctypes.c_double)
    mFilteredSteering: float = _t(ctypes.c_double)
    mFilteredClutch: float = _t(ctypes.c_double)
    mSteeringShaftTorque: float = _t(ctypes.c_double)
    mFront3rdDeflection: float = _t(ctypes.c_double)
    mRear3rdDeflection: float = _t(ctypes.c_double)
    mFrontWingHeight: float = _t(ctypes.c_double)
    mFrontRideHeight: float = _t(ctypes.c_double)
    mRearRideHeight: float = _t(ctypes.c_double)
    mDrag: float = _t(ctypes.c_double)
    mFrontDownforce: float = _t(ctypes.c_double)
    mRearDownforce: float = _t(ctypes.c_double)
    mFuel: float = _t(ctypes.c_double)
    mEngineMaxRPM: float = _t(ctypes.c_double)
    mScheduledStops: int = _t(ctypes.c_ubyte)
    mOverheating: bool = _t(ctypes.c_bool)
    mDetached: bool = _t(ctypes.c_bool)
    mHeadlights: bool = _t(ctypes.c_bool)
    mDentSeverity: list[int] = _t(ctypes.c_ubyte * 8)
    mLastImpactET: float = _t(ctypes.c_double)
    mLastImpactMagnitude: float = _t(ctypes.c_double)
    mLastImpactPos: LMUVect3 = _t(LMUVect3)
    mEngineTorque: float = _t(ctypes.c_double)
    mCurrentSector: int = _t(ctypes.c_int)
    mSpeedLimiter: int = _t(ctypes.c_ubyte)
    mMaxGears: int = _t(ctypes.c_ubyte)
    mFrontTireCompoundIndex: int = _t(ctypes.c_ubyte)
    mRearTireCompoundIndex: int = _t(ctypes.c_ubyte)
    mFuelCapacity: float = _t(ctypes.c_double)
    mFrontFlapActivated: int = _t(ctypes.c_ubyte)
    mRearFlapActivated: int = _t(ctypes.c_ubyte)
    mRearFlapLegalStatus: int = _t(ctypes.c_ubyte)
    mIgnitionStarter: int = _t(ctypes.c_ubyte)
    mFrontTireCompoundName: bytes = _t(ctypes.c_char * 18)
    mRearTireCompoundName: bytes = _t(ctypes.c_char * 18)
    mSpeedLimiterAvailable: int = _t(ctypes.c_ubyte)
    mAntiStallActivated: int = _t(ctypes.c_ubyte)
    mUnused: list[int] = _t(ctypes.c_ubyte * 2)
    mVisualSteeringWheelRange: float = _t(ctypes.c_float)
    mRearBrakeBias: float = _t(ctypes.c_double)
    mTurboBoostPressure: float = _t(ctypes.c_double)
    mPhysicsToGraphicsOffset: list[float] = _t(ctypes.c_float * 3)
    mPhysicalSteeringWheelRange: float = _t(ctypes.c_float)
    mDeltaBest: float = _t(ctypes.c_double)
    mBatteryChargeFraction: float = _t(ctypes.c_double)
    mElectricBoostMotorTorque: float = _t(ctypes.c_double)
    mElectricBoostMotorRPM: float = _t(ctypes.c_double)
    mElectricBoostMotorTemperature: float = _t(ctypes.c_double)
    mElectricBoostWaterTemperature: float = _t(ctypes.c_double)
    mElectricBoostMotorState: int = _t(ctypes.c_ubyte)
    mLapInvalidated: bool = _t(ctypes.c_bool)
    mABSActive: bool = _t(ctypes.c_bool)
    mTCActive: bool = _t(ctypes.c_bool)
    mSpeedLimiterActive: bool = _t(ctypes.c_bool)
    mWiperState: int = _t(ctypes.c_uint8)
    mTC: int = _t(ctypes.c_uint8)
    mTCMax: int = _t(ctypes.c_uint8)
    mTCSlip: int = _t(ctypes.c_uint8)
    mTCSlipMax: int = _t(ctypes.c_uint8)
    mTCCut: int = _t(ctypes.c_uint8)
    mTCCutMax: int = _t(ctypes.c_uint8)
    mABS: int = _t(ctypes.c_uint8)
    mABSMax: int = _t(ctypes.c_uint8)
    mMotorMap: int = _t(ctypes.c_uint8)
    mMotorMapMax: int = _t(ctypes.c_uint8)
    mMigration: int = _t(ctypes.c_uint8)
    mMigrationMax: int = _t(ctypes.c_uint8)
    mFrontAntiSway: int = _t(ctypes.c_uint8)
    mFrontAntiSwayMax: int = _t(ctypes.c_uint8)
    mRearAntiSway: int = _t(ctypes.c_uint8)
    mRearAntiSwayMax: int = _t(ctypes.c_uint8)
    mLiftAndCoastProgress: int = _t(ctypes.c_uint8)
    mTrackLimitsSteps: int = _t(ctypes.c_uint8)
    mRegen: float = _t(ctypes.c_float)
    mStateOfCharge: float = _t(ctypes.c_float)
    mVirtualEnergy: float = _t(ctypes.c_float)
    mTimeGapCarAhead: float = _t(ctypes.c_float)
    mTimeGapCarBehind: float = _t(ctypes.c_float)
    mTimeGapPlaceAhead: float = _t(ctypes.c_float)
    mTimeGapPlaceBehind: float = _t(ctypes.c_float)
    mVehicleModel: bytes = _t(ctypes.c_char * 30)
    mVehicleClass: int = _t(ctypes.c_uint8)
    mVehicleChampionship: int = _t(ctypes.c_uint8)
    mExpansion: list[int] = _t(ctypes.c_ubyte * 20)
    mWheels: list[LMUWheel] = _t(LMUWheel * 4)


@typedstruct(pack=4)
class LMUVehicleScoring(ctypes.Structure):
    __slots__ = ()

    mID: int = _t(ctypes.c_int)
    mDriverName: bytes = _t(ctypes.c_char * 32)
    mVehicleName: bytes = _t(ctypes.c_char * 64)
    mTotalLaps: int = _t(ctypes.c_short)
    mSector: int = _t(ctypes.c_byte)
    mFinishStatus: int = _t(ctypes.c_byte)
    mLapDist: float = _t(ctypes.c_double)
    mPathLateral: float = _t(ctypes.c_double)
    mTrackEdge: float = _t(ctypes.c_double)
    mBestSector1: float = _t(ctypes.c_double)
    mBestSector2: float = _t(ctypes.c_double)
    mBestLapTime: float = _t(ctypes.c_double)
    mLastSector1: float = _t(ctypes.c_double)
    mLastSector2: float = _t(ctypes.c_double)
    mLastLapTime: float = _t(ctypes.c_double)
    mCurSector1: float = _t(ctypes.c_double)
    mCurSector2: float = _t(ctypes.c_double)
    mNumPitstops: int = _t(ctypes.c_short)
    mNumPenalties: int = _t(ctypes.c_short)
    mIsPlayer: bool = _t(ctypes.c_bool)
    mControl: int = _t(ctypes.c_byte)
    mInPits: bool = _t(ctypes.c_bool)
    mPlace: int = _t(ctypes.c_ubyte)
    mVehicleClass: bytes = _t(ctypes.c_char * 32)
    mTimeBehindNext: float = _t(ctypes.c_double)
    mLapsBehindNext: int = _t(ctypes.c_int)
    mTimeBehindLeader: float = _t(ctypes.c_double)
    mLapsBehindLeader: int = _t(ctypes.c_int)
    mLapStartET: float = _t(ctypes.c_double)
    mPos: LMUVect3 = _t(LMUVect3)
    mLocalVel: LMUVect3 = _t(LMUVect3)
    mLocalAccel: LMUVect3 = _t(LMUVect3)
    mOri: list[LMUVect3] = _t(LMUVect3 * 3)
    mLocalRot: LMUVect3 = _t(LMUVect3)
    mLocalRotAccel: LMUVect3 = _t(LMUVect3)
    mHeadlights: int = _t(ctypes.c_ubyte)
    mPitState: int = _t(ctypes.c_ubyte)
    mServerScored: int = _t(ctypes.c_ubyte)
    mIndividualPhase: int = _t(ctypes.c_ubyte)
    mQualification: int = _t(ctypes.c_int)
    mTimeIntoLap: float = _t(ctypes.c_double)
    mEstimatedLapTime: float = _t(ctypes.c_double)
    mPitGroup: bytes = _t(ctypes.c_char * 24)
    mFlag: int = _t(ctypes.c_ubyte)
    mUnderYellow: bool = _t(ctypes.c_bool)
    mCountLapFlag: int = _t(ctypes.c_ubyte)
    mInGarageStall: bool = _t(ctypes.c_bool)
    mUpgradePack: list[int] = _t(ctypes.c_ubyte * 16)
    mPitLapDist: float = _t(ctypes.c_float)
    mBestLapSector1: float = _t(ctypes.c_float)
    mBestLapSector2: float = _t(ctypes.c_float)
    mSteamID: int = _t(ctypes.c_ulonglong)
    mVehFilename: bytes = _t(ctypes.c_char * 32)
    mAttackMode: int = _t(ctypes.c_short)
    mFuelFraction: int = _t(ctypes.c_ubyte)
    mDRSState: bool = _t(ctypes.c_bool)
    mExpansion: list[int] = _t(ctypes.c_ubyte * 4)


@typedstruct(pack=4)
class LMUScoringInfo(ctypes.Structure):
    __slots__ = ()

    mTrackName: bytes = _t(ctypes.c_char * 64)
    mSession: int = _t(ctypes.c_int)
    mCurrentET: float = _t(ctypes.c_double)
    mEndET: float = _t(ctypes.c_double)
    mMaxLaps: int = _t(ctypes.c_int)
    mLapDist: float = _t(ctypes.c_double)
    mResultsStreamPointer: list[int] = _t(ctypes.c_ubyte * 8)
    mNumVehicles: int = _t(ctypes.c_int)
    mGamePhase: int = _t(ctypes.c_ubyte)
    mYellowFlagState: int = _t(ctypes.c_char)
    mSectorFlag: list[int] = _t(ctypes.c_ubyte * 3)
    mStartLight: int = _t(ctypes.c_ubyte)
    mNumRedLights: int = _t(ctypes.c_ubyte)
    mInRealtime: bool = _t(ctypes.c_bool)
    mPlayerName: bytes = _t(ctypes.c_char * 32)
    mPlrFileName: bytes = _t(ctypes.c_char * 64)
    mDarkCloud: float = _t(ctypes.c_double)
    mRaining: float = _t(ctypes.c_double)
    mAmbientTemp: float = _t(ctypes.c_double)
    mTrackTemp: float = _t(ctypes.c_double)
    mWind: LMUVect3 = _t(LMUVect3)
    mMinPathWetness: float = _t(ctypes.c_double)
    mMaxPathWetness: float = _t(ctypes.c_double)
    mGameMode: int = _t(ctypes.c_ubyte)
    mIsPasswordProtected: bool = _t(ctypes.c_bool)
    mServerPort: int = _t(ctypes.c_ushort)
    mServerPublicIP: int = _t(ctypes.c_uint)
    mMaxPlayers: int = _t(ctypes.c_int)
    mServerName: bytes = _t(ctypes.c_char * 32)
    mStartET: float = _t(ctypes.c_float)
    mAvgPathWetness: float = _t(ctypes.c_double)
    mSessionTimeRemaining: float = _t(ctypes.c_float)
    mTimeOfDay: float = _t(ctypes.c_float)
    mIsFixedSetup: bool = _t(ctypes.c_bool)
    mTrackGripLevel: int = _t(ctypes.c_uint8)
    mCloudCoverage: int = _t(ctypes.c_uint8)
    mTrackLimitsStepsPerPenalty: int = _t(ctypes.c_uint8)
    mTrackLimitsStepsPerPoint: int = _t(ctypes.c_uint8)
    mExpansion: list[int] = _t(ctypes.c_ubyte * 187)
    mVehiclePointer: list[int] = _t(ctypes.c_ubyte * 8)


@typedstruct(pack=4)
class LMUApplicationState(ctypes.Structure):
    __slots__ = ()

    mAppWindow: int = _t(ctypes.c_ulonglong)
    mWidth: int = _t(ctypes.c_uint)
    mHeight: int = _t(ctypes.c_uint)
    mRefreshRate: int = _t(ctypes.c_uint)
    mWindowed: int = _t(ctypes.c_uint)
    mOptionsLocation: int = _t(ctypes.c_ubyte)
    mOptionsPage: bytes = _t(ctypes.c_char * 31)
    mExpansion: list[int] = _t(ctypes.c_ubyte * 204)


# SharedMemoryInterface
@typedstruct(pack=4)
class LMUScoringData(ctypes.Structure):
    __slots__ = ()

    scoringInfo: LMUScoringInfo = _t(LMUScoringInfo)
    scoringStreamSize: list[int] = _t(ctypes.c_ubyte * 12)
    vehScoringInfo: list[LMUVehicleScoring] = _t(LMUVehicleScoring * MAX_VEHICLES)
    scoringStream: bytes = _t(ctypes.c_char * 65536)


@typedstruct(pack=4)
class LMUTelemetryData(ctypes.Structure):
    __slots__ = ()

    activeVehicles: int = _t(ctypes.c_uint8)
    playerVehicleIdx: int = _t(ctypes.c_uint8)
    playerHasVehicle: bool = _t(ctypes.c_bool)
    telemInfo: list[LMUVehicleTelemetry] = _t(LMUVehicleTelemetry * MAX_VEHICLES)


@typedstruct(pack=4)
class LMUPathData(ctypes.Structure):
    __slots__ = ()

    userData: bytes = _t(ctypes.c_char * MAX_PATH_LENGTH)
    customVariables: bytes = _t(ctypes.c_char * MAX_PATH_LENGTH)
    stewardResults: bytes = _t(ctypes.c_char * MAX_PATH_LENGTH)
    playerProfile: bytes = _t(ctypes.c_char * MAX_PATH_LENGTH)
    pluginsFolder: bytes = _t(ctypes.c_char * MAX_PATH_LENGTH)


@typedstruct(pack=4)
class LMUEvent(ctypes.Structure):
    __slots__ = ()

    SME_ENTER: int = _t(ctypes.c_uint)
    SME_EXIT: int = _t(ctypes.c_uint)
    SME_STARTUP: int = _t(ctypes.c_uint)
    SME_SHUTDOWN: int = _t(ctypes.c_uint)
    SME_LOAD: int = _t(ctypes.c_uint)
    SME_UNLOAD: int = _t(ctypes.c_uint)
    SME_START_SESSION: int = _t(ctypes.c_uint)
    SME_END_SESSION: int = _t(ctypes.c_uint)
    SME_ENTER_REALTIME: int = _t(ctypes.c_uint)
    SME_EXIT_REALTIME: int = _t(ctypes.c_uint)
    SME_UPDATE_SCORING: int = _t(ctypes.c_uint)
    SME_UPDATE_TELEMETRY: int = _t(ctypes.c_uint)
    SME_INIT_APPLICATION: int = _t(ctypes.c_uint)
    SME_UNINIT_APPLICATION: int = _t(ctypes.c_uint)
    SME_SET_ENVIRONMENT: int = _t(ctypes.c_uint)
    SME_FFB: int = _t(ctypes.c_uint)
    # omit "SME_MAX"


@typedstruct(pack=4)
class LMUGeneric(ctypes.Structure):
    __slots__ = ()

    events: LMUEvent = _t(LMUEvent)
    gameVersion: int = _t(ctypes.c_int)
    FFBTorque: float = _t(ctypes.c_float)
    appInfo: LMUApplicationState = _t(LMUApplicationState)


@typedstruct(pack=4)
class LMUObjectOut(ctypes.Structure):
    __slots__ = ()

    generic: LMUGeneric = _t(LMUGeneric)
    paths: LMUPathData = _t(LMUPathData)
    scoring: LMUScoringData = _t(LMUScoringData)
    telemetry: LMUTelemetryData = _t(LMUTelemetryData)


@typedstruct(pack=4)
class LMULayout(ctypes.Structure):
    __slots__ = ()

    data: LMUObjectOut = _t(LMUObjectOut)
