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

CONSERVATIVE = {
    "registered",
    "debayered",
    "local_normalization",
    "weights",
    "drizzle",
}
STANDARD = CONSERVATIVE | {"calibrated"}
AGGRESSIVE = STANDARD
PROFILES = {
    "conservative": CONSERVATIVE,
    "standard": STANDARD,
    "aggressive": AGGRESSIVE,
}
