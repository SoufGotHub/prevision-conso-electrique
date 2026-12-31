-- Température nationale : moyenne pondérée des villes, puis interpolation à la demi-heure.
-- Une prévision lancée à J-1 ne sert qu'au jour J. Le jour J ne peut donc pas voir une prévision plus récente.
with nationale as (
    select
        lancee_le,
        date_heure,
        sum(temperature * poids) / sum(poids) as temperature
    from {{ source('brut', 'meteo') }}
    group by lancee_le, date_heure
    having count(*) = (select count(distinct ville) from {{ source('brut', 'meteo') }})
),

intervalles as (
    select
        *,
        lead(temperature) over (partition by lancee_le order by date_heure) as temperature_apres,
        lead(date_heure) over (partition by lancee_le order by date_heure) as heure_apres
    from nationale
)

select
    cast(lancee_le as date) + 1 as jour,
    date_heure + pas.n * interval 30 minute as date_heure,
    temperature + (temperature_apres - temperature) * pas.n / 6 as temperature
from intervalles
cross join (select unnest(range(6)) as n) as pas
where heure_apres = date_heure + interval 3 hour
