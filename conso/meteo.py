"""Températures prévues par le modèle américain GFS, lues dans l'archive publique de la NOAA.

Pour prévoir le jour J, on lit uniquement la prévision lancée à J-1, 0 h UTC. Elle est en ligne vers
4 h UTC, donc avant l'heure limite. La température observée n'est jamais utilisée.
"""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from conso import config
from conso.reseau import telecharger

GFS = "https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{jour:%Y%m%d}/00/atmos/gfs.t00z.pgrb2.0p50.f{h:03d}"
# En heure de Paris, le jour J va de 22 h ou 23 h UTC (J-1) à 22 h ou 23 h UTC (J).
ECHEANCES = range(21, 49, 3)


def plage_temperature(index):
    """Position de la température à 2 m dans le fichier, d'après son index."""
    lignes = index.splitlines()
    for ligne, suivante in zip(lignes, lignes[1:], strict=False):
        if ":TMP:2 m above ground:" in ligne:
            return int(ligne.split(":")[1]), int(suivante.split(":")[1]) - 1
    raise ValueError("Température à 2 m absente de l'index GFS")


def interpoler(grille, latitude, longitude):
    """Interpolation bilinéaire sur la grille mondiale de 0,5° (du nord au sud, puis d'ouest en est)."""
    y, x = (90 - latitude) * 2, (longitude % 360) * 2
    j, i = int(y), int(x)
    dy, dx = y - j, x - i
    haut = grille[j, i] * (1 - dx) + grille[j, (i + 1) % 720] * dx
    bas = grille[j + 1, i] * (1 - dx) + grille[j + 1, (i + 1) % 720] * dx
    return haut * (1 - dy) + bas * dy


def decoder(message):
    import eccodes

    grib = eccodes.codes_new_from_message(message)
    try:
        return eccodes.codes_get_values(grib).reshape(361, 720) - 273.15
    finally:
        eccodes.codes_release(grib)


def lire_echeance(jour, h):
    url = GFS.format(jour=jour, h=h)
    index = telecharger(url + ".idx", absent_accepte=True)
    if index is None:
        return []
    debut, fin = plage_temperature(index.text)
    grille = decoder(telecharger(url, entetes={"Range": f"bytes={debut}-{fin}"}).content)
    return [
        {
            "lancee_le": jour,
            "date_heure": jour + pd.Timedelta(hours=h),
            "ville": ville,
            "poids": poids,
            "temperature": round(float(interpoler(grille, lat, lon)), 2),
        }
        for ville, (lat, lon, poids) in config.VILLES.items()
    ]


def lire_jours(jours):
    taches = [(jour, h) for jour in jours for h in ECHEANCES]
    with ThreadPoolExecutor(max_workers=16) as groupe:
        lignes = [ligne for bloc in groupe.map(lambda t: lire_echeance(*t), taches) for ligne in bloc]
    colonnes = ["lancee_le", "date_heure", "ville", "poids", "temperature"]
    return pd.DataFrame(lignes, columns=colonnes).astype({"temperature": np.float64})


def lire(debut, fin):
    """Prévisions lancées de debut à fin. Seuls les jours absents de l'archive sont téléchargés."""
    jours = pd.date_range(debut, fin, freq="D")
    if not config.ARCHIVE_METEO.exists():
        return lire_jours(jours)
    archive = pd.read_parquet(config.ARCHIVE_METEO)
    nouveaux = lire_jours(jours[jours > archive["lancee_le"].max()])
    return archive if nouveaux.empty else pd.concat([archive, nouveaux], ignore_index=True)
