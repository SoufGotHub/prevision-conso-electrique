"""Page de démonstration : un seul fichier HTML, sans dépendance externe."""

import json

import pandas as pd

from conso import config
from conso.quotidien import SCORES, lire_previsions
from conso.variables import charger

GABARIT = config.RACINE / "conso" / "page.html"


def _derniere_prevision():
    previsions = lire_previsions()
    if previsions.empty:
        raise SystemExit("Aucune prévision : lancez d'abord « python -m conso prevoir »")
    jour = previsions[previsions["jour"] == previsions["jour"].max()]
    rte = charger().set_index("date_heure")["prevision_rte"]
    jour = jour.assign(rte=jour["date_heure"].map(rte)).sort_values("date_heure")
    # La prévision de RTE peut arriver plus tard dans la journée : on ne montre pas de courbe trouée.
    complete = jour["rte"].notna().all()
    return {
        "jour": str(jour["jour"].iloc[0].date()),
        "faite_le": jour["faite_le"].iloc[0],
        "heures": jour["heure"].tolist(),
        "modele": jour["prevision"].tolist(),
        "rte": jour["rte"].tolist() if complete else None,
    }


def _test():
    resume = json.loads((config.RESULTATS / "test.json").read_text(encoding="utf-8"))
    par_jour = pd.read_csv(config.RESULTATS / "test_par_jour.csv", parse_dates=["jour"])
    semaines = par_jour.resample("W-MON", on="jour", label="left", closed="left").mean().round()
    return {
        "resume": resume,
        "semaines": [str(j.date()) for j in semaines.index],
        "modele": semaines["erreur_modele"].tolist(),
        "rte": semaines["erreur_rte_corrigee"].tolist(),
    }


def generer():
    scores = pd.read_csv(SCORES).tail(30).iloc[::-1] if SCORES.exists() else pd.DataFrame()
    contenu = {
        "prevision": _derniere_prevision(),
        "test": _test(),
        "scores": scores.to_dict("records"),
    }
    donnees = json.dumps(contenu, ensure_ascii=False).replace("<", "\\u003c")
    config.SITE.mkdir(exist_ok=True)
    sortie = config.SITE / "index.html"
    sortie.write_text(
        GABARIT.read_text(encoding="utf-8").replace("/*DONNEES*/null", donnees), encoding="utf-8"
    )
    return sortie
