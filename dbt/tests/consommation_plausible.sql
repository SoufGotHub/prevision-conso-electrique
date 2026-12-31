-- Le record historique français est d'environ 102 000 MW.
select * from {{ ref('demi_heures') }}
where consommation is not null and consommation not between 20000 and 110000
