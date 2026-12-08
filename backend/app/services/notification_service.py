"""Persistent saved-event reminders. Invoke only from a dedicated worker."""
from datetime import datetime, timedelta, timezone
<<<<<<< HEAD

from sqlalchemy import exists, select, update, func
from sqlalchemy.exc import IntegrityError

from app.models.core import Preference, SavedItem, User
=======
from email.message import EmailMessage
import hashlib
import uuid
from urllib.parse import urlsplit

from sqlalchemy import exists, select, update, func
from sqlalchemy.exc import IntegrityError
from pydantic import EmailStr, HttpUrl, TypeAdapter

from app.models.core import Notification, Preference, SavedItem, User
>>>>>>> origin/develop
from app.models.email_delivery import EmailDelivery
from app.models.hackathon import Hackathon
from app.services.email_service import render_message, send_message

KINDS = {"registration": "registration_deadline", "upcoming": "start_date"}
MAX_ATTEMPTS = 3
<<<<<<< HEAD
=======
SAVED_ALERT_CATEGORIES = frozenset({"jobs", "internships", "investors"})
SAVED_ALERT_CHANNELS = {
    "email": "email_saved_search_alerts",
    "in_app": "in_app_saved_search_alerts",
}
SAVED_ALERT_FREQUENCIES = {"daily": timedelta(days=1), "weekly": timedelta(days=7)}
>>>>>>> origin/develop


def utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Worker time must be timezone-aware")
    return value.astimezone(timezone.utc).replace(tzinfo=None)


<<<<<<< HEAD
=======
def _saved_alert_delivery_key(channel: str, category: str, entity_id: str, alert_id: str) -> str:
    identity = "\0".join((category, entity_id, alert_id)).encode("utf-8")
    digest = hashlib.sha256(identity).hexdigest()
    return f"saved_alert_delivery:{channel}:{digest}"


def _within_frequency_window(value: str | None, cutoff: datetime, current: datetime) -> bool:
    if not value:
        return False
    state, separator, timestamp = value.partition(":")
    if not separator or state not in {"reserved", "accepted", "unknown"}:
        return False
    try:
        when = utc(datetime.fromisoformat(timestamp))
    except (TypeError, ValueError):
        return False
    return cutoff <= when <= current


def _lock_saved_alert_user(db, user_id):
    """Serialize cap checks for one user across concurrent worker processes."""
    connection = db.connection()
    if connection.dialect.name == "sqlite":
        driver = connection.connection.driver_connection
        if not driver.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        statement = select(User).where(User.id == user_id).execution_options(populate_existing=True)
    else:
        statement = select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True)
    return db.scalar(statement)


def _render_saved_alert_email(config, user, title: str, message_text: str, url: str | None) -> EmailMessage:
    if any(ord(char) < 32 or ord(char) == 127 for char in str(user.email) + title + str(config.EMAIL_FROM)):
        raise ValueError("Invalid email header")
    recipient = str(TypeAdapter(EmailStr).validate_python(user.email))
    if url is not None:
        if not isinstance(url, str) or any(ord(char) <= 32 or ord(char) == 127 for char in url):
            raise ValueError("Invalid alert link")
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
            raise ValueError("Invalid alert link")
        TypeAdapter(HttpUrl).validate_python(url)

    email = EmailMessage()
    email["From"] = str(config.EMAIL_FROM)
    email["To"] = recipient
    email["Subject"] = f"Saved search alert: {title}"
    body = f"{title}\n\n{message_text}"
    if url:
        body += f"\n\nView details: {url}"
    email.set_content(body)
    return email


