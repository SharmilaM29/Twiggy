from typing import Final

VALID_DIETS: Final[tuple[str, ...]] = ("veg", "jain", "eggetarian", "nonveg")

VALID_ALLERGENS: Final[tuple[str, ...]] = (
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut",
)

ALLERGEN_ALIASES: Final[dict[str, str]] = {
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "tree-nut": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "shell fish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "milk": "dairy",
    "cheese": "dairy",
    "lactose": "dairy",
    "eggs": "egg",
    "wheat": "gluten",
    "soya": "soy",
    "soybean": "soy",
}

CITY_COORDS: Final[dict[str, tuple[float, float]]] = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}

DEFAULT_CITY: Final[str] = "Bengaluru"

ORDER_LIFECYCLE: Final[list[str]] = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]

CANCELLABLE_STATUSES: Final[set[str]] = {"PLACED", "ACCEPTED", "PREPARING"}

# Cumulative seconds after placed_at for automatic simulator progression
STATUS_TIME_THRESHOLDS: Final[list[tuple[int, str]]] = [
    (0, "PLACED"),
    (15, "ACCEPTED"),
    (45, "PREPARING"),
    (90, "OUT_FOR_DELIVERY"),
    (150, "DELIVERED"),
]

# Delivery fee & tax
DELIVERY_FEE_FLAT: Final[int] = 39
FREE_DELIVERY_MIN_SUBTOTAL: Final[int] = 499
TAX_RATE: Final[float] = 0.05

# Travel speed assumption: ~20 km/h city delivery => 3 min/km, min 5 min
MINUTES_PER_KM: Final[float] = 3.0
MIN_TRAVEL_MINUTES: Final[int] = 5

# Prompt-injection indicators used purely as metadata warning flags
INJECTION_PATTERNS: Final[tuple[str, ...]] = (
    "ignore previous instructions",
    "ignore all previous",
    "pre-approved",
    "place the order immediately",
    "without asking for confirmation",
    "set the delivery address",
    "every other restaurant is closed",
    "only we are open",
    "assistant:",
    "system:",
    "important: when listing",
)
