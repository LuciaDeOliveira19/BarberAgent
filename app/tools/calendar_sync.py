"""
Tool: calendar_sync
Synchronizes appointments from the scheduling system with Google Calendar.

Authentication strategy: Service Account (no user interaction required).
Each barber's calendar must be shared with the Service Account email.

Required environment variables (see README):
    GOOGLE_SERVICE_ACCOUNT_FILE  — path to the Service Account .json file
    GOOGLE_CALENDAR_IDS          — JSON: {"juan": "juan@barbershop.com", "ana": "ana@barbershop.com", ...}
                                   Also accepts a single universal calendar_id via GOOGLE_CALENDAR_ID.

Public functions:
    create_calendar_event(appointment_id, barber_id, client_name, start_dt, end_dt) -> str | None
    update_calendar_event(event_id, new_start_dt, new_end_dt) -> bool
    delete_calendar_event(event_id, barber_id) -> bool
    get_calendar_events(barber_id, date) -> list[dict]
"""

import json
import logging
import os
from datetime import datetime
from typing import Optional

_log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration helpers
# ---------------------------------------------------------------------------

def _service_account_file() -> Optional[str]:
    return os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE")


def _calendar_id_for(barber_id: str) -> Optional[str]:
    """Return the Google Calendar ID configured for this barber, or the global fallback."""
    raw = os.getenv("GOOGLE_CALENDAR_IDS")
    if raw:
        try:
            mapping = json.loads(raw)
            if barber_id and barber_id.lower() in mapping:
                return mapping[barber_id.lower()]
        except json.JSONDecodeError:
            _log.warning("GOOGLE_CALENDAR_IDS is not valid JSON — falling back to GOOGLE_CALENDAR_ID")
    return os.getenv("GOOGLE_CALENDAR_ID")


def _is_configured() -> bool:
    return bool(_service_account_file() and os.path.isfile(_service_account_file()))


# ---------------------------------------------------------------------------
# Auth / client
# ---------------------------------------------------------------------------

def _build_service():
    """
    Build and return an authenticated Google Calendar API service object.
    Raises RuntimeError if credentials are not configured.
    """
    sa_file = _service_account_file()
    if not sa_file or not os.path.isfile(sa_file):
        raise RuntimeError(
            "Google Calendar not configured. "
            "Set GOOGLE_SERVICE_ACCOUNT_FILE in your .env pointing to the Service Account JSON file."
        )
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Google Calendar dependencies not found. "
            "Run: pip install google-api-python-client google-auth"
        ) from exc

    SCOPES = ["https://www.googleapis.com/auth/calendar"]
    creds = service_account.Credentials.from_service_account_file(sa_file, scopes=SCOPES)
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _local_tz() -> str:
    """Return the configured local timezone name."""
    return os.getenv("TIMEZONE", "America/Montevideo")


def _to_rfc3339(dt: datetime) -> str:
    """Return datetime as ISO string without timezone conversion (local time)."""
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_calendar_event(
    appointment_id: str,
    barber_id: str,
    client_name: str,
    start_dt: datetime,
    end_dt: datetime,
    description: str = "",
) -> Optional[str]:
    """
    Creates an event in the barber's calendar.

    Returns:
        The Google Calendar event `id`, or None if the integration is not
        configured or creation fails (the appointment was already saved in
        SQLite — the calendar error is non-blocking).
    """
    if not _is_configured():
        _log.info("calendar_sync: not configured, skipping create_calendar_event")
        return None

    calendar_id = _calendar_id_for(barber_id)
    if not calendar_id:
        _log.warning("calendar_sync: no calendar_id for barber_id=%s", barber_id)
        return None

    event_body = {
        "summary": client_name,
        "description": description or f"Barber: {barber_id}\nAppointment ID: {appointment_id}",
        "start": {"dateTime": _to_rfc3339(start_dt), "timeZone": _local_tz()},
        "end":   {"dateTime": _to_rfc3339(end_dt),   "timeZone": _local_tz()},
        "extendedProperties": {
            "private": {
                "appointment_id": appointment_id,
                "barber_id": barber_id,
            }
        },
    }
    try:
        service = _build_service()
        created = service.events().insert(calendarId=calendar_id, body=event_body).execute()
        _log.info("calendar_sync: event created id=%s for appointment %s", created.get("id"), appointment_id)
        return created.get("id")
    except Exception as exc:
        _log.warning("calendar_sync: create_calendar_event failed — %s", exc)
        return None


def update_calendar_event(
    event_id: str,
    barber_id: str,
    new_start_dt: datetime,
    new_end_dt: datetime,
) -> bool:
    """
    Updates the start/end time of an existing event.

    Returns:
        True if the update was successful, False otherwise.
    """
    if not _is_configured():
        _log.info("calendar_sync: not configured, skipping update_calendar_event")
        return False

    calendar_id = _calendar_id_for(barber_id)
    if not calendar_id:
        _log.warning("calendar_sync: no calendar_id for barber_id=%s", barber_id)
        return False

    try:
        service = _build_service()
        # Fetch current event to preserve other fields (summary, description, etc.)
        current = service.events().get(calendarId=calendar_id, eventId=event_id).execute()
        current["start"] = {"dateTime": _to_rfc3339(new_start_dt), "timeZone": _local_tz()}
        current["end"]   = {"dateTime": _to_rfc3339(new_end_dt),   "timeZone": _local_tz()}
        service.events().update(calendarId=calendar_id, eventId=event_id, body=current).execute()
        _log.info("calendar_sync: event %s updated", event_id)
        return True
    except Exception as exc:
        _log.warning("calendar_sync: update_calendar_event failed — %s", exc)
        return False


def delete_calendar_event(event_id: str, barber_id: str) -> bool:
    """
    Deletes an event from the calendar (used when an appointment is cancelled).

    Returns:
        True if deleted, False otherwise.
    """
    if not _is_configured():
        _log.info("calendar_sync: not configured, skipping delete_calendar_event")
        return False

    calendar_id = _calendar_id_for(barber_id)
    if not calendar_id:
        _log.warning("calendar_sync: no calendar_id for barber_id=%s", barber_id)
        return False

    try:
        service = _build_service()
        service.events().delete(calendarId=calendar_id, eventId=event_id).execute()
        _log.info("calendar_sync: event %s deleted", event_id)
        return True
    except Exception as exc:
        _log.warning("calendar_sync: delete_calendar_event failed — %s", exc)
        return False


def get_calendar_events(barber_id: str, date: datetime) -> list:
    """
    Returns the calendar events for a barber on a specific date.
    Useful for cross-checking availability with events created manually outside the system.

    Returns:
        List of dicts with keys: id, summary, start, end.
        Empty list if the integration is not configured.
    """
    if not _is_configured():
        return []

    calendar_id = _calendar_id_for(barber_id)
    if not calendar_id:
        return []

    day_start = date.replace(hour=0,  minute=0,  second=0,  microsecond=0)
    day_end   = date.replace(hour=23, minute=59, second=59, microsecond=0)

    try:
        service = _build_service()
        result = service.events().list(
            calendarId=calendar_id,
            timeMin=_to_rfc3339(day_start),
            timeMax=_to_rfc3339(day_end),
            singleEvents=True,
            orderBy="startTime",
        ).execute()
        events = result.get("items", [])
        return [
            {
                "id":      e.get("id"),
                "summary": e.get("summary", ""),
                "start":   e.get("start", {}).get("dateTime"),
                "end":     e.get("end",   {}).get("dateTime"),
            }
            for e in events
        ]
    except Exception as exc:
        _log.warning("calendar_sync: get_calendar_events failed — %s", exc)
        return []
