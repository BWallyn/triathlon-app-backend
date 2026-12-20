from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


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
    # Saisis par l'athlète
    rpe: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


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
    """Une séance prévue : jour, sport et titre libre."""

    __tablename__ = "planned_workouts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    sport: Mapped[str] = mapped_column(String(16))  # swim | bike | run | other
    title: Mapped[str] = mapped_column(String(120))
