-- В витрину попадают только дни с оплаченными заказами.
select
    order_date,
    count(*) as paid_orders,
    sum(amount) as revenue,
    avg(amount)::decimal(18, 2) as avg_check
from {{ ref('stg_orders') }}
where status = 'paid'
group by order_date
