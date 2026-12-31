"""Évaluation dans l'ordre du temps : réentraînement au début de chaque mois."""

import json
import os

import pandas as pd

from conso import config
from conso.mesures import erreurs, intervalle_ecart
from conso.modele import PARAMETRES, entrainer, reference
from conso.variables import charger, construire, utilisables


def corriger_rte(donnees, jours=28):
    """Prévision de RTE, corrigée de son écart moyen récent.

    La consommation consolidée est en moyenne plus haute d'environ 1 000 MW que la prévision
    publiée la veille. Comparer sans correction avantagerait notre modèle, qui apprend directement
    sur la donnée consolidée. La correction du jour J s'arrête à J-2, comme pour notre modèle.
    """
    par_jour = (donnees["consommation"] - donnees["prevision_rte"]).groupby(donnees["jour"]).mean()
    par_jour = par_jour.asfreq("D")
    ecart = par_jour.rolling(jours, min_periods=jours // 2).mean().shift(2)
    return donnees["prevision_rte"] + donnees["jour"].map(ecart)


def rejouer(donnees, debut, fin, parametres=None):
    """Prévoit chaque mois avec un modèle qui n'a vu que les mois précédents."""
    donnees = donnees.assign(rte_corrigee=corriger_rte(donnees))
    morceaux = []
    for mois in pd.date_range(pd.Timestamp(debut).replace(day=1), fin, freq="MS"):
        # Le 1er du mois est prévu la veille : le dernier jour complet connu est l'avant-veille.
        passe = donnees[donnees["jour"] < mois - pd.Timedelta(days=1)]
        dans_mois = (donnees["jour"] >= max(mois, pd.Timestamp(debut))) & (
            donnees["jour"] < min(mois + pd.DateOffset(months=1), pd.Timestamp(fin) + pd.Timedelta(days=1))
        )
        futur = utilisables(donnees[dans_mois]).dropna(subset=["consommation", "rte_corrigee"])
        if futur.empty:
            continue
        modele = entrainer(passe, parametres)
        morceaux.append(
            futur[["date_heure", "jour", "heure", "consommation", "prevision_rte", "rte_corrigee"]].assign(
                modele=modele.predire(futur), reference=reference(futur)
            )
        )
    return pd.concat(morceaux, ignore_index=True)


def resumer(previsions):
    reel = previsions["consommation"]
    colonnes = {
        "reference": "reference",
        "modele": "modele",
        "rte": "prevision_rte",
        "rte_corrigee": "rte_corrigee",
    }
    resume = {nom: erreurs(reel, previsions[colonne]) for nom, colonne in colonnes.items()}
    absolues = {nom: (previsions[colonne] - reel).abs() for nom, colonne in colonnes.items()}
    for rival in ("rte", "rte_corrigee"):
        resume[f"ecart_mae_avec_{rival}"] = {
            "valeur": resume["modele"]["mae"] - resume[rival]["mae"],
            "ic95": list(intervalle_ecart(previsions["jour"], absolues["modele"], absolues[rival])),
        }
    resume["periode"] = [str(previsions["jour"].min().date()), str(previsions["jour"].max().date())]
    resume["jours"] = int(previsions["jour"].nunique())
    resume["demi_heures"] = len(previsions)
    return resume


def tableau(resume):
    noms = {
        "reference": "Même heure, semaine précédente",
        "modele": "**Mon modèle**",
        "rte": "Prévision officielle RTE",
        "rte_corrigee": "RTE, corrigée de son écart moyen récent",
    }
    lignes = ["| Prévision | MAE (MW) | RMSE (MW) | MAPE |", "|---|---:|---:|---:|"]
    for cle, nom in noms.items():
        m = resume[cle]
        lignes.append(f"| {nom} | {m['mae']:.0f} | {m['rmse']:.0f} | {m['mape']:.2f} % |")
    return "\n".join(lignes)


def evaluer(debut, fin, nom="test", suivre=True):
    donnees = construire(charger())
    previsions = rejouer(donnees, debut, fin)
    resume = resumer(previsions)
    config.RESULTATS.mkdir(exist_ok=True)
    (config.RESULTATS / f"{nom}.json").write_text(
        json.dumps(resume, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (config.RESULTATS / f"{nom}.md").write_text(tableau(resume) + "\n", encoding="utf-8")
    par_jour = previsions.assign(
        erreur_modele=(previsions["modele"] - previsions["consommation"]).abs(),
        erreur_rte_corrigee=(previsions["rte_corrigee"] - previsions["consommation"]).abs(),
    ).groupby("jour")[["erreur_modele", "erreur_rte_corrigee"]].mean().round(1)  # fmt: skip
    par_jour.to_csv(config.RESULTATS / f"{nom}_par_jour.csv")
    if suivre:
        _suivre_mlflow(nom, resume)
    return resume


def _suivre_mlflow(nom, resume):
    os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
    import mlflow

    mlflow.set_tracking_uri(f"sqlite:///{config.RACINE / 'mlflow.db'}")
    mlflow.set_experiment("prevision-conso")
    with mlflow.start_run(run_name=nom):
        mlflow.log_params(PARAMETRES | {"periode": " / ".join(resume["periode"])})
        for cle in ("reference", "modele", "rte", "rte_corrigee"):
            mlflow.log_metrics({f"{cle}_{m}": v for m, v in resume[cle].items()})
        for fichier in config.RESULTATS.glob(f"{nom}*"):
            mlflow.log_artifact(str(fichier))
