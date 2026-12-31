from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.nutrition.models import (
    FoodItem,  # noqa: F401  (table connue d'Alembic)
)


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime, index=True)  # UTC
    sport: Mapped[str] = mapped_column(String(16))  # swim | bike | run | other
    sub_sport: Mapped[str | None] = mapped_column(String(48), nullable=True)
    indoor: Mapped[bool] = mapped_column(Boolean, default=False)
    duration_s: Mapped[float] = mapped_column(Float)
    distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    ascent_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_power: Mapped[float | None] = mapped_column(Float, nullable=True)
    norm_power: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Découplage cardiaque (%), 1re vs 2e moitié ; None si séance trop courte / données absentes
    decoupling_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    decoupling_basis: Mapped[str | None] = mapped_column(String(8), nullable=True)  # power | speed
    # Plus long plateau de FC identique (s) : capteur suspect ; None = rien détecté ou non analysé
    hr_frozen_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Saisis par l'athlète
    rpe: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    garmin_activity_id: Mapped[int | None] = mapped_column(BigInteger, unique=True, index=True, nullable=True)  # None = import manuel


class Wellness(Base):
    __tablename__ = "wellness"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    resting_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    hrv_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    sleep_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    body_battery: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Subjective scores (1-5) : 1 = really bad, 5 = very good
    motivation: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 5 = very motivated
    soreness: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 5 = very sore
    sleep_quality: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 5 = excellent
    fatigue: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 5 = very tired
    stress: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 5 = very stressed
    hrv_avg7_ms: Mapped[float | None] = mapped_column(Float, nullable=True)  # Garmin 7-day rolling avg (CSV import only)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class AthleteSettings(Base):
    """Une seule ligne (id=1). Tout est nullable : rien n'est supposé."""

    __tablename__ = "athlete_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    hr_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    hr_rest: Mapped[float | None] = mapped_column(Float, nullable=True)
    lthr: Mapped[float | None] = mapped_column(Float, nullable=True)  # FC au seuil
    trimp_b: Mapped[float | None] = mapped_column(Float, nullable=True)  # coefficient de Banister
    ftp_w: Mapped[float | None] = mapped_column(Float, nullable=True)  # home trainer (capteur)


class Race(Base):
    """Une course du plan (saisie par l'athlète, rien n'est pré-rempli)."""

    __tablename__ = "races"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    race_date: Mapped[date] = mapped_column(Date, index=True)
    distance: Mapped[str | None] = mapped_column(String(60), nullable=True)  # texte libre (« M », « 70.3 »…)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_main: Mapped[bool] = mapped_column(Boolean, default=False)  # Is this the main race of the season?


class Phase(Base):
    """Une phase de préparation (base, spécifique, affûtage…) sur un intervalle de dates."""

    __tablename__ = "phases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    start_day: Mapped[date] = mapped_column(Date, index=True)
    end_day: Mapped[date] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class PlannedWorkout(Base):
    """Une séance planifiée, avec ses objectifs et son origine."""

    __tablename__ = "planned_workouts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    sport: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(120))

    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_duration_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    target_distance_m: Mapped[float | None] = mapped_column(Float, nullable=True)

    intensity: Mapped[str | None] = mapped_column(String(24), nullable=True)
    objective: Mapped[str | None] = mapped_column(String(200), nullable=True)

    priority: Mapped[str] = mapped_column(
        String(16), default="normal", server_default="normal"
    )
    source: Mapped[str] = mapped_column(
        String(16), default="personal", server_default="personal"
    )
    status: Mapped[str] = mapped_column(
        String(16), default="planned", server_default="planned"
    )

    phase_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("phases.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )


class SyncLog(Base):
    """Historique des synchros Garmin. `lock_key` vaut "garmin" tant que la synchro tourne, NULL ensuite :
    l'index unique empêche deux synchros simultanées (même entre instances serverless)."""

    __tablename__ = "sync_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime)  # UTC
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    trigger: Mapped[str] = mapped_column(String(16))  # manual | cron
    status: Mapped[str] = mapped_column(String(16))  # running | ok | partial | error
    lock_key: Mapped[str | None] = mapped_column(String(16), unique=True, index=True, nullable=True)
    activities_added: Mapped[int] = mapped_column(Integer, default=0)
    activities_linked: Mapped[int] = mapped_column(Integer, default=0)  # imports manuels rattachés à leur ID Garmin
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sleep_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    metric_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    daily_from: Mapped[date | None] = mapped_column(Date, nullable=True)  # plage quotidienne couverte par les synchros
    daily_through: Mapped[date | None] = mapped_column(Date, nullable=True)


class SleepNight(Base):
    """Une nuit Garmin, indexée par le jour du réveil (calendarDate)."""

    __tablename__ = "sleep"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    garmin_sleep_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    start_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # UTC
    end_time: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # UTC
    total_s: Mapped[int] = mapped_column(Integer)
    deep_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    light_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    rem_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    awake_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    nap_s: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    awake_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    avg_hr: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_spo2: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_respiration: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_stress: Mapped[float | None] = mapped_column(Float, nullable=True)
    scores: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # sleepScores brut
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class DailyMetric(Base):
    """Métriques quotidiennes Garmin (hors calories). Les durées de stress sont en unité Garmin brute."""

    __tablename__ = "daily_metrics"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    resting_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_hr: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hrv_last_night: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hrv_weekly_avg: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hrv_5min_high: Mapped[int | None] = mapped_column(Integer, nullable=True)
    hrv_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    stress_avg: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_high: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_medium: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_low: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stress_rest: Mapped[int | None] = mapped_column(Integer, nullable=True)
    steps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    step_goal: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bb_charged: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bb_drained: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime)


