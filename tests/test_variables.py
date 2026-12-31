import pandas as pd
import pytest

from conso.quotidien import masquer_futur
from conso.variables import COLONNES, _calendrier, construire


@pytest.mark.parametrize("jour", ["2025-03-12", "2025-03-30", "2025-03-31"])
def test_aucune_variable_ne_voit_le_futur(table, jour):
    """Effacer tout ce qui suit la veille à 10 h ne doit rien changer aux variables du jour."""
    jour = pd.Timestamp(jour)
    complet = construire(table)
    limite = construire(masquer_futur(table, jour))
    pd.testing.assert_frame_equal(
        complet.loc[complet["jour"] == jour, COLONNES], limite.loc[limite["jour"] == jour, COLONNES]
    )


def test_decalage_en_heure_locale(table):
    """Après le changement d'heure, 8 h est comparé à 8 h, pas à 7 h."""
    t = construire(table).set_index(["jour", "heure"])
    brut = table.set_index(["jour", "heure"])["consommation"]
    apres, avant = pd.Timestamp("2025-04-01"), pd.Timestamp("2025-03-25")
    assert t.loc[(apres, "08:00"), "conso_j7"] == pytest.approx(brut.loc[(avant, "08:00")])


def test_nombre_de_lignes_conserve(table):
    assert len(construire(table)) == len(table)


def test_calendrier():
    c = _calendrier(pd.to_datetime(["2025-05-01", "2025-05-02", "2025-05-05"])).set_index("jour")
    assert c["ferie"].tolist() == [1, 0, 0]
    assert c["pont"].tolist() == [0, 1, 0]
