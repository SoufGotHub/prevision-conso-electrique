# Prévoir la consommation électrique française du lendemain

Chaque jour, ce projet prévoit la consommation d'électricité du lendemain, par demi-heure, et compare
son erreur à celle de la prévision officielle de RTE.

**[Voir la prévision du jour](https://soufgothub.github.io/prevision-conso-electrique/)**

[![Page de démonstration](docs/page.png)](https://soufgothub.github.io/prevision-conso-electrique/)

## Résultats sur 2026

364 jours, du 1er janvier au 30 décembre 2026, jamais utilisés pour choisir le modèle.

| Prévision | MAE (MW) | RMSE (MW) | MAPE |
|---|---:|---:|---:|
| Même heure, semaine précédente | 3387 | 4752 | 6,40 % |
| **Mon modèle** | **957** | **1326** | **1,82 %** |
| Prévision officielle RTE | 1332 | 1719 | 2,64 % |
| RTE, corrigée de son écart moyen récent | 1049 | 1335 | 2,10 % |

**Comment lire ce tableau.** La prévision de RTE est en moyenne 931 MW plus basse que la consommation
publiée ensuite. Mon modèle apprend sur cette consommation, donc il évite cet écart. La comparaison
juste est celle avec RTE corrigée. L'avantage y est de 91 MW, avec un intervalle de confiance à 95 %
de -10 à 218 MW : **les deux prévisions sont de niveau comparable**, sans gagnant certain.

Mon modèle est meilleur de mars à octobre. Il est moins bon de novembre à février, surtout en décembre
(1 704 MW contre 1 024 MW pour RTE corrigée).

## Méthode

| Étape | Outils |
|---|---|
| Collecte : consommation RTE depuis 2022, températures prévues dans 8 villes | API ODRÉ, GFS (NOAA) |
| Tables et contrôles qualité | DuckDB, dbt |
| Modèle et suivi des expériences | scikit-learn, XGBoost, MLflow |
| Prévision à la demande | FastAPI, Docker |
| Tests, prévision quotidienne | pytest, GitHub Actions |

**Pas de fuite de données.** La prévision du jour J n'utilise que ce qui était connu la veille à 10 h.
La météo est une vraie prévision, lancée la veille à 0 h UTC, et non la température observée. Un test
automatique efface toutes les consommations postérieures et vérifie que les variables ne changent pas.

**Modèle en deux étages.** Une régression linéaire suit l'effet du froid et de la chaleur, même au-delà
des valeurs déjà vues. XGBoost corrige ensuite selon l'heure, le jour, la saison et les fériés. Sur
2025, ajouter la régression, des variables de chauffage et deux ans d'historique a réduit l'erreur de 1 304 à 983 MW.

**Évaluation dans l'ordre du temps.** Le modèle est réentraîné au début de chaque mois avec le passé
seulement. L'année 2025 a servi à choisir le modèle et 2026 à le tester, une seule fois.
L'intervalle vient d'un bootstrap par blocs d'une semaine, car les erreurs de jours voisins se
ressemblent.

## Installation

Python 3.11 ou plus récent.

```bash
git clone https://github.com/SoufGotHub/prevision-conso-electrique.git
cd prevision-conso-electrique
python -m venv .venv
.venv\Scripts\activate           # Windows
source .venv/bin/activate        # Mac ou Linux
pip install -r requirements-dev.txt
```

## Utilisation

```bash
python -m conso tout             # collecte, contrôles, prévision de demain, page web
uvicorn conso.api:app            # API, documentation sur http://localhost:8000/docs
python -m conso evaluer --debut 2026-01-01 --fin 2026-12-30
mlflow ui --backend-store-uri sqlite:///mlflow.db
python -m pytest
```

La prévision se lance après 10 h, heure de Paris. L'API accepte un scénario de température :
`/prevision?ecart_temperature=-3` donne la consommation de demain s'il faisait 3 °C de moins.

Avec Docker :

```bash
docker compose run --rm pipeline
docker compose up api
```

## Suivi quotidien

GitHub Actions lance la chaîne chaque jour vers 11 h 20 l'hiver et 12 h 20 l'été. Chaque prévision est
ajoutée à `suivi/previsions.csv` et n'est jamais réécrite. L'erreur de chaque jour terminé est dans
`suivi/scores.csv`.

## Limites

- Les données des deux derniers mois sont provisoires. RTE les corrige ensuite.
- Le test de 2026 utilise des données consolidées jusqu'à fin octobre, alors que la prévision
  quotidienne part de données en temps réel. L'erreur en direct peut donc être différente.
- Huit villes, avec des poids fixés à la main, résument la météo du pays.
- Le modèle ne connaît ni les vacances scolaires, ni les grèves, ni les jours Tempo.

## Sources

- [éCO2mix consolidé](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-cons-def/) et
  [temps réel](https://odre.opendatasoft.com/explore/dataset/eco2mix-national-tr/), RTE / ODRÉ
- [Global Forecast System](https://registry.opendata.aws/noaa-gfs-bdp-pds/), NOAA

Code sous licence MIT.
