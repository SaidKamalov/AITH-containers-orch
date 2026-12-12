import os
from datetime import date

import duckdb
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Продажи магазина")
DB_PATH = os.getenv("DB_PATH", "/data/sales.duckdb")


def query(sql, params=()):
    try:
        with duckdb.connect(DB_PATH, read_only=True) as db:
            result = db.execute(sql, params)
            columns = [column[0] for column in result.description]
            return [dict(zip(columns, row)) for row in result.fetchall()]
    except duckdb.Error as exc:
        raise HTTPException(503, "Витрина недоступна") from exc


@app.get("/health")
def health():
    if not query("SELECT 1 FROM mart_shop LIMIT 1"):
        raise HTTPException(503, "Витрина пуста")
    return {"status": "ok"}


@app.get("/filters")
def filters():
    return query("""
        SELECT min(order_date) AS first_day, max(order_date) AS last_day,
               list(DISTINCT category ORDER BY category) AS categories
        FROM mart_shop
    """)[0]


@app.get("/sales")
def sales(start: date, end: date, category: str | None = None):
    if start > end:
        raise HTTPException(422, "Проверьте границы периода")
    return query("""
        SELECT order_date, sum(paid) AS paid, sum(cancelled) AS cancelled,
               sum(revenue) AS revenue
        FROM mart_shop
        WHERE order_date BETWEEN ? AND ? AND (? IS NULL OR category = ?)
        GROUP BY order_date ORDER BY order_date
    """, [start, end, category, category])
