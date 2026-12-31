import numpy as np
import pandas as pd
import pytest


@pytest.fixture(scope="session")
def table():
    """Quatre mois fictifs, passage à l'heure d'été compris, au format de demi_heures."""
    utc = pd.date_range("2025-01-01", "2025-05-01", freq="30min", tz="Europe/Paris", inclusive="left")
    heures = utc.hour + utc.minute / 60
    temperature = 8 - 6 * np.cos(2 * np.pi * utc.day_of_year / 365) + 3 * np.sin((heures - 9) * np.pi / 12)
    hasard = np.random.default_rng(0)
    conso = 45000 + 1800 * (15 - temperature) + 5000 * np.sin((heures - 6) * np.pi / 12)
    conso = conso - 6000 * (utc.day_of_week >= 5) + hasard.normal(0, 300, len(utc))
    return pd.DataFrame(
        {
            "date_heure": utc.tz_convert("UTC").tz_localize(None),
            "jour": utc.tz_localize(None).normalize(),
            "heure": utc.strftime("%H:%M"),
            "consommation": conso,
            "prevision_rte": conso + hasard.normal(0, 500, len(utc)),
            "temperature": temperature,
        }
    )
