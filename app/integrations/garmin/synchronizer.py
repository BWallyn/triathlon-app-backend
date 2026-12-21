"""Orchestration de la synchro Garmin : verrou en base, fenêtre incrémentale, budget de temps."""

from __future__ import annotations

import io
import time
import zipfile
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.fit_parser import parse_fit
from app.integrations.garmin.client import GarminClient
from app.integrations.garmin.errors import GarminApiError, GarminError, GarminRateLimitError
from app.integrations.garmin.metrics import PARSERS, parse_heart_rate
from app.integrations.garmin.sleep import SleepRow, parse_sleep_list, sleep_hours
from app.models import Activity, DailyMetric, SleepNight, SyncLog, Wellness

LOCK = "garmin"
LEASE = timedelta(minutes=10)  # au-delà, une synchro "running" est considérée morte (timeout Vercel, crash)
OVERLAP = timedelta(days=3)
FIRST_WINDOW = timedelta(days=30)
TWIN_TOLERANCE = timedelta(seconds=120)
PAGE = 20


CHUNK_DAYS = 14  # si Garmin refuse une plage trop longue (HTTP 400), réduire cette valeur
RANGE_CALLS = (
    ("sommeil", "get_daily_sleep_summaries"),
    ("HRV", "get_daily_hrv_summaries"),
    ("stress", "get_daily_stress"),
    ("pas", "get_daily_steps"),
    ("Body Battery", "get_daily_body_battery"),
)
SLEEP_FIELDS = ("garmin_sleep_id", "start_time", "end_time", "total_s", "deep_s", "light_s", "rem_s", "awake_s",
                "nap_s", "score", "awake_count", "avg_hr", "avg_spo2", "avg_respiration", "avg_stress", "scores")


class SyncAlreadyRunning(Exception):
    pass


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)  # UTC naïf, comme le reste de la base


def is_running(session: Session) -> bool:
    return session.scalar(
        select(SyncLog.id).where(SyncLog.lock_key == LOCK, SyncLog.started_at > _now() - LEASE)
    ) is not None


def _acquire(session: Session, trigger: str) -> SyncLog:
    now = _now()
    for stale in session.scalars(select(SyncLog).where(SyncLog.lock_key == LOCK, SyncLog.started_at <= now - LEASE)):
        stale.status, stale.error, stale.finished_at, stale.lock_key = "error", "Synchro interrompue (bail expiré).", now, None
    session.commit()
    log = SyncLog(started_at=now, trigger=trigger, status="running", lock_key=LOCK, activities_added=0, activities_linked=0)
    session.add(log)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise SyncAlreadyRunning from None
    return log


def _window_start(session: Session, days: int | None) -> datetime:
    if days:
        return _now() - timedelta(days=days)
    last_ok = session.scalar(select(func.max(SyncLog.started_at)).where(SyncLog.status == "ok"))
    return last_ok - OVERLAP if last_ok else _now() - FIRST_WINDOW


def _extract_fit(blob: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".fit")]
        if not names:
            raise ValueError("aucun .fit dans l'archive")
        return z.read(names[0])


def _find_twin(session: Session, p) -> Activity | None:
    """Import manuel de la même séance (octets du FIT différents mais même début et même sport)."""
    return session.scalars(
        select(Activity).where(
            Activity.garmin_activity_id.is_(None),
            Activity.sport == p.sport,
            Activity.start_time.between(p.start_time - TWIN_TOLERANCE, p.start_time + TWIN_TOLERANCE),
        )
    ).first()


