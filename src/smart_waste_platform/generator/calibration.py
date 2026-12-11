"""Real numbers the fake town is built from.

Source: Sandrigo (VI) tariff report 2025 by Soraris S.p.A. (see documentation/DATA_SOURCES.md).
"""

from dataclasses import dataclass
from decimal import Decimal

# Domestic households by number of members (6 means "6 or more").
DOMESTIC_HOUSEHOLDS_BY_SIZE: dict[int, int] = {1: 954, 2: 857, 3: 564, 4: 491, 5: 147, 6: 43}

SECOND_HOMES = 104


@dataclass(frozen=True)
class BusinessCategory:
    code: str
    users: int
    total_area_m2: Decimal
    name: str


def _cat(code: str, users: int, total_area_m2: str, name: str) -> BusinessCategory:
    return BusinessCategory(code, users, Decimal(total_area_m2), name)


# Non-domestic users: real count and total floor area per category.
# Categories with 0 users are left out.
BUSINESS_CATEGORIES: tuple[BusinessCategory, ...] = (
    _cat("1", 13, "4368", "Museums, libraries, schools, associations, places of worship"),
    _cat("1.1", 6, "5012", "Town-owned buildings"),
    _cat("3", 36, "24710.64", "Garages and warehouses (no direct sales)"),
    _cat("4", 15, "5008", "Campsites, fuel stations, sports facilities"),
    _cat("6", 10, "9384", "Showrooms, car dealers"),
    _cat("8", 3, "1925", "Hotels without restaurant"),
    _cat("9", 5, "6486", "Care homes"),
    _cat("10", 1, "7596", "Hospitals"),
    _cat("11", 50, "8712.64", "Offices, agencies"),
    _cat("12", 46, "6671.6", "Banks, professional offices"),
    _cat("13", 33, "4544", "Shops: clothes, shoes, books, hardware, durable goods"),
    _cat("14", 6, "702", "Newsagents, pharmacies, tobacconists"),
    _cat("15", 6, "1199", "Special shops: stamps, fabrics, carpets, antiques"),
    _cat("17", 20, "1417", "Hairdressers, barbers, beauticians"),
    _cat("18", 22, "2539.28", "Carpenters, plumbers, smiths, electricians"),
    _cat("19", 12, "566.2", "Body shops, car repair"),
    _cat("20", 75, "41282", "Industry with production buildings"),
    _cat("21", 68, "12733.32", "Craft production of specific goods"),
    _cat("22", 17, "4917", "Restaurants, pizzerias, pubs"),
    _cat("24", 17, "2427", "Bars, cafes, pastry shops"),
    _cat("25", 12, "4823.52", "Supermarkets, bakeries, butchers, food shops"),
    _cat("27", 4, "233", "Greengrocers, fishmongers, florists, pizza by the slice"),
    _cat("30", 1, "96", "Discos, night clubs"),
)

# Centre of Sandrigo, used to place bins on a map.
TOWN_CENTRE_LAT = 45.6600
TOWN_CENTRE_LON = 11.5990
