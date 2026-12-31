"""Réglages communs à toutes les étapes."""

import os
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
BASE = Path(os.environ.get("CONSO_BASE", RACINE / "donnees" / "conso.duckdb"))
MODELE = Path(os.environ.get("CONSO_MODELE", RACINE / "modeles" / "modele.json"))
ARCHIVE_METEO = RACINE / "archive" / "meteo.parquet"
SUIVI = RACINE / "suivi"
RESULTATS = RACINE / "resultats"
SITE = RACINE / "site"

FUSEAU = "Europe/Paris"

# 2022 à 2024 pour apprendre, 2025 pour choisir le modèle, 2026 pour le tester.
DEBUT = "2022-01-01"

# La prévision du jour J utilise la consommation connue la veille à 10 h, heure de Paris.
HEURE_LIMITE = 10

# Villes et poids (ordre de grandeur de la population de leur région). Choix manuel, non optimisé.
VILLES = {
    "Paris": (48.85, 2.35, 0.20),
    "Lyon": (45.76, 4.84, 0.14),
    "Lille": (50.63, 3.06, 0.13),
    "Marseille": (43.30, 5.37, 0.11),
    "Toulouse": (43.60, 1.44, 0.11),
    "Bordeaux": (44.84, -0.58, 0.11),
    "Nantes": (47.22, -1.55, 0.11),
    "Strasbourg": (48.57, 7.75, 0.09),
}
