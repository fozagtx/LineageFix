{{ config(materialized='view') }}

select
    order_id,
    customer_id,
    order_total_cents
from {{ source('commerce', 'orders') }}
