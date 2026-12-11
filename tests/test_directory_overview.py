import threading
import struct

import pytest
from astropy.io import fits

from wbpp_purge.scanner import directory_overview
from wbpp_purge.scanner.directory_overview import (
    build_directory_overview,
    format_integration_time,
)


def write_fits(path, image_type, filter_name, exposure):
    header = fits.Header()
    header["IMAGETYP"] = image_type
    header["FILTER"] = filter_name
    header["EXPTIME"] = exposure
    fits.PrimaryHDU(header=header).writeto(path)


def write_xisf_header(path, header_xml):
    header_data = header_xml.encode("utf-8")
    path.write_bytes(
        b"XISF0100" + struct.pack("<I", len(header_data)) + header_data
    )


def test_directory_overview_groups_fits_and_xisf_recursively(tmp_path):
    lights = tmp_path / "Lights"
    nested = lights / "session" / "subfolder"
    nested.mkdir(parents=True)
    fits_file = lights / "light.FITS"
    write_fits(fits_file, "Light Frame", "Ha", 120)
    xisf_file = nested / "flat.xisf"
    write_xisf_header(
        xisf_file,
        '<Image><Property id="Observation:ImageType" type="String">Flat</Property>'
        '<Property id="Observation:Filter" type="String">L</Property>'
        '<Property id="Observation:ExposureTime" type="String">30.5 s</Property>'
        "</Image>",
    )
    ignored = nested / "notes.txt"
    ignored.write_text("not an image")
    outside_lights = tmp_path / "other" / "outside.fit"
    outside_lights.parent.mkdir()
    write_fits(outside_lights, "Dark", "R", 300)

    overview = build_directory_overview(tmp_path)

    assert [(group.image_type, group.filter_name) for group in overview.groups] == [
        ("Flat", "L"),
        ("Light", "Ha"),
    ]
    assert [(group.file_count, group.integration_seconds) for group in overview.groups] == [
        (1, 30.5),
        (1, 120.0),
    ]
    assert sum(group.size_bytes for group in overview.groups) == (
        fits_file.stat().st_size + xisf_file.stat().st_size
    )
    assert overview.unreadable_files == ()
    assert ignored.exists()


def test_directory_overview_includes_unreadable_files_and_reports_them(tmp_path):
    lights = tmp_path / "Lights"
    lights.mkdir()
    unreadable = lights / "broken.fit"
    unreadable.write_bytes(b"not a FITS file")
    write_fits(lights / "bias.fit", "Bias Frame", "None", 0)

    overview = build_directory_overview(tmp_path)

    assert len(overview.groups) == 2
    unknown_group = next(
        group for group in overview.groups if group.image_type == "Unknown"
    )
    assert unknown_group.filter_name == "Unspecified"
    assert unknown_group.file_count == 1
    assert unknown_group.size_bytes == unreadable.stat().st_size
    assert unknown_group.integration_seconds == 0
    assert overview.unreadable_files == (unreadable,)


def test_directory_overview_skips_symlink_files_and_directories(tmp_path):
    lights = tmp_path / "Lights"
    real_dir = lights / "real"
    real_dir.mkdir(parents=True)
    write_fits(real_dir / "real.fit", "Dark", "R", 60)
    outside = tmp_path / f"{tmp_path.name}-outside.fit"
    write_fits(outside, "Light", "L", 60)
    try:
        (lights / "linked.fit").symlink_to(outside)
        (lights / "linked-dir").symlink_to(real_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        outside.unlink(missing_ok=True)
        return

    overview = build_directory_overview(tmp_path)

    assert sum(group.file_count for group in overview.groups) == 1
    outside.unlink(missing_ok=True)


def test_directory_overview_parses_headers_in_parallel(tmp_path, monkeypatch):
    lights = tmp_path / "Lights"
    lights.mkdir()
    files = [lights / f"{index}.fit" for index in range(3)]
    for path in files:
        path.write_bytes(b"test")

    barrier = threading.Barrier(len(files))
    thread_names = []

    def parse_on_worker(_path):
        thread_names.append(threading.current_thread().name)
        barrier.wait(timeout=5)
        return "Light", "L", 1.0

    monkeypatch.setattr(directory_overview, "_parse_metadata", parse_on_worker)
    monkeypatch.setattr(directory_overview, "MAX_HEADER_WORKERS", len(files))
    monkeypatch.setattr(directory_overview.os, "cpu_count", lambda: len(files))

    overview = build_directory_overview(tmp_path)

    assert overview.groups[0].file_count == len(files)
    assert len(set(thread_names)) == len(files)
    assert all(name.startswith("ThreadPoolExecutor") for name in thread_names)


def test_directory_overview_rejects_non_directory(tmp_path):
    file_path = tmp_path / "file.fit"
    file_path.write_bytes(b"")

    with pytest.raises(ValueError, match="Not a directory"):
        build_directory_overview(file_path)


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0 h 00 min"),
        (30, "0 h 01 min"),
        (3599, "1 h 00 min"),
        (7320, "2 h 02 min"),
    ],
)
def test_integration_time_formats_as_hours_and_minutes(seconds, expected):
    assert format_integration_time(seconds) == expected
