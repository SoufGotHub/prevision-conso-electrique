-- Échoue si la dernière consommation connue a plus de 24 h.
{{ config(severity='error' if env_var('CONSO_FRAICHEUR', '1') == '1' else 'warn') }}
select max(date_heure) as derniere
from {{ ref('demi_heures') }}
where consommation is not null
having max(date_heure) < (now() at time zone 'UTC')::timestamp - interval 24 hour
