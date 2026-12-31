-- Table lue par Python, l'API et Power BI.
select
    rte.date_heure,
    rte.jour,
    rte.heure,
    rte.nature,
    rte.consommation,
    rte.prevision_rte,
    meteo.temperature
from {{ ref('prep_rte') }} as rte
left join {{ ref('prep_meteo') }} as meteo using (date_heure, jour)
order by rte.date_heure
