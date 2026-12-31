import numpy as np
import pandas as pd
import pytest
import requests

from conso import collecte, meteo, reseau


class Reponse:
    def __init__(self, code, contenu=None):
        self.status_code, self.contenu = code, contenu

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(response=self)

    def json(self):
        return self.contenu


def test_reessaie_apres_une_panne(monkeypatch):
    reponses = iter([Reponse(503), Reponse(429), Reponse(200, [1])])
    attentes = []
    monkeypatch.setattr(reseau.requests, "get", lambda *a, **k: next(reponses))
    monkeypatch.setattr(reseau.time, "sleep", attentes.append)
    assert reseau.telecharger("https://exemple.test").json() == [1]
    assert attentes == [5, 10]


def test_requete_invalide_sans_nouvel_essai(monkeypatch):
    monkeypatch.setattr(reseau.requests, "get", lambda *a, **k: Reponse(400))
    monkeypatch.setattr(reseau.time, "sleep", lambda _: pytest.fail("ne doit pas attendre"))
    with pytest.raises(requests.HTTPError):
        reseau.telecharger("https://exemple.test")


def test_rte_garde_les_jours_demandes(monkeypatch):
    commun = {"heure": "00:00", "nature": "x", "consommation": 1, "prevision_j1": None}
    lignes = [
        {"date_heure": "2023-12-30T23:00:00+00:00", "date": "2023-12-31", **commun},
        {"date_heure": "2023-12-31T23:00:00+00:00", "date": "2024-01-01", **commun},
    ]
    monkeypatch.setattr(collecte, "telecharger", lambda *a: Reponse(200, lignes))
    table = collecte.lire_rte("jeu", "2024-01-01")
    assert table["date_heure"].tolist() == [pd.Timestamp("2023-12-31 23:00")]


def test_position_de_la_temperature():
    index = "1:0:d=2026010100:PRMSL:mean sea level:x\n2:100:d=x:TMP:2 m above ground:x\n3:250:d=x:DPT:2 m:x"
    assert meteo.plage_temperature(index) == (100, 249)


def test_interpolation_bilineaire():
    """Sur une grille qui vaut latitude + longitude, l'interpolation doit être exacte."""
    latitudes, longitudes = 90 - np.arange(361) / 2, np.arange(720) / 2
    grille = latitudes[:, None] + longitudes[None, :]
    assert meteo.interpoler(grille, 45.76, 4.84) == pytest.approx(50.60)
    assert meteo.interpoler(grille, 44.84, -0.7) == pytest.approx(44.84 + 359.3)


def test_archive_non_retelechargee(tmp_path, monkeypatch):
    archive = pd.DataFrame(
        {"lancee_le": pd.to_datetime(["2026-01-01", "2026-01-02"]), "temperature": [1.0, 2.0]}
    )
    archive.to_parquet(tmp_path / "meteo.parquet")
    demandes = []
    monkeypatch.setattr(meteo.config, "ARCHIVE_METEO", tmp_path / "meteo.parquet")
    monkeypatch.setattr(meteo, "lire_jours", lambda j: demandes.extend(j) or archive.iloc[:0])
    assert len(meteo.lire("2026-01-01", "2026-01-03")) == 2
    assert demandes == [pd.Timestamp("2026-01-03")]
