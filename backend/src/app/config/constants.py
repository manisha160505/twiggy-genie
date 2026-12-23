"""Domain constants shared by services. No I/O here."""

from datetime import timedelta, timezone

# India has one time zone and no daylight saving.
IST = timezone(timedelta(hours=5, minutes=30))

DIETS = ("veg", "jain", "eggetarian", "nonveg")
HIGH_VALUE_LIMIT = 2000
MAX_QUANTITY = 50
GST_PERCENT = 5
AVERAGE_SPEED_KMPH = 25
# (up to km, fee in rupees); the last fee applies beyond every band.
DELIVERY_FEE_BANDS = ((3.0, 15), (7.0, 25))
DELIVERY_FEE_MAX = 35

ORDER_FLOW = ("PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED")
CANCELLABLE = ("PLACED", "ACCEPTED")

# "City centre" is the middle of the area the dataset's restaurants cover.
AREAS: dict[str, dict[str, tuple[float, float]]] = {
    "Bengaluru": {
        "City centre": (12.971, 77.588),
        "Koramangala": (12.935, 77.624),
        "Indiranagar": (12.978, 77.640),
        "Jayanagar": (12.930, 77.583),
        "Malleshwaram": (13.003, 77.571),
    },
    "Mumbai": {
        "City centre": (19.071, 72.880),
        "Bandra West": (19.060, 72.836),
        "Andheri East": (19.115, 72.870),
        "Dadar": (19.018, 72.844),
        "Powai": (19.118, 72.906),
    },
    "Delhi": {
        "City centre": (28.618, 77.208),
        "Connaught Place": (28.632, 77.219),
        "Karol Bagh": (28.652, 77.190),
        "Hauz Khas": (28.549, 77.200),
        "Lajpat Nagar": (28.568, 77.243),
    },
    "Hyderabad": {
        "City centre": (17.392, 78.487),
        "Banjara Hills": (17.415, 78.435),
        "Begumpet": (17.444, 78.466),
        "Secunderabad": (17.440, 78.498),
        "Charminar": (17.362, 78.475),
    },
    "Chennai": {
        "City centre": (13.081, 80.282),
        "T Nagar": (13.042, 80.234),
        "Egmore": (13.073, 80.261),
        "Mylapore": (13.034, 80.268),
        "Nungambakkam": (13.060, 80.242),
    },
    "Pune": {
        "City centre": (18.521, 73.866),
        "Kothrud": (18.507, 73.808),
        "Shivajinagar": (18.531, 73.847),
        "Koregaon Park": (18.536, 73.894),
        "Viman Nagar": (18.568, 73.914),
    },
}
CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bengaluru": "Bengaluru",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "chennai": "Chennai",
    "madras": "Chennai",
    "pune": "Pune",
}
