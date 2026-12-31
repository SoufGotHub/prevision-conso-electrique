"""Mesures d'erreur et intervalle de confiance."""

import numpy as np
import pandas as pd


def erreurs(reel, prevu):
    ecart = np.asarray(prevu, dtype=float) - np.asarray(reel, dtype=float)
    return {
        "mae": float(np.abs(ecart).mean()),
        "rmse": float(np.sqrt((ecart**2).mean())),
        "mape": float((np.abs(ecart) / np.asarray(reel, dtype=float)).mean() * 100),
        "biais": float(ecart.mean()),
    }


def intervalle_ecart(jours, erreur_a, erreur_b, tirages=2000, bloc=7, graine=42):
    """IC à 95 % de MAE(a) - MAE(b), par bootstrap sur des blocs d'une semaine.

    Les erreurs de deux jours voisins se ressemblent : tirer des demi-heures au hasard donnerait
    un intervalle trop étroit.
    """
    ecarts = pd.Series(np.asarray(erreur_a) - np.asarray(erreur_b)).groupby(np.asarray(jours)).mean()
    valeurs = ecarts.to_numpy()
    if len(valeurs) < 2 * bloc:
        raise ValueError("Pas assez de jours pour un intervalle")
    hasard = np.random.default_rng(graine)
    nb_blocs = int(np.ceil(len(valeurs) / bloc))
    departs = hasard.integers(0, len(valeurs) - bloc + 1, size=(tirages, nb_blocs))
    indices = (departs[..., None] + np.arange(bloc)).reshape(tirages, -1)[:, : len(valeurs)]
    bas, haut = np.percentile(valeurs[indices].mean(axis=1), [2.5, 97.5])
    return float(bas), float(haut)
