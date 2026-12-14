import os
from datetime import datetime
from pathlib import Path

import pytest

from wbpp_purge.models.candidate import Candidate
from wbpp_purge.purger import purge_candidates
from wbpp_purge.scanner.wbpp_scanner import (
    Scanner,
    parse_light_search_terms,
    parse_output_categories,
)
from wbpp_purge.scanner.timestamp_filter import (
    TimestampFilter,
    age_cutoff,
    subtract_calendar_months,
    subtract_calendar_years,
)


def make_project(root):
    (root / "Lights").mkdir(parents=True)
    (root / "Lights" / "light.xisf").write_bytes(b"light")
    (root / "Darks").mkdir()
    (root / "Darks" / "dark.fit").write_bytes(b"dark")

    categories = (
        "registered",
        "weights",
        "drizzle",
        "debayered",
        "local_normalization",
        "calibrated",
        "master",
    )
    for category in categories:
        output = root / category
        output.mkdir()
        (output / "frame.xisf").write_bytes(b"output-data")
    return root


def test_profiles_follow_the_configured_output_policy(tmp_path):
    project = make_project(tmp_path)

    conservative = {item.category for item in Scanner().scan(project, "conservative")}
    standard = {item.category for item in Scanner().scan(project, "standard")}
    aggressive = {item.category for item in Scanner().scan(project, "aggressive")}

    assert conservative == {
        "registered",
        "debayered",
        "local_normalization",
        "weights",
        "drizzle",
    }
    assert standard == conservative | {"calibrated"}
    assert aggressive == standard | {"master"}


def test_scan_requires_lights_images(tmp_path):
    (tmp_path / "Darks").mkdir()
    (tmp_path / "Darks" / "dark.fit").write_bytes(b"dark")

    with pytest.raises(ValueError, match="supported image files"):
        Scanner().scan(tmp_path)


def test_scan_can_skip_lights_safety_check(tmp_path):
    (tmp_path / "registered").mkdir()
    (tmp_path / "registered" / "output.xisf").write_bytes(b"output")

    candidates = Scanner().scan(tmp_path, require_lights=False)

    assert [candidate.category for candidate in candidates] == ["registered"]


def test_lights_search_terms_are_split_and_deduplicated():
    assert parse_light_search_terms(" Lights,light; RAW\tFrames ") == (
        "Lights",
        "light",
        "RAW",
        "Frames",
    )


def test_output_categories_are_split_case_insensitively_and_deduplicated():
    assert parse_output_categories(
        " registered,MASTER; local_normalization registered "
    ) == ("registered", "master", "local_normalization")


def test_scan_uses_configured_categories_within_selected_profile(tmp_path):
    project = make_project(tmp_path)

    candidates = Scanner().scan(
        project,
        "aggressive",
        output_categories="master",
    )

    assert [item.category for item in candidates] == ["master"]


def test_scan_rejects_empty_configured_categories(tmp_path):
    with pytest.raises(ValueError, match="Enter at least one WBPP output category"):
        Scanner().scan(
            tmp_path,
            require_lights=False,
            output_categories=" , ; ",
        )


def test_scan_includes_source_folder_categories_only_when_requested(tmp_path):
    source_folders = ("Lights", "Bias", "Darks", "Flats")
    for folder in source_folders:
        directory = tmp_path / folder
        directory.mkdir()
        (directory / "frame.fit").write_bytes(b"frame")

    assert Scanner().scan(tmp_path) == []

    candidates = Scanner().scan(tmp_path, include_source_categories=True)

    assert {candidate.category for candidate in candidates} == {
        "lights",
        "bias",
        "darks",
        "flats",
    }


def test_purger_allows_source_folder_candidates_only_when_requested(tmp_path):
    lights = tmp_path / "Lights"
    lights.mkdir()
    (lights / "light.fit").write_bytes(b"light")
    candidate = Scanner().scan(
        tmp_path, include_source_categories=True
    )[0]

    with pytest.raises(ValueError, match="not allowed for this profile"):
        purge_candidates(tmp_path, [candidate])

    removed = purge_candidates(
        tmp_path,
        [candidate],
        include_source_categories=True,
    )

    assert removed == [lights]
    assert not lights.exists()


def test_purge_rechecks_configured_output_categories(tmp_path):
    project = make_project(tmp_path)
    candidate = next(
        item
        for item in Scanner().scan(
            project, "aggressive", output_categories="master"
        )
    )

    with pytest.raises(ValueError, match="not allowed for this profile"):
        purge_candidates(
            project,
            [candidate],
            profile="standard",
            output_categories="calibrated",
        )
    assert candidate.path.is_dir()


