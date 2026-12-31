-- Une ligne par demi-heure. Les données consolidées remplacent le temps réel dès qu'elles existent.
with tout as (
    select *, 1 as priorite from {{ source('brut', 'rte_consolide') }}
    union all by name
    select *, 2 as priorite from {{ source('brut', 'rte_temps_reel') }}
)

select
    date_heure,
    date as jour,
    heure,
    nature,
    consommation,
    prevision_j1 as prevision_rte
from tout
where extract(minute from date_heure) in (0, 30)
qualify row_number() over (
    partition by date_heure
    order by (consommation is null), priorite
) = 1
