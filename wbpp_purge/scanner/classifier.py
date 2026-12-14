LIGHT_DIRECTORIES = {"light", "lights"}
CALIBRATION_DIRECTORIES = {
    "bias",
    "biases",
    "dark",
    "darks",
    "darkflat",
    "darkflats",
    "flat",
    "flats",
}

IMAGE_SUFFIXES = (
    ".fits.gz",
    ".fit.gz",
    ".fts.gz",
    ".fits.fz",
    ".fit.fz",
    ".xisf",
    ".fits",
    ".fit",
    ".fts",
    ".tiff",
    ".tif",
    ".cr2",
    ".cr3",
    ".nef",
    ".arw",
    ".dng",
)

DEFAULT_OUTPUT_CATEGORIES = (
    "registered, debayered, local_normalization, weights, drizzle, "
    "calibrated, master"
)
OPTIONAL_SOURCE_CANDIDATE_CATEGORIES = {
    "light",
    "lights",
    "bias",
    "biases",
    "dark",
    "darks",
    "flat",
    "flats",
}

CONSERVATIVE = {
    "registered",
    "debayered",
    "local_normalization",
    "weights",
    "drizzle",
}
STANDARD = CONSERVATIVE | {"calibrated"}
AGGRESSIVE = STANDARD | {"master"}
PROFILES = {
    "conservative": CONSERVATIVE,
    "standard": STANDARD,
    "aggressive": AGGRESSIVE,
}