def test_scan_accepts_custom_lights_folder_search_terms(tmp_path):
    source = tmp_path / "NIGHT_1" / "OriginalLights_2026"
    source.mkdir(parents=True)
    (source / "light.fit").write_bytes(b"light")
    output = tmp_path / "wbpp" / "registered"
    output.mkdir(parents=True)
    (output / "registered.xisf").write_bytes(b"output")

    candidates = Scanner().scan(
        tmp_path,
        require_lights=True,
        light_search_terms="original; RAW",
    )

    assert [candidate.category for candidate in candidates] == ["registered"]


def test_scan_rejects_empty_lights_search_terms_when_check_is_enabled(tmp_path):
    with pytest.raises(ValueError, match="Enter at least one Lights search string"):
        Scanner().scan(tmp_path, light_search_terms=" , ; ")


def test_scan_accepts_lights_without_calibration_folders(tmp_path):
    (tmp_path / "NIGHT_1" / "Lights").mkdir(parents=True)
    (tmp_path / "NIGHT_1" / "Lights" / "light.fit").write_bytes(b"light")
    (tmp_path / "wbpp" / "registered").mkdir(parents=True)
    (tmp_path / "wbpp" / "registered" / "registered.xisf").write_bytes(b"output")

    candidates = Scanner().scan(tmp_path)

    assert [(item.category, item.path.relative_to(tmp_path)) for item in candidates] == [
        ("registered", Path("wbpp") / "registered")
    ]


def test_scan_rejects_empty_root():
    with pytest.raises(ValueError, match="Select a project folder"):
        Scanner().scan(" ")


def test_non_image_calibration_folders_do_not_block_light_source(tmp_path):
    (tmp_path / "Lights").mkdir()
    (tmp_path / "Lights" / "light.xisf").write_bytes(b"light")
    (tmp_path / "Flats").mkdir()
    (tmp_path / "Flats" / "notes.txt").write_text("not an image")
    (tmp_path / "registered").mkdir()

    assert [
        item.category for item in Scanner().scan(tmp_path)
    ] == ["registered"]


def test_unknown_profile_is_rejected(tmp_path):
    make_project(tmp_path)

    with pytest.raises(ValueError, match="Unknown scan profile"):
        Scanner().scan(tmp_path, "everything")


def test_purge_removes_only_selected_candidate(tmp_path):
    project = make_project(tmp_path)
    candidates = Scanner().scan(project, "aggressive")
    selected = next(item for item in candidates if item.category == "registered")

    removed = purge_candidates(project, [selected], "aggressive", permanently=True)

    assert removed == [selected.path]
    assert not selected.path.exists()
    assert (project / "calibrated").is_dir()
    assert (project / "Lights" / "light.xisf").is_file()
    assert (project / "Darks" / "dark.fit").is_file()


def test_purge_refuses_paths_outside_project(tmp_path):
    project = make_project(tmp_path / "project")
    outside = tmp_path / "registered"
    outside.mkdir()
    candidate = Candidate(outside, 0, "registered")

    with pytest.raises(ValueError, match="outside the selected project"):
        purge_candidates(project, [candidate], "aggressive", permanently=True)

    assert outside.is_dir()


def test_purge_rechecks_source_images_before_deleting(tmp_path):
    project = make_project(tmp_path)
    candidate = Scanner().scan(project, "aggressive")[0]
    (project / "Lights" / "light.xisf").unlink()

    with pytest.raises(ValueError, match="Lights images are no longer available"):
        purge_candidates(project, [candidate], "aggressive", permanently=True)

    assert candidate.path.is_dir()


def test_purge_allows_lights_without_calibration_folders(tmp_path):
    (tmp_path / "Lights").mkdir()
    (tmp_path / "Lights" / "light.fit").write_bytes(b"light")
    output = tmp_path / "registered"
    output.mkdir()
    candidate = Candidate(output, 0, "registered")

    removed = purge_candidates(tmp_path, [candidate], "standard", permanently=True)

    assert removed == [output]
    assert not output.exists()
    assert (tmp_path / "Lights" / "light.fit").is_file()


