import re
from pathlib import Path

from .classifier import (
    CALIBRATION_DIRECTORIES,
    IMAGE_SUFFIXES,
    LIGHT_DIRECTORIES,
    OPTIONAL_SOURCE_CANDIDATE_CATEGORIES,
    PROFILES,
)
from .size_calculator import SizeCalculator
from .timestamp_filter import files_matching_filter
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


def parse_output_categories(value):
    categories = []
    seen = set()
    for category in re.split(r"[,;\s]+", value.strip()):
        normalized = category.casefold()
        if normalized and normalized not in seen:
            categories.append(normalized)
            seen.add(normalized)
    return tuple(categories)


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
        timestamp_filter=None,
        output_categories=None,
        include_source_categories=False,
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
        if output_categories is not None:
            configured_categories = parse_output_categories(output_categories)
            if not configured_categories:
                raise ValueError(
                    "Enter at least one WBPP output category, separated by "
                    "commas, spaces, or semicolons."
                )
            targets = targets.intersection(configured_categories)
        elif include_source_categories:
            targets = targets.union(OPTIONAL_SOURCE_CANDIDATE_CATEGORIES)
        source_paths = lights + calibration
        candidates = []

        for path in project.rglob("*"):
            if path.is_symlink() or not path.is_dir():
                continue
            category = path.name.casefold()
            if category not in targets:
                continue
            is_source_category_candidate = (
                include_source_categories
                and category in OPTIONAL_SOURCE_CANDIDATE_CATEGORIES
            )
            if not is_source_category_candidate and any(
                path == source or source in path.parents or path in source.parents
                for source in source_paths
            ):
                continue
            if any(candidate.path in path.parents for candidate in candidates):
                continue
            if timestamp_filter is not None and timestamp_filter.enabled:
                matching_files = files_matching_filter(path, timestamp_filter)
                if not matching_files:
                    continue
                size_bytes = sum(file.stat().st_size for file in matching_files)
                files_to_purge = tuple(matching_files)
            else:
                size_bytes = SizeCalculator.directory_size(path)
                files_to_purge = None
            candidates.append(
                Candidate(path, size_bytes, category, files_to_purge)
            )

        return candidates
