"""Chaîne complète sur données fictives : DuckDB, dbt, modèle, API."""

import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from conso import api, collecte, config, modele
from conso.__main__ import transformer
from conso.quotidien import prevoir
from conso.variables import charger


@pytest.fixture(scope="module")
def client(table, tmp_path_factory):
    dossier = tmp_path_factory.mktemp("chaine")
    patch = pytest.MonkeyPatch()
    patch.setattr(config, "BASE", dossier / "conso.duckdb")
    patch.setattr(config, "MODELE", dossier / "modele.json")
    patch.setenv("CONSO_FRAICHEUR", "0")
    rte = table.rename(columns={"jour": "date", "prevision_rte": "prevision_j1"}).assign(nature="fictif")
    rte["date"] = rte["date"].dt.date
    rte = rte.drop(columns="temperature")
    # Une prévision lancée chaque jour à 0 h UTC, valable de 21 h à 48 h plus tard.
    par_heure = table.set_index("date_heure")["temperature"]
    meteo = pd.DataFrame(
        [
            {
                "lancee_le": jour,
                "date_heure": jour + pd.Timedelta(hours=h),
                "ville": "Paris",
                "poids": 1.0,
                "temperature": par_heure.asof(jour + pd.Timedelta(hours=h)),
            }
            for jour in pd.date_range("2025-01-01", "2025-04-30")
            for h in range(21, 49, 3)
        ]
    )
    collecte.ecrire(
        {
            # Le recouvrement vérifie que les données consolidées passent avant le temps réel.
            "rte_consolide": rte[rte["date_heure"] < "2025-03-01"],
            "rte_temps_reel": rte[rte["date_heure"] >= "2025-02-20"].assign(
                consommation=lambda t: t["consommation"].where(t["date_heure"] >= "2025-03-01", 30000)
            ),
            "meteo": meteo,
        }
    )
    transformer()
    lue = charger()
    _, appris = prevoir(lue, "2025-04-29")
    modele.enregistrer(appris, {"entraine_le": "test"})
    patch.setattr(api, "maintenant", lambda: dt.datetime(2025, 4, 28, 12, tzinfo=ZoneInfo("Europe/Paris")))
    yield TestClient(api.app)
    patch.undo()


def test_dbt_garde_les_donnees_consolidees(client, table):
    lue = charger()
    assert len(lue) == len(table)
    assert lue["consommation"].to_numpy() == pytest.approx(table["consommation"].to_numpy())


def test_chaque_jour_utilise_la_prevision_de_la_veille(client):
    """Une demi-heure ne doit avoir qu'une température, et aucun jour couvert ne doit avoir de trou."""
    lue = charger()
    assert lue["date_heure"].is_unique
    assert lue.loc[lue["jour"] > "2025-01-01", "temperature"].notna().all()


def test_api_sante(client):
    assert client.get("/sante").json()["etat"] == "ok"


def test_api_prevision(client):
    reponse = client.get("/prevision").json()
    assert reponse["jour"] == "2025-04-29"
    assert len(reponse["points"]) == 48
    froid = client.get("/prevision", params={"ecart_temperature": -5}).json()
    assert froid["moyenne"] > reponse["moyenne"]


def test_api_refuse_un_ecart_absurde(client):
    assert client.get("/prevision", params={"ecart_temperature": 50}).status_code == 422
