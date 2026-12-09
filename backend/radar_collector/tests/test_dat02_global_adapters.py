import importlib.util
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, BACKEND / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


radar = _load("radar_scraper_dat02", "radar_collector/radar_scraper.py")
unstop = _load("unstop_scraper_dat02", "scraper/unstop/scraper.py")

CONTACT_FIELDS = ("contact_name", "contact_designation", "contact_email", "contact_phone")


def _tz_available(name):
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(name)
        return True
    except Exception:
        return False


def _page(city, state, country, tz, title="Berlin AI Hack"):
    tz_line = f"<p>Timezone: {tz}</p>" if tz else ""
    return (
        f"<html><body><h1>{title}</h1>"
        "<p>Runs from</p><p>Nov 14 - 15, 2026</p>"
        f"<p>Happening</p><p>{city}, {country}</p>"
        f"<p>City: {city}</p><p>State: {state}</p><p>Country: {country}</p>"
        f"{tz_line}<p>Mode: Offline</p>"
        "<p>Machine learning hackathon for students and developers.</p>"
        "</body></html>"
    )


@pytest.mark.parametrize("city,state,country,tz", [
    ("Berlin", "Berlin", "Germany", "Europe/Berlin"),
    ("Pune", "Maharashtra", "India", "Asia/Kolkata"),
])
def test_multi_country_metadata_and_provenance(city, state, country, tz):
    url = "https://globalhack.devfolio.co/"
    row = radar.parse_event(url, _page(city, state, country, tz))
    assert (row["city"], row["state"], row["country"]) == (city, state, country)
    for field, label in (("city", "City"), ("state", "State"), ("country", "Country")):
        prov = row["field_provenance"][field]
        assert prov["source_field"] == label
        assert prov["method"] == "explicit_public_page_label"
        assert prov["source_url"] == row["url"]


@pytest.mark.parametrize("tz,start_utc,end_utc", [
    ("Europe/Berlin", "2026-11-13T23:00:00+00:00", "2026-11-14T23:00:00+00:00"),
    ("Asia/Kolkata", "2026-11-13T18:30:00+00:00", "2026-11-14T18:30:00+00:00"),
])
def test_utc_and_local_timezone_normalization(tz, start_utc, end_utc):
    if not _tz_available(tz):
        pytest.skip("tzdata not installed")
    row = radar.parse_event("https://globalhack.devfolio.co/", _page("X", "Y", "Z", tz))
    assert row["local_timezone"] == tz
    assert row["start_date_utc"] == start_utc
    assert row["end_date_utc"] == end_utc


def test_invalid_or_missing_timezone_is_unknown_and_utc_empty():
    for tz in ("Not/AZone", None):
        row = radar.parse_event("https://globalhack.devfolio.co/", _page("X", "Y", "Z", tz))
        assert row["local_timezone"] == "unknown"
        assert row["start_date_utc"] == ""
        assert row["end_date_utc"] == ""
        assert "local_timezone" not in row["field_provenance"]


def test_category_classification():
    assert radar.classify_categories("Machine learning challenge", "") == ["Artificial Intelligence"]
    assert radar.classify_categories("Agritech farming hack", "") == ["Agriculture"]
    assert radar.classify_categories("Gradient Learnings Hackathon", "Work with datasets") == ["Other"]
    row = radar.parse_event("https://globalhack.devfolio.co/", _page("Berlin", "Berlin", "Germany", None))
    assert "Artificial Intelligence" in row["categories"]
    assert row["tags"] == row["categories"]


def test_radar_contacts_default_to_unknown_with_provenance():
    row = radar.parse_event("https://globalhack.devfolio.co/", _page("Berlin", "Berlin", "Germany", None))
    for field in CONTACT_FIELDS:
        c = row["organizer_contacts"][field]
        assert c["value"] == "unknown"
        assert c["method"] == "not_found"
        assert c["source_url"] == row["url"]


def test_unstop_missing_contacts_default_to_unknown():
    contacts = unstop.extract_organizer_contacts({"seo_url": "https://unstop.com/o/1"})
    for field in CONTACT_FIELDS:
        assert contacts[field]["value"] == "unknown"
        assert contacts[field]["method"] == "not_found"
        assert contacts[field]["source_url"] == "https://unstop.com/o/1"


def test_unstop_explicit_contacts_keep_field_level_provenance():
    item = {
        "seo_url": "https://unstop.com/o/2",
        "organisation": {"contactName": "Asha Rao", "contactEmail": "asha@example.org"},
    }
    contacts = unstop.extract_organizer_contacts(item)
    assert contacts["contact_name"]["value"] == "Asha Rao"
    assert contacts["contact_email"]["value"] == "asha@example.org"
    assert contacts["contact_email"]["source_field"] == "organisation.contactEmail"
    assert contacts["contact_email"]["method"] == "explicit_source_field"
    assert contacts["contact_phone"]["value"] == "unknown"


def test_unstop_placeholder_and_invalid_contacts_become_unknown():
    item = {
        "seo_url": "https://unstop.com/o/3",
        "contactName": "null",
        "contactEmail": "not-an-email",
        "contactPhone": "N/A",
        "contactDesignation": "-",
    }
    contacts = unstop.extract_organizer_contacts(item)
    for field in CONTACT_FIELDS:
        assert contacts[field]["value"] == "unknown"