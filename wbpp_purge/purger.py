import shutil
from pathlib import Path

from send2trash import send2trash

from wbpp_purge.scanner.classifier import PROFILES
from wbpp_purge.scanner.wbpp_scanner import (
    find_source_directories,
    parse_light_search_terms,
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
        if any(
            path == source or source in path.parents or path in source.parents
            for source in lights + calibration
        ):
            raise ValueError(f"Refusing to delete a source-image directory: {path}")

    removed = []
    for path in paths:
        try:
            if permanently:
                shutil.rmtree(path)
            else:
                send2trash(str(path))
        except OSError as error:
            if removed:
                raise OSError(
                    f"Deletion stopped at {path}; already removed: "
                    + ", ".join(str(item) for item in removed)
                ) from error
            raise
        removed.append(path)

    return removed