class WithingsToken(Base):
    """Une seule ligne (id=1). Tokens chiffrés (Fernet) et état de la synchro."""

    __tablename__ = "withings_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    userid: Mapped[str] = mapped_column(String(32))
    access_token: Mapped[str] = mapped_column(Text)
    refresh_token: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime)  # UTC
    synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # UTC
    last_added: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class BodyMeasurement(Base):
    """Une pesée Withings (id = grpid). Poids mesuré, composition estimée par impédance."""

    __tablename__ = "body_measurements"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    day: Mapped[date] = mapped_column(Date, index=True)  # jour local
    measured_at: Mapped[datetime] = mapped_column(DateTime)  # UTC
    weight_kg: Mapped[float] = mapped_column(Float)
    fat_free_mass_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    fat_ratio_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    fat_mass_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    muscle_mass_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    hydration_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    bone_mass_kg: Mapped[float | None] = mapped_column(Float, nullable=True)


class WorkoutActivityMatch(Base):
    """Lien validé entre une séance planifiée et une activité réalisée."""

    __tablename__ = "workout_activity_matches"
    __table_args__ = (
        UniqueConstraint(
            "planned_workout_id",
            "activity_id",
            name="uq_workout_activity_pair",
        ),
        CheckConstraint(
            "method IN ('automatic', 'manual')",
            name="ck_workout_match_method",
        ),
        CheckConstraint(
            "status IN ('confirmed', 'rejected')",
            name="ck_workout_match_status",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_workout_match_confidence",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    planned_workout_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("planned_workouts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    activity_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("activities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    method: Mapped[str] = mapped_column(String(16), nullable=False)  # automatic | manual
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="confirmed", server_default="confirmed"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class PerformanceTest(Base):
    """A recorded performance test and its calculated reference."""

    __tablename__ = "performance_tests"
    __table_args__ = (
        CheckConstraint(
            "sport IN ('run', 'bike', 'swim')",
            name="ck_performance_tests_sport",
        ),
        CheckConstraint(
            "test_type IN ('run_vma', 'run_lthr', 'bike_ftp', 'swim_css')",
            name="ck_performance_tests_type",
        ),
        CheckConstraint(
            "source IN ('coach', 'club', 'personal')",
            name="ck_performance_tests_source",
        ),
        CheckConstraint(
            "reference_value > 0",
            name="ck_performance_tests_reference_positive",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sport: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    test_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    protocol: Mapped[str] = mapped_column(String(24), nullable=False)
    test_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    raw_results: Mapped[dict] = mapped_column(JSON, nullable=False)
    reference_value: Mapped[float] = mapped_column(Float, nullable=False)
    reference_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_validated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    validated_at: Mapped[datetime | None] = mapped_column(
        DateTime, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )


class TrainingZoneSet(Base):
    """A versioned set of training zones generated from a validated test."""

    __tablename__ = "training_zone_sets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    test_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("performance_tests.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    test_type: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    reference_value: Mapped[float] = mapped_column(Float, nullable=False)
    reference_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    calculation_method: Mapped[str] = mapped_column(String(120), nullable=False)
    calculation_version: Mapped[str] = mapped_column(String(16), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false", index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=datetime.utcnow
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TrainingZone(Base):
    """A calculated or manually overridden zone within a zone set."""

    __tablename__ = "training_zones"
    __table_args__ = (
        UniqueConstraint("zone_set_id", "code", name="uq_training_zone_set_code"),
        CheckConstraint(
            "origin IN ('calculated', 'manual')",
            name="ck_training_zones_origin",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    zone_set_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("training_zone_sets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    code: Mapped[str] = mapped_column(String(8), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)
    lower_bound: Mapped[float | None] = mapped_column(Float, nullable=True)
    upper_bound: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(16), nullable=False)
    calculated_lower_bound: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    calculated_upper_bound: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    origin: Mapped[str] = mapped_column(
        String(16), nullable=False, default="calculated", server_default="calculated"
    )
    override_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
