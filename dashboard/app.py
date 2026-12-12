import os
from datetime import date

import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://api:8000")
st.set_page_config(page_title="Продажи магазина", layout="wide")


def fetch(endpoint, **params):
    try:
        response = requests.get(f"{API_URL}/{endpoint}", params=params, timeout=5)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        st.error("Не удалось получить данные из API. Проверьте состояние сервиса.")
        if st.button("Повторить запрос"):
            st.rerun()
        st.stop()


st.title("Продажи магазина")
st.caption("Учебные данные · выручка учитывает только оплаченные заказы")
filters = fetch("filters")
first = date.fromisoformat(filters["first_day"])
last = date.fromisoformat(filters["last_day"])
left, right = st.columns(2)
period = left.date_input("Период", (first, last), min_value=first, max_value=last,
                         format="DD.MM.YYYY")
category = right.selectbox("Категория", filters["categories"], index=None,
                           placeholder="Все категории")
if len(period) != 2:
    st.info("Выберите обе даты периода.")
    st.stop()

data = pd.DataFrame(fetch("sales", start=period[0], end=period[1], category=category))
if data.empty:
    st.info("За этот период в выбранной категории нет заказов.")
    st.stop()

paid = data.paid.sum()
cancelled = data.cancelled.sum()
revenue = data.revenue.sum()
a, b, c, d = st.columns(4)
a.metric("Выручка", f"{revenue:,.0f} ₽".replace(",", " "))
b.metric("Оплачено", int(paid))
c.metric("Средний чек", f"{revenue / paid:,.2f} ₽".replace(",", " ") if paid else "—")
d.metric("Отменено", f"{cancelled / (paid + cancelled):.1%}", help=f"Отменено заказов: {cancelled}")

data.columns = ["Дата", "Оплачено", "Отменено", "Выручка, ₽"]
data["Дата"] = pd.to_datetime(data["Дата"])
metric = st.radio("Динамика по дням", ["Выручка, ₽", "Оплачено", "Отменено"], horizontal=True)
st.bar_chart(data, x="Дата", y=metric, color="#087E73")
st.dataframe(data, hide_index=True, width="stretch")
st.download_button("Скачать CSV", data.to_csv(index=False).encode("utf-8-sig"),
                   "sales.csv", "text/csv")
