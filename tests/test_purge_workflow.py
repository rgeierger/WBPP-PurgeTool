from pathlib import Path

import pytest

from wbpp_purge.models.candidate import Candidate
from wbpp_purge.purger import purge_candidates
from wbpp_purge.scanner.wbpp_scanner import Scanner, parse_light_search_terms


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
    assert aggressive == standard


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
