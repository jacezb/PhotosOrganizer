from datetime import datetime

from photos_organizer.metadata.dates import date_from_filename, parse_exif_date, resolve_date
from photos_organizer.metadata.exif import extract_gps, parse_iso6709, valid_gps


def test_parse_exif_date_rejects_garbage() -> None:
    assert parse_exif_date("2024:07:12 10:15:00") == datetime(2024, 7, 12, 10, 15)
    assert parse_exif_date("0000:00:00 00:00:00") is None
    assert parse_exif_date(None) is None


def test_filename_patterns() -> None:
    assert date_from_filename("IMG_20240712_153012.jpg") == datetime(2024, 7, 12, 15, 30, 12)
    assert date_from_filename("PXL_20240712_153012345.jpg") == datetime(2024, 7, 12, 15, 30, 12)
    assert date_from_filename("WhatsApp Image 2024-07-12 at 15.30.12.jpeg") == datetime(
        2024, 7, 12, 15, 30, 12
    )
    assert date_from_filename("2024-07-12.jpg") == datetime(2024, 7, 12)
    assert date_from_filename("IMG_1234.jpg") is None


def test_date_priority() -> None:
    meta = {"DateTimeOriginal": "2020:01:02 03:04:05", "CreateDate": "2021:01:01 00:00:00"}
    assert resolve_date(meta, "IMG_20240712_153012.jpg", 0) == (
        datetime(2020, 1, 2, 3, 4, 5),
        "exif",
    )
    assert resolve_date({}, "IMG_20240712_153012.jpg", 0)[1] == "filename"
    assert resolve_date({}, "plain.jpg", 86400 * 365)[1] == "mtime"


def test_quicktime_utc_is_converted_to_local() -> None:
    dt, src = resolve_date({"MediaCreateDate": "2024:07:12 10:00:00"}, "v.mp4", 0)
    assert src == "quicktime"
    expected = datetime(2024, 7, 12, 10).replace(tzinfo=__import__("datetime").UTC).astimezone()
    assert dt == expected.replace(tzinfo=None)


def test_gps_validation() -> None:
    assert valid_gps(0, 0) is None  # "no fix"
    assert valid_gps(91, 10) is None
    assert valid_gps("50.1", "19.9") == (50.1, 19.9)
    assert parse_iso6709("+50.0614+019.9372+200.000/") == (50.0614, 19.9372)
    assert extract_gps({"GPSCoordinates": "+50.0614+019.9372+200.000/"}) == (50.0614, 19.9372)
    assert extract_gps({"GPSLatitude": 0, "GPSLongitude": 0}) is None
