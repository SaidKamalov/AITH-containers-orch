select
    order_id::integer as order_id,
    order_date::date as order_date,
    status::varchar as status,
    amount::decimal(18, 2) as amount
from {{ ref('orders') }}