def test_purge_can_skip_lights_safety_check(tmp_path):
    output = tmp_path / "registered"
    output.mkdir()
    candidate = Candidate(output, 0, "registered")

    removed = purge_candidates(
        tmp_path,
        [candidate],
        "standard",
        permanently=True,
        require_lights=False,
    )

    assert removed == [output]
    assert not output.exists()


def test_purge_rejects_empty_lights_search_terms_when_check_is_enabled(tmp_path):
    output = tmp_path / "registered"
    output.mkdir()
    candidate = Candidate(output, 0, "registered")

    with pytest.raises(ValueError, match="Enter at least one Lights search string"):
        purge_candidates(
            tmp_path,
            [candidate],
            permanently=True,
            require_lights=True,
            light_search_terms=" ;, ",
        )

    assert output.is_dir()


def test_timestamp_between_is_inclusive():
    timestamp_filter = TimestampFilter(
        enabled=True,
        mode="between",
        start_timestamp=100,
        end_timestamp=200,
    )

    assert timestamp_filter.matches(100)
    assert timestamp_filter.matches(200)
    assert not timestamp_filter.matches(99)
    assert not timestamp_filter.matches(201)


def test_timestamp_relative_modes_use_expected_boundaries():
    older = TimestampFilter(
        enabled=True, mode="older", cutoff_timestamp=100
    )
    not_older = TimestampFilter(
        enabled=True, mode="not_older", cutoff_timestamp=100
    )

    assert older.matches(99)
    assert not older.matches(100)
    assert not_older.matches(100)
    assert not_older.matches(101)


def test_calendar_age_cutoff_clamps_shorter_month_and_leap_day():
    assert subtract_calendar_months(datetime(2024, 3, 31), 1) == datetime(
        2024, 2, 29
    )
    assert subtract_calendar_years(datetime(2024, 2, 29), 1) == datetime(
        2023, 2, 28
    )
    assert age_cutoff(1, "days", now=172800) == 86400
    month_end = datetime(2024, 3, 31, 12, 0)
    year_leap_day = datetime(2024, 2, 29, 12, 0)
    assert datetime.fromtimestamp(
        age_cutoff(1, "months", now=month_end.timestamp())
    ) == datetime(2024, 2, 29, 12, 0)
    assert datetime.fromtimestamp(
        age_cutoff(1, "years", now=year_leap_day.timestamp())
    ) == datetime(2023, 2, 28, 12, 0)


def test_scanner_sizes_only_files_matching_timestamp_filter(tmp_path):
    source = tmp_path / "Lights"
    source.mkdir()
    (source / "light.fit").write_bytes(b"light")
    candidate_path = tmp_path / "registered"
    candidate_path.mkdir()
    old_file = candidate_path / "old.xisf"
    new_file = candidate_path / "new.xisf"
    old_file.write_bytes(b"old")
    new_file.write_bytes(b"newer")
    os.utime(old_file, (150, 150))
    os.utime(new_file, (250, 250))
    timestamp_filter = TimestampFilter(
        enabled=True,
        mode="between",
        start_timestamp=100,
        end_timestamp=200,
        matching_files_only=True,
    )

    candidates = Scanner().scan(tmp_path, timestamp_filter=timestamp_filter)

    assert len(candidates) == 1
    assert candidates[0].size_bytes == 3


def test_file_mode_deletes_only_matching_files_and_preserves_others(tmp_path):
    source = tmp_path / "Lights"
    source.mkdir()
    (source / "light.fit").write_bytes(b"light")
    candidate_path = tmp_path / "registered"
    candidate_path.mkdir()
    matching_file = candidate_path / "old.xisf"
    preserved_file = candidate_path / "new.xisf"
    matching_file.write_bytes(b"old")
    preserved_file.write_bytes(b"newer")
    os.utime(matching_file, (150, 150))
    os.utime(preserved_file, (250, 250))
    timestamp_filter = TimestampFilter(
        enabled=True,
        mode="between",
        start_timestamp=100,
        end_timestamp=200,
        matching_files_only=True,
    )
    candidate = Scanner().scan(tmp_path, timestamp_filter=timestamp_filter)[0]

    removed = purge_candidates(
        tmp_path, [candidate], timestamp_filter=timestamp_filter
    )

    assert removed == [candidate_path]
    assert not matching_file.exists()
    assert preserved_file.is_file()
    assert candidate_path.is_dir()


