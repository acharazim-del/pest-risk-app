from .insects import (
    cutworm_risk,
    armyworm_risk,
    ataenius_risk,
    white_grub_risk
)
from .diseases import (
    scab_risk,
    rust_risk,
    powdery_mildew_risk,
    dollar_spot_risk
)

# Registry of available models
# Format: (Display Name, Function)
ALL_MODELS = [
    ("Cutworms", cutworm_risk),
    ("Armyworms", armyworm_risk),
    ("Black Turfgrass Ataenius", ataenius_risk),
    ("White Grubs", white_grub_risk),
    ("Apple Scab", scab_risk),
    ("Rust", rust_risk),
    ("Powdery Mildew", powdery_mildew_risk),
    ("Dollar Spot", dollar_spot_risk),
]
