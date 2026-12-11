import os
import re
import struct
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from astropy.io import fits


SUPPORTED_SUFFIXES = {".fit", ".fits", ".xisf"}
XISF_SIGNATURE = b"XISF0100"
MAX_XISF_HEADER_BYTES = 64 * 1024 * 1024
MAX_HEADER_WORKERS = 16


@dataclass(frozen=True)
class OverviewGroup:
    image_type: str
    filter_name: str
    file_count: int
    size_bytes: int
    integration_seconds: float


@dataclass(frozen=True)
class DirectoryOverview:
    groups: tuple[OverviewGroup, ...]
    unreadable_files: tuple[Path, ...]


def _read_xisf_header(path):
    with path.open("rb") as xisf_file:
        signature = xisf_file.read(8)
        if signature != XISF_SIGNATURE:
            raise ValueError(f"Invalid XISF signature: {path}")
        header_size_data = xisf_file.read(4)
        if len(header_size_data) != 4:
            raise ValueError(f"Truncated XISF header length: {path}")
        header_size = struct.unpack("<I", header_size_data)[0]
        if not header_size or header_size > MAX_XISF_HEADER_BYTES:
            raise ValueError(f"Invalid XISF header size: {path}")
        header_data = xisf_file.read(header_size)
        if len(header_data) != header_size:
            raise ValueError(f"Truncated XISF XML header: {path}")

    root = ET.fromstring(header_data)
    header = {}
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1].casefold()
        if tag == "fitskeyword":
            name = element.attrib.get("name")
            value = element.attrib.get("value", element.text)
            if name and value is not None:
                header[name.casefold()] = value
        elif tag == "property":
            name = element.attrib.get("id")
            value = element.attrib.get("value", element.text)
            if name and value is not None:
                header[name.casefold()] = value
    return header


def _header_value(header, *names):
    for name in names:
        value = header.get(name.casefold())
        if value is not None and str(value).strip():
            return value
    return None


def _parse_metadata(path):
    if path.suffix.casefold() == ".xisf":
        header = _read_xisf_header(path)
    else:
        header = fits.getheader(path, ext=0)

    raw_type = _header_value(
        header, "IMAGETYP", "IMAGETYPE", "FRAME", "FRAME_TYPE", "FRAMETYPE",
        "OBSERVATION:IMAGETYPE", "OBSERVATION:FRAMETYPE",
    )
    raw_filter = _header_value(
        header, "FILTER", "FILTERID", "OBSERVATION:FILTER"
    )
    raw_integration = _header_value(
        header,
        "EXPTIME",
        "EXPOSURE",
        "EXPOSURETIME",
        "OBSERVATION:EXPOSURETIME",
    )

    type_text = str(raw_type).strip() if raw_type is not None else ""
    normalized_type = type_text.casefold()
    image_type = next(
        (
            label
            for label in ("Light", "Dark", "Flat", "Bias")
            if re.search(rf"\b{label}\b", normalized_type, re.IGNORECASE)
        ),
        "Other" if type_text else "Unknown",
    )
    filter_name = (
        str(raw_filter).strip()
        if raw_filter is not None
        else "Unspecified"
    )
    integration_seconds = 0.0
    if raw_integration is not None:
        value = re.match(
            r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)",
            str(raw_integration),
        )
        if not value:
            raise ValueError(f"Invalid integration time in header: {path}")
        integration_seconds = float(value.group(1))
        if not isfinite(integration_seconds) or integration_seconds < 0:
            raise ValueError(f"Invalid integration time in header: {path}")
    return image_type, filter_name, integration_seconds


def build_directory_overview(directory):
    root = Path(directory).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Not a directory: {root}")

    image_files = []

    def raise_walk_error(error):
        raise error

    for current, directories, filenames in os.walk(
        root, followlinks=False, onerror=raise_walk_error
    ):
        current_path = Path(current)
        directories[:] = [
            name for name in directories if not (current_path / name).is_symlink()
        ]
        if not any(part.casefold() == "lights" for part in current_path.parts):
            continue
        for filename in filenames:
            path = current_path / filename
            if (
                path.is_symlink()
                or path.suffix.casefold() not in SUPPORTED_SUFFIXES
                or not path.is_file()
            ):
                continue
            image_files.append(path)

    grouped = defaultdict(lambda: [0, 0, 0.0])
    unreadable_files = []
    worker_count = min(MAX_HEADER_WORKERS, max(1, os.cpu_count() or 1))
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = {
            executor.submit(_summarize_file, path): path for path in image_files
        }
        for future in as_completed(futures):
            path = futures[future]
            image_type, filter_name, size_bytes, integration_seconds, unreadable = (
                future.result()
            )
            key = image_type, filter_name
            grouped[key][0] += 1
            grouped[key][1] += size_bytes
            grouped[key][2] += integration_seconds
            if unreadable:
                unreadable_files.append(path)

    groups = tuple(
        OverviewGroup(image_type, filter_name, count, size, integration)
        for (image_type, filter_name), (count, size, integration) in sorted(
            grouped.items(),
            key=lambda item: (
                item[0][0].casefold(),
                item[0][1].casefold(),
            ),
        )
    )
    return DirectoryOverview(
        groups, tuple(sorted(unreadable_files, key=lambda path: str(path).casefold()))
    )


def _summarize_file(path):
    try:
        image_type, filter_name, integration_seconds = _parse_metadata(path)
    except (OSError, ValueError, ET.ParseError, UnicodeError):
        image_type, filter_name, integration_seconds = (
            "Unknown",
            "Unspecified",
            0.0,
        )
        unreadable = True
    else:
        unreadable = False
    return (
        image_type,
        filter_name,
        path.stat().st_size,
        integration_seconds,
        unreadable,
    )


def format_integration_time(integration_seconds):
    total_minutes = int(integration_seconds / 60 + 0.5)
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours} h {minutes:02d} min"
