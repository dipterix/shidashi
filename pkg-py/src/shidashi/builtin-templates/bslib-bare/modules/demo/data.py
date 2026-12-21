"""Example data for the plots and the tables.

R's datasets (AirPassengers, iris) do not come with Python, so the data is
made up here, with the same columns, from a fixed seed.
"""

import math
import random

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
SPECIES = ("setosa", "versicolor", "virginica")
IRIS_COLUMNS = ("Sepal.Length", "Sepal.Width", "Petal.Length", "Petal.Width")

# the first rows of R's airquality, as the R page shows them, renamed
SALES_TABLE: dict[str, list[object]] = {
    "Department": [41, 36, 12, 18, "NA", 28],
    "# Transactions": [190, 118, 149, 313, "NA", "NA"],
    "Revenue (x$1000)": [7.4, 8.0, 12.6, 11.5, 14.3, 14.9],
    "Returned": [67, 72, 74, 62, 56, 66],
    "Month": [5, 5, 5, 5, 5, 5],
    "Day": [1, 2, 3, 4, 5, 6],
}

# the share of each month in a year's total
_SEASON = (0.91, 0.88, 1.01, 0.97, 0.98, 1.11, 1.23, 1.22, 1.06, 0.92, 0.80, 0.90)

# mean and standard deviation of each column, by species
_IRIS = {
    "setosa": ((5.0, 0.35), (3.4, 0.38), (1.5, 0.17), (0.2, 0.1)),
    "versicolor": ((5.9, 0.52), (2.8, 0.31), (4.3, 0.47), (1.3, 0.2)),
    "virginica": ((6.6, 0.64), (3.0, 0.32), (5.6, 0.55), (2.0, 0.27)),
}


def air_passengers() -> list[int]:
    """144 monthly totals that grow and peak each summer, as in R's
    AirPassengers."""
    rng = random.Random(1949)
    return [
        round(118 * math.exp(0.01 * t) * _SEASON[t % 12] * (1 + rng.gauss(0, 0.02)))
        for t in range(144)
    ]


def iris() -> tuple[dict[str, list[float]], list[str]]:
    """150 flowers, 50 of each species: R's iris measurements by column, and
    the species of each flower."""
    rng = random.Random(1936)
    columns: dict[str, list[float]] = {column: [] for column in IRIS_COLUMNS}
    species: list[str] = []
    for name in SPECIES:
        for _ in range(50):
            for column, (mean, sd) in zip(IRIS_COLUMNS, _IRIS[name], strict=True):
                columns[column].append(max(0.1, round(rng.gauss(mean, sd), 1)))
            species.append(name)
    return columns, species
