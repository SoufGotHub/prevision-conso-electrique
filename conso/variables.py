"""Variables du modèle, limitées à ce qui est connu la veille à 10 h (heure de Paris)."""

import duckdb
import holidays
import numpy as np
import pandas as pd

from conso import config

DECALAGES = (2, 7, 8, 14)

# Besoins de chauffage et de climatisation, en écart avec la semaine précédente.
LINEAIRES = [
    "ecart_chauffage_j7",
    "ecart_clim_j7",
    "ecart_chauffage_matin",
    "ecart_clim_matin",
    "evolution_matin",
]

COLONNES = [
    "creneau", "jour_semaine", "saison_sin", "saison_cos",
    "ferie", "veille_ferie", "lendemain_ferie", "pont", "fetes",
    "temperature", "temp_24h", "temp_72h", "temp_moy_jour",
    "ecart_temp_j2", "ecart_temp_j7", "ecart_moy_j2", "ecart_moy_j7",
    "conso_j2", "conso_j7", "conso_j8", "conso_j14",
    "matin_veille", "ferie_j2", "ferie_j7",
    "chauffage", "clim", "ecart_chauffage_j2", *LINEAIRES,
]  # fmt: skip


def charger(base=None):
    with duckdb.connect(str(base or config.BASE), read_only=True) as connexion:
        table = connexion.execute(
            "select date_heure, jour, heure, consommation, prevision_rte, temperature "
            "from demi_heures order by date_heure"
        ).df()
    table["jour"] = pd.to_datetime(table["jour"])
    return table


def _calendrier(jours):
    """Une ligne par jour, avec les fériés et les ponts."""
    jours = pd.DatetimeIndex(jours)
    annees = range(jours.min().year - 1, jours.max().year + 2)
    feries = set(pd.to_datetime(list(holidays.France(years=annees))))
    jour = pd.Timedelta(days=1)

    def est_ferie(j):
        return j in feries

    def est_pont(j):
        vendredi = j.day_of_week == 4 and est_ferie(j - jour)
        lundi = j.day_of_week == 0 and est_ferie(j + jour)
        return (vendredi or lundi) and not est_ferie(j)

    angle = 2 * np.pi * jours.day_of_year.to_numpy() / 365.25
    return pd.DataFrame(
        {
            "jour": jours,
            "jour_semaine": jours.day_of_week,
            "saison_sin": np.sin(angle),
            "saison_cos": np.cos(angle),
            "ferie": [int(est_ferie(j)) for j in jours],
            "veille_ferie": [int(est_ferie(j + jour)) for j in jours],
            "lendemain_ferie": [int(est_ferie(j - jour)) for j in jours],
            "pont": [int(est_pont(j)) for j in jours],
            "fetes": [int((j.month, j.day) >= (12, 24) or (j.month, j.day) == (1, 1)) for j in jours],
            "ferie_j2": [int(est_ferie(j - 2 * jour)) for j in jours],
            "ferie_j7": [int(est_ferie(j - 7 * jour)) for j in jours],
        }
    )


def construire(table):
    """Ajoute les variables. Chaque ligne du jour J n'utilise que J-1 avant 10 h, ou plus ancien."""
    t = table.sort_values("date_heure").reset_index(drop=True).copy()
    t["creneau"] = t["heure"].str[:2].astype(int) + t["heure"].str[3:].astype(int) / 60

    # Températures prévues, donc connues à l'avance : les moyennes glissantes ne trichent pas.
    glissante = t.set_index("date_heure")["temperature"]
    t["temp_24h"] = glissante.rolling("24h", min_periods=40).mean().to_numpy()
    t["temp_72h"] = glissante.rolling("72h", min_periods=120).mean().to_numpy()
    # Les bâtiments gardent la chaleur : la température des heures précédentes compte aussi.
    ressentie = 0.3 * t["temperature"] + 0.5 * t["temp_24h"] + 0.2 * t["temp_72h"]
    t["chauffage"] = (15 - ressentie).clip(lower=0)
    t["clim"] = ((t["temperature"] + t["temp_24h"]) / 2 - 20).clip(lower=0)

    par_jour = t.groupby("jour").agg(temp_moy_jour=("temperature", "mean"))
    matin = t[t["creneau"] < config.HEURE_LIMITE].groupby("jour")["consommation"]
    # Une matinée incomplète est ignorée plutôt que moyennée de travers.
    par_jour["matin"] = matin.mean().where(matin.count() >= 18)
    for besoin in ("chauffage", "clim"):
        par_jour[f"{besoin}_matin"] = t[t["creneau"] < config.HEURE_LIMITE].groupby("jour")[besoin].mean()
    t = t.merge(par_jour[["temp_moy_jour"]], left_on="jour", right_index=True, how="left")

    # Au passage à l'heure d'hiver, 2 h existe deux fois : on prend la moyenne.
    creneaux = t.groupby(["jour", "creneau"], as_index=False)[
        ["consommation", "temperature", "chauffage", "clim"]
    ].mean()
    for k in DECALAGES:
        noms = {"consommation": "conso", "temperature": "temp", "chauffage": "chauffage", "clim": "clim"}
        passe = creneaux.rename(columns={ancien: f"{nom}_j{k}" for ancien, nom in noms.items()})
        passe = passe.assign(jour=passe["jour"] + pd.Timedelta(days=k))
        t = t.merge(passe, on=["jour", "creneau"], how="left")

    def du_jour(colonne, k):
        return (t["jour"] - pd.Timedelta(days=k)).map(par_jour[colonne])

    t["ecart_temp_j2"] = t["temperature"] - t["temp_j2"]
    t["ecart_temp_j7"] = t["temperature"] - t["temp_j7"]
    t["ecart_moy_j2"] = t["temp_moy_jour"] - du_jour("temp_moy_jour", 2)
    t["ecart_moy_j7"] = t["temp_moy_jour"] - du_jour("temp_moy_jour", 7)
    t["matin_veille"] = du_jour("matin", 1)
    t["evolution_matin"] = t["matin_veille"] - du_jour("matin", 8)

    t["ecart_chauffage_j2"] = t["chauffage"] - t["chauffage_j2"]
    for besoin in ("chauffage", "clim"):
        t[f"ecart_{besoin}_j7"] = t[besoin] - t[f"{besoin}_j7"]
        t[f"ecart_{besoin}_matin"] = du_jour(f"{besoin}_matin", 1) - du_jour(f"{besoin}_matin", 8)

    calendrier = _calendrier(sorted(t["jour"].unique()))
    t = t.merge(calendrier, on="jour", how="left")
    return t.sort_values("date_heure").reset_index(drop=True)


def utilisables(t):
    """Lignes dont les variables indispensables sont connues."""
    return t.dropna(subset=["conso_j2", "conso_j7", *LINEAIRES])
