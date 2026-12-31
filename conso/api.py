"""API de prévision. Documentation interactive : /docs"""

import datetime as dt
from functools import lru_cache
from typing import Annotated

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from conso import config
from conso.modele import charger as charger_modele
from conso.quotidien import ajouter_lignes_du_jour, ajouter_meteo, maintenant, prevoir
from conso.variables import charger

app = FastAPI(
    title="Prévision de la consommation électrique",
    description="Consommation française du lendemain, par demi-heure.",
    version="1.0.0",
)


class Point(BaseModel):
    date_heure: dt.datetime
    heure: str
    prevision: float


class Prevision(BaseModel):
    jour: dt.date
    ecart_temperature: float
    moyenne: float
    pointe: float
    heure_pointe: str
    points: list[Point]


@lru_cache(maxsize=1)
def _ressources(_version):
    return charger(), *charger_modele()


def ressources():
    try:
        # Recharge le modèle et la base quand le pipeline quotidien les a remplacés.
        version = (config.BASE.stat().st_mtime, config.MODELE.stat().st_mtime)
        return _ressources(version)
    except FileNotFoundError as erreur:
        raise HTTPException(503, "Modèle ou données absents : lancez « python -m conso tout »") from erreur


@app.get("/sante")
def sante():
    table, _, infos = ressources()
    derniere = table.dropna(subset=["consommation"])["date_heure"].max()
    return {"etat": "ok", "derniere_mesure_utc": derniere, "modele": infos}


@app.get("/prevision")
def prevision(
    ecart_temperature: Annotated[
        float, Query(ge=-10, le=10, description="Degrés ajoutés à la température du jour prévu")
    ] = 0.0,
) -> Prevision:
    """Prévision de demain, avec un scénario plus chaud ou plus froid si besoin."""
    table, modele, _ = ressources()
    jour = pd.Timestamp(maintenant().date() + dt.timedelta(days=1))
    table = ajouter_meteo(ajouter_lignes_du_jour(table, jour))
    table.loc[table["jour"] == jour, "temperature"] += ecart_temperature
    try:
        resultat, _ = prevoir(table, jour, modele)
    except ValueError as erreur:
        raise HTTPException(503, str(erreur)) from erreur
    pointe = resultat.loc[resultat["prevision"].idxmax()]
    return Prevision(
        jour=jour.date(),
        ecart_temperature=ecart_temperature,
        moyenne=round(float(resultat["prevision"].mean())),
        pointe=float(pointe["prevision"]),
        heure_pointe=pointe["heure"],
        points=resultat[["date_heure", "heure", "prevision"]].to_dict("records"),
    )
