import errno
import os
import shutil
from pathlib import Path

from send2trash import send2trash

from wbpp_purge.scanner.classifier import (
    OPTIONAL_SOURCE_CANDIDATE_CATEGORIES,
    PROFILES,
)
from wbpp_purge.scanner.timestamp_filter import (
    files_matching_filter,
)
from wbpp_purge.scanner.wbpp_scanner import (
    find_source_directories,
    parse_light_search_terms,
    parse_output_categories,
    validate_root,
)


def _validate_candidate(project, candidate, allowed_categories):
    path = Path(candidate.path)
    lexical_path = path.absolute()
    try:
        relative = lexical_path.relative_to(project)
    except ValueError as error:
        raise ValueError(f"Candidate is outside the selected project: {path}") from error

    if not relative.parts:
        raise ValueError(f"Candidate is not a project subdirectory: {path}")

    current = project
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"Refusing to delete a path through a symbolic link: {path}")

    resolved = lexical_path.resolve(strict=True)
    try:
        resolved.relative_to(project)
    except ValueError as error:
        raise ValueError(f"Candidate resolves outside the selected project: {path}") from error

    if not resolved.is_dir():
        raise ValueError(f"Candidate is not a directory: {path}")
    if resolved.name.casefold() not in allowed_categories:
        raise ValueError(f"Candidate category is not allowed for this profile: {path}")

    return resolved


def purge_candidates(
    root,
    candidates,
    profile="standard",
    permanently=True,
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
        raise ValueError(
            "Lights images are no longer available in a folder matching one of "
            "the configured search strings; refusing to purge project data."
        )

    allowed_categories = PROFILES[profile_key]
    if output_categories is not None:
        configured_categories = parse_output_categories(output_categories)
        if not configured_categories:
            raise ValueError(
                "Enter at least one WBPP output category, separated by "
                "commas, spaces, or semicolons."
            )
        allowed_categories = allowed_categories.intersection(
            configured_categories
        )
    elif include_source_categories:
        allowed_categories = allowed_categories.union(
            OPTIONAL_SOURCE_CANDIDATE_CATEGORIES
        )
    paths = [
        _validate_candidate(project, candidate, allowed_categories)
        for candidate in candidates
    ]

    for index, path in enumerate(paths):
        if any(
            path == other or path in other.parents or other in path.parents
            for other in paths[index + 1 :]
        ):
            raise ValueError("Overlapping purge candidates are not allowed.")
        if not (
            include_source_categories
            and path.name.casefold() in OPTIONAL_SOURCE_CANDIDATE_CATEGORIES
        ) and any(
            path == source or source in path.parents or path in source.parents
            for source in lights + calibration
        ):
            raise ValueError(f"Refusing to delete a source-image directory: {path}")

    plans = []
    for candidate, path in zip(candidates, paths):
        if timestamp_filter is None or not timestamp_filter.enabled:
            plans.append((path, None))
            continue

        matching_files = files_matching_filter(path, timestamp_filter)
        if candidate.files_to_purge is not None and set(
            matching_files
        ) != set(candidate.files_to_purge):
            raise ValueError(
                f"Files in {path} changed since Dry Run; run Dry Run again "
                "before purging."
            )
        if not matching_files:
            raise ValueError(
                f"No files in {path} still match the timestamp filter; "
                "run Dry Run again before purging."
            )
        if timestamp_filter.matching_files_only:
            plans.append((path, matching_files))
        else:
            plans.append((path, None))

    removed = []
    for path, matching_files in plans:
        try:
            if matching_files is None:
                if permanently:
                    shutil.rmtree(path)
                else:
                    send2trash(str(path))
            else:
                if permanently:
                    for file_path in matching_files:
                        file_path.unlink()
                    for current, directories, _ in os.walk(
                        path, topdown=False, followlinks=False
                    ):
                        current_path = Path(current)
                        for directory in directories:
                            directory_path = current_path / directory
                            if directory_path.is_symlink():
                                continue
                            try:
                                directory_path.rmdir()
                            except OSError as error:
                                if error.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                                    raise
                    try:
                        path.rmdir()
                    except OSError as error:
                        if error.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                            raise
                else:
                    for file_path in matching_files:
                        send2trash(str(file_path))
        except OSError as error:
            if removed:
                raise OSError(
                    f"Deletion stopped at {path}; already removed: "
                    + ", ".join(str(item) for item in removed)
                ) from error
            raise
        removed.append(path)

    return removed
