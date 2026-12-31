"""Modèle en deux étages : une régression linéaire, puis XGBoost sur ce qu'elle n'explique pas.

Les deux étages prévoient l'écart avec la même demi-heure de la semaine précédente. La régression
suit l'effet du froid et de la chaleur, même au-delà des valeurs déjà vues, ce que des arbres ne
savent pas faire. XGBoost corrige ensuite selon l'heure, le jour, la saison et les fériés.
"""

import json
from dataclasses import dataclass

import numpy as np
import xgboost as xgb
from sklearn.linear_model import LinearRegression

from conso import config
from conso.variables import COLONNES, LINEAIRES, utilisables

PARAMETRES = {
    "n_estimators": 700,
    "learning_rate": 0.04,
    "max_depth": 6,
    "min_child_weight": 20,
    "subsample": 0.8,
    "colsample_bytree": 0.6,
    "reg_lambda": 5.0,
    "objective": "reg:squarederror",
    "random_state": 42,
    "n_jobs": -1,
}


@dataclass
class Modele:
    coefficients: np.ndarray
    constante: float
    arbres: xgb.XGBRegressor

    def etage_lineaire(self, donnees):
        return donnees[LINEAIRES].to_numpy() @ self.coefficients + self.constante

    def predire(self, donnees):
        return donnees["conso_j7"] + self.etage_lineaire(donnees) + self.arbres.predict(donnees[COLONNES])


def entrainer(donnees, parametres=None):
    utiles = utilisables(donnees).dropna(subset=["consommation"])
    if utiles.empty:
        raise ValueError("Aucune ligne utilisable pour l'entraînement")
    ecart = utiles["consommation"] - utiles["conso_j7"]
    # Les fériés faussent la relation avec la température : la régression les ignore.
    ordinaires = utiles[["ferie", "ferie_j7", "lendemain_ferie", "pont", "fetes"]].sum(axis=1) == 0
    lineaire = LinearRegression().fit(utiles.loc[ordinaires, LINEAIRES].to_numpy(), ecart[ordinaires])
    modele = Modele(
        lineaire.coef_, float(lineaire.intercept_), xgb.XGBRegressor(**(parametres or PARAMETRES))
    )
    modele.arbres.fit(utiles[COLONNES], ecart - modele.etage_lineaire(utiles))
    return modele


def reference(donnees):
    """Référence naïve : la même demi-heure, sept jours plus tôt."""
    return donnees["conso_j7"]


def _chemin_infos():
    return config.MODELE.with_suffix(".infos.json")


def enregistrer(modele, infos):
    config.MODELE.parent.mkdir(parents=True, exist_ok=True)
    modele.arbres.save_model(config.MODELE)
    lineaire = {"coefficients": modele.coefficients.tolist(), "constante": modele.constante}
    contenu = {"infos": infos, "lineaire": lineaire}
    _chemin_infos().write_text(json.dumps(contenu, indent=2, ensure_ascii=False), encoding="utf-8")


def charger():
    contenu = json.loads(_chemin_infos().read_text(encoding="utf-8"))
    arbres = xgb.XGBRegressor()
    arbres.load_model(config.MODELE)
    lineaire = contenu["lineaire"]
    return Modele(np.array(lineaire["coefficients"]), lineaire["constante"], arbres), contenu["infos"]
