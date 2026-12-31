-- Un jour passé a 48 demi-heures, 46 ou 50 aux changements d'heure.
select jour, count(*) as nb
from {{ ref('demi_heures') }}
where jour < current_date
group by jour
having count(*) not in (46, 48, 50)