def dispatch_saved_search_alert(
    db,
    config,
    now: datetime,
    *,
    user_id,
    category: str,
    entity_id: str,
    alert_id: str,
    title: str,
    message: str,
    url: str | None = None,
) -> dict[str, str]:
    """Deliver one saved-item alert through opted-in channels, at most once.

    A category is subscribed when the user still has the matched item bookmarked.
    The daily/weekly cap is one alert per channel and user across these categories.
    Delivery claims live in Preference rows so duplicate workers and restarts use
    the same durable deduplication and frequency history without a new table.
    """
    current = utc(now)
    if db.new or db.dirty or db.deleted:
        raise ValueError("Use a dedicated clean worker session")
    if category not in SAVED_ALERT_CATEGORIES:
        raise ValueError("Unsupported saved alert category")
    if not isinstance(entity_id, str) or not 1 <= len(entity_id) <= 77:
        raise ValueError("entity_id must contain 1..77 characters")
    if not isinstance(alert_id, str) or not alert_id or len(alert_id) > 500:
        raise ValueError("alert_id must contain 1..500 characters")
    if not isinstance(title, str) or not title or len(title) > 200:
        raise ValueError("title must contain 1..200 characters")
    if not isinstance(message, str) or not message or len(message) > 1000:
        raise ValueError("message must contain 1..1000 characters")
    if any(ord(char) < 32 or ord(char) == 127 for char in title):
        raise ValueError("title cannot contain control characters")

    user = _lock_saved_alert_user(db, user_id)
    if user is None or user.status != "active":
        db.rollback()
        return {"user": "ineligible"}

    bookmark_key = f"saved_item:{category}:{entity_id}"
    bookmarked = db.scalar(select(Preference.id).where(
        Preference.user_id == user.id,
        Preference.key == bookmark_key,
        Preference.value == "true",
    ))
    if bookmarked is None:
        db.rollback()
        return {"category": "unsubscribed"}

    preference_keys = [*SAVED_ALERT_CHANNELS.values(), "saved_search_alert_frequency"]
    preferences = dict(db.execute(select(Preference.key, Preference.value).where(
        Preference.user_id == user.id, Preference.key.in_(preference_keys),
    )).all())
    frequency = preferences.get("saved_search_alert_frequency", "daily")
    if frequency not in SAVED_ALERT_FREQUENCIES:
        db.rollback()
        return {"frequency": "invalid"}
    window = SAVED_ALERT_FREQUENCIES[frequency]
    timestamp = current.replace(tzinfo=timezone.utc).isoformat()
    outcomes: dict[str, str] = {}

    for channel, preference_key in SAVED_ALERT_CHANNELS.items():
        if preferences.get(preference_key) != "true":
            outcomes[channel] = "opted_out"
            continue
        if channel == "email" and config.EMAIL_MODE != "enabled":
            outcomes[channel] = config.EMAIL_MODE
            continue

        delivery_key = _saved_alert_delivery_key(channel, category, entity_id, alert_id)
        if db.scalar(select(Preference.id).where(
                Preference.user_id == user.id, Preference.key == delivery_key)) is not None:
            outcomes[channel] = "duplicate"
            continue

        history_prefix = f"saved_alert_delivery:{channel}:"
        cutoff = current - window
        prior = db.scalars(select(Preference.value).where(
            Preference.user_id == user.id, Preference.key.startswith(history_prefix),
        )).all()
        if any(_within_frequency_window(value, cutoff, current) for value in prior):
            outcomes[channel] = "frequency_capped"
            continue

        marker = Preference(user_id=user.id, key=delivery_key, value=f"reserved:{timestamp}")
        if channel == "in_app":
            notification_id = uuid.uuid5(uuid.NAMESPACE_URL, delivery_key)
            try:
                with db.begin_nested():
                    db.add(marker)
                    db.add(Notification(id=notification_id, user_id=user.id, title=title, message=message))
                    db.flush()
                marker.value = f"accepted:{timestamp}"
                db.commit()
                outcomes[channel] = "accepted"
            except IntegrityError:
                outcomes[channel] = "duplicate"
            continue

        try:
            with db.begin_nested():
                db.add(marker)
                db.flush()
            db.commit()
        except IntegrityError:
            outcomes[channel] = "duplicate"
            continue

        try:
            email = _render_saved_alert_email(config, user, title, message, url)
            outcome = send_message(config, email)
        except Exception:
            outcome = "render_error"
        marker.value = f"{outcome if outcome in ('accepted', 'unknown') else 'failed'}:{timestamp}"
        db.commit()
        outcomes[channel] = outcome

    db.commit()
    return outcomes


>>>>>>> origin/develop
def opted_in(db, user_id, kind):
    # No existing preference meaning is changed. New email keys require explicit opt-in.
    values = dict(db.execute(select(Preference.key, Preference.value).where(
        Preference.user_id == user_id,
        Preference.key.in_(["email_reminders", f"email_{kind}_reminders"]),
    )).all())
    return values.get("email_reminders") == "true" and values.get(f"email_{kind}_reminders", "true") == "true"


def eligible(db, delivery):
    user = db.get(User, delivery.user_id)
    event = db.get(Hackathon, delivery.hackathon_id)
    saved = db.scalar(select(SavedItem.id).where(
        SavedItem.user_id == delivery.user_id, SavedItem.hackathon_id == delivery.hackathon_id,
    ))
    return (user is not None and user.status == "active" and event is not None and saved is not None
            and opted_in(db, user.id, delivery.kind)
            and "Date precision: day" not in (event.description or "")
            and getattr(event, KINDS[delivery.kind]) == delivery.event_at), user, event


