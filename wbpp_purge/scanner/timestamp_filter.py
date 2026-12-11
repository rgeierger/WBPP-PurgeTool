import calendar
import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path


@dataclass(frozen=True)
class TimestampFilter:
    enabled: bool = False
    mode: str = "between"
    start_timestamp: float = 0
    end_timestamp: float = 0
    cutoff_timestamp: float = 0
    matching_files_only: bool = True

    def matches(self, timestamp):
        if not self.enabled:
            return True
        if self.mode == "between":
            return self.start_timestamp <= timestamp <= self.end_timestamp
        if self.mode == "older":
            return timestamp < self.cutoff_timestamp
        if self.mode == "not_older":
            return timestamp >= self.cutoff_timestamp
        raise ValueError(f"Unknown timestamp filter mode: {self.mode}")


def subtract_calendar_months(value, months):
    month_index = value.year * 12 + value.month - 1 - months
    year, month_index = divmod(month_index, 12)
    month = month_index + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def subtract_calendar_years(value, years):
    year = value.year - years
    day = min(value.day, calendar.monthrange(year, value.month)[1])
    return value.replace(year=year, day=day)


def age_cutoff(value, unit, now=None):
    if value < 1:
        raise ValueError("Relative timestamp age must be at least one unit.")

    current_timestamp = datetime.now().timestamp() if now is None else now
    if unit == "hours":
        return current_timestamp - timedelta(hours=value).total_seconds()
    elif unit == "days":
        return current_timestamp - timedelta(days=value).total_seconds()
    elif unit == "weeks":
        return current_timestamp - timedelta(weeks=value).total_seconds()
    current = datetime.fromtimestamp(current_timestamp)
    if unit == "months":
        cutoff = subtract_calendar_months(current, value)
    elif unit == "years":
        cutoff = subtract_calendar_years(current, value)
    else:
        raise ValueError(f"Unknown relative timestamp unit: {unit}")
    return cutoff.timestamp()


def list_files(directory):
    files = []

    def raise_walk_error(error):
        raise error

    for current, directories, filenames in os.walk(
        directory, followlinks=False, onerror=raise_walk_error
    ):
        current_path = Path(current)
        directories[:] = [
            name for name in directories if not (current_path / name).is_symlink()
        ]
        files.extend(
            current_path / name
            for name in filenames
            if not (current_path / name).is_symlink()
            and (current_path / name).is_file()
        )
    return files


def files_matching_filter(directory, timestamp_filter):
    files = list_files(directory)
    if not timestamp_filter.enabled:
        return files

    matching_files = [
        path
        for path in files
        if timestamp_filter.matches(path.stat().st_mtime)
    ]
    if timestamp_filter.matching_files_only:
        return matching_files
    if files and len(matching_files) == len(files):
        return files
    return []
