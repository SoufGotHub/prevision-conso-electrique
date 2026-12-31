"""Prévision du lendemain et suivi des erreurs passées."""

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd

from conso import config
from conso.modele import enregistrer, entrainer
from conso.variables import charger, construire, utilisables

PREVISIONS = config.SUIVI / "previsions.csv"
SCORES = config.SUIVI / "scores.csv"


def maintenant():
    return dt.datetime.now(ZoneInfo(config.FUSEAU))


def ajouter_lignes_du_jour(table, jour):
    """Garantit une ligne par demi-heure du jour visé, même si RTE ne l'a pas encore publié."""
    jour = pd.Timestamp(jour)
    locales = pd.date_range(
        jour, jour + pd.Timedelta(days=1), freq="30min", inclusive="left", tz=config.FUSEAU
    )
    attendues = pd.DataFrame(
        {
            "date_heure": locales.tz_convert("UTC").tz_localize(None),
            "jour": jour,
            "heure": locales.strftime("%H:%M"),
        }
    )
    manquantes = attendues[~attendues["date_heure"].isin(table["date_heure"])]
    return pd.concat([table, manquantes], ignore_index=True)


def ajouter_meteo(table, base=None):
    """Complète la température des lignes ajoutées."""
    import duckdb

    with duckdb.connect(str(base or config.BASE), read_only=True) as connexion:
        meteo = connexion.execute(
            "select date_heure, cast(jour as timestamp) as jour, temperature as prevue from prep_meteo"
        ).df()
    prevue = table[["date_heure", "jour"]].merge(meteo, on=["date_heure", "jour"], how="left")["prevue"]
    return table.assign(temperature=table["temperature"].fillna(pd.Series(prevue.to_numpy(), table.index)))


def masquer_futur(table, jour):
    """Efface la consommation postérieure à l'heure limite : la veille du jour visé, à 10 h."""
    veille = pd.Timestamp(jour) - pd.Timedelta(days=1)
    limite = f"{config.HEURE_LIMITE:02d}:00"
    inconnue = (table["jour"] > veille) | ((table["jour"] == veille) & (table["heure"] >= limite))
    return table.assign(consommation=table["consommation"].mask(inconnue))


def prevoir(table, jour, modele=None):
    """Prévoit un jour avec ce qui était connu la veille à 10 h. Entraîne le modèle si besoin."""
    jour = pd.Timestamp(jour)
    donnees = construire(masquer_futur(table, jour))
    if modele is None:
        modele = entrainer(donnees[donnees["jour"] < jour - pd.Timedelta(days=1)])
    lignes = utilisables(donnees[donnees["jour"] == jour])
    if len(lignes) < 46:
        raise ValueError(f"Données insuffisantes pour prévoir le {jour.date()} : {len(lignes)} demi-heures")
    prevision = lignes[["date_heure", "jour", "heure"]].assign(prevision=modele.predire(lignes).round())
    return prevision, modele


def calculer_scores(table, previsions):
    """Erreur moyenne de chaque jour terminé, pour le modèle et pour RTE."""
    reel = table[["date_heure", "consommation", "prevision_rte"]].dropna()
    suivi = previsions.merge(reel, on="date_heure")
    suivi["erreur_modele"] = (suivi["prevision"] - suivi["consommation"]).abs()
    suivi["erreur_rte"] = (suivi["prevision_rte"] - suivi["consommation"]).abs()
    scores = suivi.groupby("jour").agg(
        mae_modele=("erreur_modele", "mean"),
        mae_rte=("erreur_rte", "mean"),
        consommation_moyenne=("consommation", "mean"),
        demi_heures=("consommation", "size"),
    )
    return scores[scores["demi_heures"] >= 46].round(1).reset_index()


def lire_previsions():
    if not PREVISIONS.exists():
        return pd.DataFrame(columns=["date_heure", "jour", "heure", "prevision", "faite_le"])
    return pd.read_csv(PREVISIONS, parse_dates=["date_heure", "jour"])


def executer(instant=None):
    """Étape quotidienne. Une prévision enregistrée n'est jamais réécrite."""
    instant = instant or maintenant()
    if instant.hour < config.HEURE_LIMITE:
        raise SystemExit(f"À lancer après {config.HEURE_LIMITE} h, heure de Paris")
    demain = pd.Timestamp(instant.date() + dt.timedelta(days=1))
    table = ajouter_meteo(ajouter_lignes_du_jour(charger(), demain))
    config.SUIVI.mkdir(exist_ok=True)

    previsions = lire_previsions()
    prevision, modele = prevoir(table, demain)
    enregistrer(
        modele,
        {"entraine_le": instant.isoformat(timespec="minutes"), "jour_prevu": str(demain.date())},
    )
    if not (pd.to_datetime(previsions["jour"]) == demain).any():
        prevision["faite_le"] = instant.isoformat(timespec="minutes")
        previsions = prevision if previsions.empty else pd.concat([previsions, prevision])
        previsions.to_csv(PREVISIONS, index=False)
    scores = calculer_scores(table, previsions)
    scores.to_csv(SCORES, index=False)
    return demain, previsions, scores
