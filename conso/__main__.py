"""Commandes : python -m conso <étape>"""

import argparse
import os
import subprocess
import sys

from conso import config


def transformer():
    """Lance dbt : construction des tables et contrôles qualité."""
    environnement = os.environ | {"CONSO_BASE": str(config.BASE.resolve())}
    dbt = os.path.join(os.path.dirname(sys.executable), "dbt")
    commande = [dbt if os.path.exists(dbt) else "dbt", "build", "--profiles-dir", "."]
    subprocess.run(commande, cwd=config.RACINE / "dbt", env=environnement, check=True)


def collecter():
    from conso.collecte import collecter as lancer

    print(lancer())


def prevoir():
    from conso.quotidien import executer

    jour, _, scores = executer()
    print(f"Prévision enregistrée pour le {jour.date()}. Jours notés : {len(scores)}")


def page():
    from conso.page import generer

    print(generer())


def evaluer(debut, fin, nom):
    from conso.evaluation import evaluer as lancer
    from conso.evaluation import tableau

    print(tableau(lancer(debut, fin, nom)))


def main():
    analyseur = argparse.ArgumentParser(prog="conso", description=__doc__)
    etapes = analyseur.add_subparsers(dest="etape", required=True)
    etapes.add_parser("collecter", help="télécharger RTE et météo")
    etapes.add_parser("transformer", help="construire et contrôler les tables avec dbt")
    etapes.add_parser("prevoir", help="entraîner et prévoir demain")
    etapes.add_parser("page", help="générer la page de démonstration")
    etapes.add_parser("tout", help="les quatre étapes ci-dessus")
    evaluation = etapes.add_parser("evaluer", help="rejouer une période passée")
    evaluation.add_argument("--debut", required=True)
    evaluation.add_argument("--fin", required=True)
    evaluation.add_argument("--nom", default="test")
    options = analyseur.parse_args()

    if options.etape == "evaluer":
        evaluer(options.debut, options.fin, options.nom)
        return
    simples = {"collecter": collecter, "transformer": transformer, "prevoir": prevoir, "page": page}
    for etape in simples if options.etape == "tout" else [options.etape]:
        simples[etape]()


if __name__ == "__main__":
    main()
