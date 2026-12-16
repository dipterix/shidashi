"""Example data for the plots and the table.

R's datasets (iris, cars) do not come with Python, so the data is made up
here, with the same columns, from a fixed seed.
"""

import random

SPECIES = ("setosa", "versicolor", "virginica")
IRIS_COLUMNS = ("Sepal.Length", "Sepal.Width", "Petal.Length", "Petal.Width")

# mean and standard deviation of each column, by species
_IRIS = {
    "setosa": ((5.0, 0.35), (3.4, 0.38), (1.5, 0.17), (0.2, 0.1)),
    "versicolor": ((5.9, 0.52), (2.8, 0.31), (4.3, 0.47), (1.3, 0.2)),
    "virginica": ((6.6, 0.64), (3.0, 0.32), (5.6, 0.55), (2.0, 0.27)),
}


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


def cars() -> tuple[list[int], list[int]]:
    """The speed (mph) and stopping distance (ft) of 50 cars, as in R's cars."""
    rng = random.Random(1920)
    speed = sorted(rng.randint(4, 25) for _ in range(50))
    dist = [max(2, round(-17.6 + 3.9 * s + rng.gauss(0, 15))) for s in speed]
    return speed, dist