def _import_one(session: Session, client: GarminClient, log: SyncLog, item) -> str | None:
    """Importe une activité. Renvoie un message d'erreur (non bloquant) ou None."""
    gid = item.get("activityId") if isinstance(item, dict) else None
    if not isinstance(gid, int):
        return "activité sans activityId (voir scripts.garmin_probe)"
    if session.scalar(select(Activity.id).where(Activity.garmin_activity_id == gid)) is not None:
        return None  # déjà connue
    try:
        blob = client.download_activity(gid)
    except GarminRateLimitError:
        raise
    except GarminApiError as e:
        return f"{gid} : {e}"
    try:
        parsed = parse_fit(_extract_fit(blob))
    except Exception as e:  # noqa: BLE001 - zip/fitdecode lèvent des types variés
        return f"{gid} : FIT illisible ({type(e).__name__})"

    for i, p in enumerate(parsed):
        existing = session.scalar(select(Activity).where(Activity.file_hash == p.file_hash)) or (
            _find_twin(session, p) if i == 0 else None
        )
        if existing is not None:
            if i == 0 and existing.garmin_activity_id is None:
                existing.garmin_activity_id = gid
                log.activities_linked += 1
            continue
        # Un seul ID Garmin par activité : on le donne à la 1re session du fichier (multisport).
        session.add(Activity(**p.__dict__, garmin_activity_id=gid if i == 0 else None))
        log.activities_added += 1
    session.commit()
    return None


def _sync_activities(session, client, log, since: datetime, deadline: float) -> tuple[bool, list[str]]:
    errors: list[str] = []
    start, end = 0, date.today() + timedelta(days=1)
    while True:
        page = client.search_activities(start=start, limit=PAGE, start_date=since.date(), end_date=end)
        if not isinstance(page, list):
            raise GarminApiError("Liste d'activités inattendue : relance scripts.garmin_probe.")
        for item in page:
            if time.monotonic() > deadline:
                return False, errors
            if (err := _import_one(session, client, log, item)) is not None:
                errors.append(err)
        if len(page) < PAGE:
            return True, errors
        start += PAGE


def _chunks(first: date, last: date):
    start = first
    while start <= last:
        end = min(start + timedelta(days=CHUNK_DAYS - 1), last)
        yield start, end
        start = end + timedelta(days=1)


def _daily_start(session: Session, since: date) -> tuple[date, date | None]:
    """Reprend après la dernière plage déjà couverte (moins la marge) ; sinon repart de `since`.
    Renvoie (jour de départ, début de la plage déjà couverte à hériter)."""
    last = session.scalars(
        select(SyncLog).where(SyncLog.daily_through.is_not(None)).order_by(SyncLog.id.desc())
    ).first()
    if last is not None and last.daily_from <= since:
        return max(since, last.daily_through - OVERLAP), last.daily_from
    return since, None


def _fill(w: Wellness, field: str, new, old) -> None:
    """Copie une valeur Garmin dans `wellness` sans écraser une saisie manuelle : on écrit si la case est vide
    ou si elle contient encore la dernière valeur copiée depuis Garmin."""
    if new is None:
        return
    cur = getattr(w, field)
    if cur is None or (old is not None and cur == old):
        setattr(w, field, new)


def _apply_day(session: Session, day: date, fields: dict, sleep: SleepRow | None) -> None:
    now = _now()
    dm, sl = session.get(DailyMetric, day), session.get(SleepNight, day)
    old = {  # ce que la synchro avait copié vers `wellness` la fois précédente
        "resting_hr": dm.resting_hr if dm else None,
        "hrv_ms": dm.hrv_last_night if dm else None,
        "hrv_avg7_ms": dm.hrv_weekly_avg if dm else None,
        "sleep_hours": sleep_hours(sl.total_s) if sl else None,
    }
    if any(v is not None for v in fields.values()):
        dm = dm or DailyMetric(day=day)
        for k, v in fields.items():
            if v is not None:
                setattr(dm, k, v)
        dm.updated_at = now
        session.add(dm)
    if sleep is not None:
        sl = sl or SleepNight(day=day)
        for k in SLEEP_FIELDS:
            setattr(sl, k, getattr(sleep, k))
        sl.updated_at = now
        session.add(sl)
    new = {
        "resting_hr": fields.get("resting_hr"),
        "hrv_ms": fields.get("hrv_last_night"),
        "hrv_avg7_ms": fields.get("hrv_weekly_avg"),
        "sleep_hours": sleep_hours(sleep.total_s) if sleep else None,
    }
    if any(v is not None for v in new.values()):
        w = session.get(Wellness, day)
        if w is None:
            w = Wellness(day=day)
            session.add(w)
        for f, v in new.items():
            _fill(w, f, v, old[f])


