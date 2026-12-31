"""Téléchargement avec nouvelles tentatives."""

import time

import requests


def telecharger(url, params=None, entetes=None, essais=4, absent_accepte=False):
    """Un job quotidien ne doit pas échouer sur une coupure passagère."""
    for essai in range(essais):
        try:
            reponse = requests.get(url, params=params, headers=entetes, timeout=180)
            if absent_accepte and reponse.status_code == 404:
                return None
            reponse.raise_for_status()
            return reponse
        except requests.RequestException as erreur:
            code = getattr(erreur.response, "status_code", None)
            requete_invalide = code is not None and 400 <= code < 500 and code != 429
            if requete_invalide or essai == essais - 1:
                raise
            time.sleep(5 * 2**essai)
