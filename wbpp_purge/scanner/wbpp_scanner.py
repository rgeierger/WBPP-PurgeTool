import re
from pathlib import Path

from .classifier import (
    CALIBRATION_DIRECTORIES,
    IMAGE_SUFFIXES,
    LIGHT_DIRECTORIES,
    PROFILES,
)
from .size_calculator import SizeCalculator
from wbpp_purge.models.candidate import Candidate


def validate_root(root):
    if not str(root).strip():
        raise ValueError("Select a project folder before scanning.")

    project = Path(root).expanduser().resolve(strict=True)
    if not project.is_dir():
        raise ValueError("The selected project path is not a directory.")
    return project


def parse_light_search_terms(value):
    terms = []
    seen = set()
    for term in re.split(r"[,;\s]+", value.strip()):
        normalized = term.casefold()
        if normalized and normalized not in seen:
            terms.append(term)
            seen.add(normalized)
    return tuple(terms)


def find_source_directories(root, light_search_terms="Lights"):
    project = validate_root(root)
    terms = parse_light_search_terms(light_search_terms)
    if not terms:
        terms = tuple(LIGHT_DIRECTORIES)
    light_candidates = []
    calibration_candidates = []
    image_directories = set()

    for path in project.rglob("*"):
        if path.is_symlink():
            continue
        if path.is_dir():
            name = path.name.casefold()
            if any(term.casefold() in name for term in terms):
                light_candidates.append(path)
            elif name in CALIBRATION_DIRECTORIES:
                calibration_candidates.append(path)
        elif path.is_file() and path.name.casefold().endswith(IMAGE_SUFFIXES):
            for parent in path.parents:
                if parent == project:
                    break
                image_directories.add(parent)

    lights = [path for path in light_candidates if path in image_directories]
    calibration = [
        path for path in calibration_candidates if path in image_directories
    ]

    return lights, calibration


class Scanner:
    def scan(
        self,
        root,
        profile="standard",
        require_lights=True,
        light_search_terms="Lights",
    ):
        project = validate_root(root)
        profile_key = profile.casefold()
        if profile_key not in PROFILES:
            raise ValueError(f"Unknown scan profile: {profile}")

        search_terms = parse_light_search_terms(light_search_terms)
        if require_lights and not search_terms:
            raise ValueError(
                "Enter at least one Lights search string, separated by commas, "
                "spaces, or semicolons."
            )

        lights, calibration = find_source_directories(
            project, light_search_terms or "Lights"
        )
        if require_lights and not lights:
            terms = ", ".join(search_terms)
            raise ValueError(
                "No purge candidates are allowed unless supported image files "
                f"exist in a folder matching one of these Lights search strings: {terms}."
            )

        targets = PROFILES[profile_key]
        source_paths = lights + calibration
        candidates = []

        for path in project.rglob("*"):
            if path.is_symlink() or not path.is_dir():
                continue
            category = path.name.casefold()
            if category not in targets:
                continue
            if any(
                path == source or source in path.parents or path in source.parents
                for source in source_paths
            ):
                continue
            if any(candidate.path in path.parents for candidate in candidates):
                continue
            candidates.append(
                Candidate(path, SizeCalculator.directory_size(path), category)
            )

        return candidates