def _fetch_ranges(client, first: date, last: date, sleeps: dict, fields: dict, errors: list[str]) -> None:
    for name, method in RANGE_CALLS:
        try:
            payload = getattr(client, method)(first, last)
            if name == "sommeil":
                for row in parse_sleep_list(payload):
                    sleeps[row.day] = row
            else:
                for d, f in PARSERS[name](payload).items():
                    fields[d].update(f)
        except GarminRateLimitError:
            raise
        except GarminApiError as e:
            if e.status_code != 404:  # 404 = pas de donnée sur la période
                errors.append(f"{name} {first}→{last} : {e}")


def _fetch_heart_rate(session, client, first: date, last: date, today: date, fields: dict,
                      errors: list[str], deadline: float) -> bool:
    """FC au repos : 1 appel par jour. Les jours anciens déjà complets sont sautés (reprise après budget épuisé)."""
    day = first
    while day <= last:
        if time.monotonic() > deadline:
            return False
        known = session.get(DailyMetric, day)
        if not (known is not None and known.resting_hr is not None and day < today - OVERLAP):
            try:
                for d, f in parse_heart_rate(client.get_daily_heart_rate(day)).items():
                    fields[d].update(f)
            except GarminRateLimitError:
                raise
            except GarminApiError as e:
                if e.status_code != 404:
                    errors.append(f"FC {day} : {e}")
        day += timedelta(days=1)
    return True


def _sync_daily(session, client, log: SyncLog, since: date, today: date, deadline: float) -> tuple[bool, list[str]]:
    start, inherited_from = _daily_start(session, since)
    errors: list[str] = []
    sleep_days_seen: set[date] = set()
    metric_days_seen: set[date] = set()
    for first, last in _chunks(start, today):  # du plus ancien au plus récent : le point de reprise est contigu
        if time.monotonic() > deadline:
            return False, errors
        sleeps: dict[date, SleepRow] = {}
        fields: dict[date, dict] = defaultdict(dict)
        chunk_errors: list[str] = []
        limit, complete = None, False
        try:
            _fetch_ranges(client, first, last, sleeps, fields, chunk_errors)
            complete = _fetch_heart_rate(session, client, first, last, today, fields, chunk_errors, deadline)
        except GarminRateLimitError as e:
            limit = e
        for d in sorted(set(sleeps) | set(fields)):
            _apply_day(session, d, fields.get(d, {}), sleeps.get(d))
        sleep_days_seen.update(sleeps)
        metric_days_seen.update(fields)
        log.sleep_days = len(sleep_days_seen)
        log.metric_days = len(metric_days_seen)
        chunk_ok = complete and not chunk_errors and limit is None
        if chunk_ok:  # le point de reprise n'avance que sur une plage complète et sans erreur
            log.daily_from = log.daily_from or inherited_from or first
            log.daily_through = last
        session.commit()
        errors += chunk_errors
        if limit is not None:
            raise limit
        if not chunk_ok:
            return False, errors
    return True, errors


def run_sync(session: Session, client: GarminClient, *, trigger: str, budget_s: float, days: int | None = None) -> SyncLog:
    log = _acquire(session, trigger)
    log_id = log.id
    deadline = time.monotonic() + budget_s
    status, error = "ok", None
    try:
        since = _window_start(session, days)
        complete, errors = _sync_activities(session, client, log, since, deadline)
        if complete:
            complete, daily_errors = _sync_daily(session, client, log, since.date(), _now().date(), deadline)
            errors += daily_errors
        if not complete:
            status, error = "partial", "Budget de temps atteint : la prochaine synchro reprendra."
        if errors:
            status = "partial"
            error = " | ".join(([error] if error else []) + errors[:3])
    except GarminRateLimitError as e:
        session.rollback()
        status, error = "partial", f"Limite de débit Garmin (réessayer dans {e.retry_after or '?'} s)."
    except GarminError as e:
        session.rollback()
        status, error = "error", str(e)
    except Exception as e:  # noqa: BLE001 - on libère toujours le verrou
        session.rollback()
        status, error = "error", f"Erreur interne ({type(e).__name__})."

    log = session.get(SyncLog, log_id)
    log.status, log.error, log.finished_at, log.lock_key = status, error, _now(), None
    session.commit()
    return log
