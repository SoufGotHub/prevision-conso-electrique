"""Télécharge les données RTE et météo, puis les écrit telles quelles dans DuckDB."""

import datetime as dt

import duckdb
import pandas as pd

from conso import config, meteo
from conso.reseau import telecharger

RTE = "https://odre.opendatasoft.com/api/explore/v2.1/catalog/datasets/{jeu}/exports/json"
COLONNES_RTE = ["date_heure", "date", "heure", "nature", "consommation", "prevision_j1"]


def lire_rte(jeu, debut):
    # On demande un jour de plus : le filtre est en UTC, alors que les jours sont en heure de Paris.
    veille = (pd.Timestamp(debut) - pd.Timedelta(days=1)).date()
    filtre = {"select": ",".join(COLONNES_RTE), "where": f"date_heure >= date'{veille}'"}
    lignes = telecharger(RTE.format(jeu=jeu), filtre).json()
    table = pd.DataFrame(lignes, columns=COLONNES_RTE)
    if table.empty:
        raise ValueError(f"Aucune donnée reçue pour {jeu}")
    table["date_heure"] = pd.to_datetime(table["date_heure"], utc=True).dt.tz_localize(None)
    table["date"] = pd.to_datetime(table["date"]).dt.date
    for colonne in ("consommation", "prevision_j1"):
        table[colonne] = pd.to_numeric(table[colonne], errors="coerce")
    return table[table["date"] >= pd.Timestamp(debut).date()].reset_index(drop=True)


def ecrire(tables, base=None):
    base = base or config.BASE
    base.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(base)) as connexion:
        connexion.execute("create schema if not exists brut")
        for nom, table in tables.items():
            connexion.register("entree", table)
            connexion.execute(f"create or replace table brut.{nom} as select * from entree")
            connexion.unregister("entree")


def collecter(debut=config.DEBUT):
    aujourdhui = dt.datetime.now(dt.UTC).date()
    tables = {
        "rte_consolide": lire_rte("eco2mix-national-cons-def", debut),
        "rte_temps_reel": lire_rte("eco2mix-national-tr", debut),
        "meteo": meteo.lire(debut, aujourdhui),
    }
    ecrire(tables)
    return {nom: len(table) for nom, table in tables.items()}
