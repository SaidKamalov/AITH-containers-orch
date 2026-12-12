{{ config(materialized='table') }}

-- Синтетическая история магазина за 90 дней до первых заказов ЛР1.
with history as (
    select
        (select min(order_date) from {{ ref('stg_orders') }}) - 90
            + (i // 20)::integer as order_date,
        ['Книги', 'Спорт', 'Дом', 'Электроника'][1 + (hash(i, 1) % 4)::integer] as category,
        if(hash(i, 2) % 8 = 0, 'cancelled', 'paid') as status,
        (100 + hash(i, 3) % 4901)::decimal(18, 2) as amount
    from range(1800) as orders(i)
    union all
    select order_date, 'Без категории', status, amount
    from {{ ref('stg_orders') }}
)
select
    order_date,
    category,
    count(*) filter (where status = 'paid') as paid,
    count(*) filter (where status = 'cancelled') as cancelled,
    sum(if(status = 'paid', amount, 0)) as revenue
from history
group by order_date, category
