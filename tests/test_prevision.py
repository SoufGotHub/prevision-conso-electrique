import datetime as dt
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from conso import evaluation, quotidien
from conso.mesures import erreurs, intervalle_ecart
from conso.modele import PARAMETRES
from conso.variables import construire

RAPIDE = PARAMETRES | {"n_estimators": 60, "learning_rate": 0.15}


def test_erreurs():
    m = erreurs([100, 200], [110, 180])
    assert m["mae"] == 15 and m["mape"] == pytest.approx(10) and m["biais"] == -5


def test_intervalle_contient_un_ecart_constant():
    jours = np.repeat(np.arange(60), 48)
    bas, haut = intervalle_ecart(jours, np.full(len(jours), 7.0), np.full(len(jours), 2.0), tirages=50)
    assert bas == haut == 5


def test_le_modele_bat_la_reference(table):
    p = evaluation.rejouer(construire(table), "2025-04-01", "2025-04-30", RAPIDE)
    r = evaluation.resumer(p)
    assert r["jours"] == 30
    assert r["modele"]["mae"] < r["reference"]["mae"]


def test_changer_le_mois_prevu_ne_change_pas_sa_prevision_du_premier_jour(table):
    """Le modèle d'avril ne doit pas apprendre sur avril."""
    fausse = table.copy()
    fausse.loc[fausse["jour"] >= "2025-04-01", "consommation"] *= 2
    a, b = (evaluation.rejouer(construire(t), "2025-04-01", "2025-04-01", RAPIDE) for t in (table, fausse))
    np.testing.assert_allclose(a["modele"], b["modele"])


@pytest.mark.parametrize(("jour", "nombre"), [("2025-03-30", 46), ("2025-10-26", 50), ("2025-06-01", 48)])
def test_lignes_du_jour(table, jour, nombre):
    t = quotidien.ajouter_lignes_du_jour(table[table["jour"] < "2025-03-30"], jour)
    assert (t["jour"] == jour).sum() == nombre


def test_prevision_refusee_avant_10_h():
    with pytest.raises(SystemExit):
        quotidien.executer(dt.datetime(2025, 4, 1, 9, 0, tzinfo=ZoneInfo("Europe/Paris")))


def test_prevision_enregistree_jamais_reecrite(table, tmp_path, monkeypatch):
    monkeypatch.setattr(quotidien.config, "SUIVI", tmp_path)
    monkeypatch.setattr(quotidien, "PREVISIONS", tmp_path / "previsions.csv")
    monkeypatch.setattr(quotidien, "SCORES", tmp_path / "scores.csv")
    monkeypatch.setattr(quotidien, "charger", lambda: table)
    monkeypatch.setattr(quotidien, "ajouter_meteo", lambda t: t)
    monkeypatch.setattr(quotidien, "enregistrer", lambda *_: None)
    midi = dt.datetime(2025, 4, 10, 12, 0, tzinfo=ZoneInfo("Europe/Paris"))
    quotidien.executer(midi)
    avant = (tmp_path / "previsions.csv").read_text()
    quotidien.executer(midi + dt.timedelta(hours=2))
    assert (tmp_path / "previsions.csv").read_text() == avant
    _, previsions, scores = quotidien.executer(midi + dt.timedelta(days=1))
    assert pd.to_datetime(previsions["jour"]).nunique() == 2
    assert len(scores) == 2