def enqueue_due(db, now: datetime, batch_size: int = 100) -> int:
    """Queue at most batch_size upcoming reminders, within 24 hours of event time.

    Owns commits; use a dedicated clean session, never a request/caller transaction.
    """
    current = utc(now)
    if db.new or db.dirty or db.deleted:
        raise ValueError("Use a dedicated clean worker session")
    if not 1 <= batch_size <= 1000:
        raise ValueError("batch_size must be between 1 and 1000")
    # SQLite cannot safely upgrade simultaneous read transactions to writers.
    # Serialize enqueue transactions there; PostgreSQL uses the unique constraint.
    connection = db.connection()
    if connection.dialect.name == "sqlite" and not connection.connection.driver_connection.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    count = 0
    for kind, field in KINDS.items():
        remaining = batch_size - count
        if not remaining:
            break
        column = getattr(Hackathon, field)
        already = exists(select(EmailDelivery.id).where(
            EmailDelivery.user_id == User.id, EmailDelivery.hackathon_id == Hackathon.id,
            EmailDelivery.kind == kind, EmailDelivery.event_at == column,
        ))
        consent = exists(select(Preference.id).where(
            Preference.user_id == User.id, Preference.key == "email_reminders", Preference.value == "true",
        ))
        opted_out = exists(select(Preference.id).where(
            Preference.user_id == User.id, Preference.key == f"email_{kind}_reminders",
            (Preference.value != "true") | Preference.value.is_(None),
        ))
        rows = db.execute(select(User.id, Hackathon.id, column).select_from(SavedItem)
            .join(User, User.id == SavedItem.user_id).join(Hackathon, Hackathon.id == SavedItem.hackathon_id)
            .where(User.status == "active", consent, ~opted_out, ~already,
                   ~func.coalesce(Hackathon.description, "").contains("Date precision: day"),
                   column > current, column <= current + timedelta(hours=24))
            .order_by(column, Hackathon.id, User.id).limit(remaining)).all()
        for user_id, event_id, event_at in rows:
            try:
                with db.begin_nested():
                    db.add(EmailDelivery(user_id=user_id, hackathon_id=event_id, kind=kind,
                                         event_at=event_at, next_attempt_at=current))
                    db.flush()
                count += 1
            except IntegrityError:
                # Another enqueuer won the unique reminder constraint.
                pass
    db.commit()
    return count


def claim(db, delivery_id, current):
    """Compare-and-swap claim; commit before SMTP, no lease that permits overlap."""
    result = db.execute(update(EmailDelivery).where(
        EmailDelivery.id == delivery_id, EmailDelivery.status.in_(["pending", "retry"]),
        EmailDelivery.next_attempt_at <= current, EmailDelivery.attempts < MAX_ATTEMPTS,
    ).values(status="sending", claimed_at=current, attempts=EmailDelivery.attempts + 1))
    db.commit()
    return result.rowcount == 1


def dispatch_due(db, config, now: datetime, batch_size: int = 100, *, clock=None):
    current = utc(now)
    if db.new or db.dirty or db.deleted:
        raise ValueError("Use a dedicated clean worker session")
    if not 1 <= batch_size <= 1000:
        raise ValueError("batch_size must be between 1 and 1000")
    if config.EMAIL_MODE != "enabled":
        return {config.EMAIL_MODE: 0}  # no claims, network, or success records
    ids = db.scalars(select(EmailDelivery.id).where(
        EmailDelivery.status.in_(["pending", "retry"]), EmailDelivery.next_attempt_at <= current,
        EmailDelivery.attempts < MAX_ATTEMPTS,
    ).order_by(EmailDelivery.next_attempt_at, EmailDelivery.id).limit(batch_size)).all()
    results = {}
    for delivery_id in ids:
        # The CLI supplies a live aware clock, so a slow batch cannot send a
        # reminder that expired since the initial due query.
        current = utc(clock()) if clock is not None else utc(now)
        if not claim(db, delivery_id, current):
            continue
        delivery = db.get(EmailDelivery, delivery_id, populate_existing=True)
        allowed, user, event = eligible(db, delivery)
        if not allowed or delivery.event_at <= current:
            outcome = "cancelled"
        else:
            try:
                message = render_message(config, user.email, user.name, event.title, delivery.kind,
                                         delivery.event_at.replace(tzinfo=timezone.utc).isoformat(), event.url)
            except Exception:
                # Do not log exception text, recipient data, template context or secrets.
                outcome = "render_error"
            else:
                outcome = send_message(config, message)
        delivery.error_code = None if outcome == "accepted" else outcome
        if outcome == "accepted":
            delivery.status = "accepted"
            delivery.accepted_at = current
        elif outcome in ("refused", "transport_error"):
            retry_at = current + timedelta(minutes=5 * 2 ** (delivery.attempts - 1))
            delivery.status = "retry" if delivery.attempts < MAX_ATTEMPTS and retry_at < delivery.event_at else "failed"
            delivery.next_attempt_at = retry_at
        else:
            delivery.status = "failed" if outcome == "render_error" else outcome
        db.commit()
        results[outcome] = results.get(outcome, 0) + 1
    return results