def test_folder_mode_keeps_candidate_unless_every_file_matches(tmp_path):
    source = tmp_path / "Lights"
    source.mkdir()
    (source / "light.fit").write_bytes(b"light")
    candidate_path = tmp_path / "registered"
    candidate_path.mkdir()
    matching_file = candidate_path / "old.xisf"
    preserved_file = candidate_path / "new.xisf"
    matching_file.write_bytes(b"old")
    preserved_file.write_bytes(b"newer")
    os.utime(matching_file, (150, 150))
    os.utime(preserved_file, (250, 250))
    timestamp_filter = TimestampFilter(
        enabled=True,
        mode="between",
        start_timestamp=100,
        end_timestamp=200,
        matching_files_only=False,
    )

    assert Scanner().scan(tmp_path, timestamp_filter=timestamp_filter) == []
    with pytest.raises(ValueError, match="No files .* still match"):
        purge_candidates(
            tmp_path,
            [Candidate(candidate_path, 3, "registered")],
            timestamp_filter=timestamp_filter,
        )
    assert matching_file.is_file()
    assert preserved_file.is_file()


def test_folder_mode_removes_entire_candidate_when_all_files_match(tmp_path):
    source = tmp_path / "Lights"
    source.mkdir()
    (source / "light.fit").write_bytes(b"light")
    candidate_path = tmp_path / "registered"
    candidate_path.mkdir()
    first = candidate_path / "one.xisf"
    second = candidate_path / "two.xisf"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    os.utime(first, (150, 150))
    os.utime(second, (175, 175))
    timestamp_filter = TimestampFilter(
        enabled=True,
        mode="between",
        start_timestamp=100,
        end_timestamp=200,
        matching_files_only=False,
    )
    candidate = Scanner().scan(tmp_path, timestamp_filter=timestamp_filter)[0]

    removed = purge_candidates(
        tmp_path, [candidate], timestamp_filter=timestamp_filter
    )

    assert removed == [candidate_path]
    assert not candidate_path.exists()


def test_purge_rejects_file_changes_since_dry_run(tmp_path):
    source = tmp_path / "Lights"
    source.mkdir()
    (source / "light.fit").write_bytes(b"light")
    candidate_path = tmp_path / "registered"
    candidate_path.mkdir()
    matching_file = candidate_path / "old.xisf"
    matching_file.write_bytes(b"old")
    os.utime(matching_file, (150, 150))
    timestamp_filter = TimestampFilter(
        enabled=True,
        mode="between",
        start_timestamp=100,
        end_timestamp=200,
        matching_files_only=True,
    )
    candidate = Scanner().scan(tmp_path, timestamp_filter=timestamp_filter)[0]
    os.utime(matching_file, (250, 250))

    with pytest.raises(ValueError, match="changed since Dry Run"):
        purge_candidates(
            tmp_path, [candidate], timestamp_filter=timestamp_filter
        )

    assert matching_file.is_file()


def test_non_permanent_file_mode_sends_only_matching_files_to_recycle_bin(
    tmp_path, monkeypatch
):
    source = tmp_path / "Lights"
    source.mkdir()
    (source / "light.fit").write_bytes(b"light")
    candidate_path = tmp_path / "registered"
    candidate_path.mkdir()
    matching_file = candidate_path / "old.xisf"
    preserved_file = candidate_path / "new.xisf"
    matching_file.write_bytes(b"old")
    preserved_file.write_bytes(b"new")
    os.utime(matching_file, (150, 150))
    os.utime(preserved_file, (250, 250))
    timestamp_filter = TimestampFilter(
        enabled=True,
        mode="between",
        start_timestamp=100,
        end_timestamp=200,
        matching_files_only=True,
    )
    trashed = []
    monkeypatch.setattr(
        "wbpp_purge.purger.send2trash", lambda path: trashed.append(Path(path))
    )

    candidate = Scanner().scan(tmp_path, timestamp_filter=timestamp_filter)[0]
    purge_candidates(
        tmp_path, [candidate], permanently=False, timestamp_filter=timestamp_filter
    )

    assert trashed == [matching_file]
    assert preserved_file.is_file()


def test_non_permanent_purge_uses_recycle_bin(tmp_path, monkeypatch):
    project = make_project(tmp_path)
    candidate = Scanner().scan(project, "aggressive")[0]
    sent_to_trash = []
    monkeypatch.setattr(
        "wbpp_purge.purger.send2trash",
        lambda path: sent_to_trash.append(Path(path)),
    )

    purge_candidates(project, [candidate], "aggressive", permanently=False)

    assert sent_to_trash == [candidate.path]
    assert candidate.path.is_dir()
