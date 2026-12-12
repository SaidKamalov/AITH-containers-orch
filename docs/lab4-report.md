# ЛР4. More Kubernetes

## Сборка и запуск

Приложение из [ЛР2](../docker-compose.yml) развернул в [кластере Minikube из ЛР3](lab3-report.md). Команды я выполнял из корня репозитория. Собрал образы локально и загрузил их в containerd на узле `lab3`.

```sh
kubectl --context lab3 get nodes
docker compose build
docker save sales-dbt:1.0 sales-api:1.0 sales-dashboard:1.0 | \
  docker --context colima-lab3 exec -i lab3 ctr -n k8s.io images import -
```

На macOS узел работает в отдельном профиле Colima. Если узел и сборка используют один Docker Engine, можно убрать `--context colima-lab3` из команды импорта.

Создал [пространство имён](../lab4/namespace.yaml), применил манифесты и проверил запуск обоих Deployment.

```sh
kubectl --context lab3 apply -f lab4/namespace.yaml
kubectl --context lab3 -n lab4 apply -f lab4/manifests
kubectl --context lab3 -n lab4 rollout status deployment/api
kubectl --context lab3 -n lab4 rollout status deployment/dashboard
kubectl --context lab3 -n lab4 get deploy,pod,svc,configmap -l app.kubernetes.io/part-of=sales
kubectl --context lab3 -n lab4 logs deploy/api -c dbt
kubectl --context lab3 -n lab4 port-forward svc/dashboard 18501:8501
```

Пока работает `port-forward`, [дашборд](http://127.0.0.1:18501) доступен на порту 18501.

## Требования и реализация

| Требование | Как я реализовал |
|---|---|
| 1. Минимум два Deployment | Для [FastAPI](../lab4/manifests/api.yaml) и [Streamlit](../lab4/manifests/dashboard.yaml) создал отдельные Deployment с одной репликой каждый. |
| 2. Собственный образ хотя бы для одного Deployment | Из своих Dockerfile собрал [sales-api:1.0](../api/Dockerfile), [sales-dashboard:1.0](../dashboard/Dockerfile) и [sales-dbt:1.0](../Dockerfile.good). С `imagePullPolicy: Never` Kubernetes использует локальные образы. |
| 3. Основной контейнер и initContainer в одном Pod | В Pod API сначала выполняется `dbt build`. После успешной сборки и проверки витрины `mart_shop` запускается FastAPI. |
| 4. Том хотя бы в одном Deployment | Подключил `emptyDir` к обоим контейнерам Pod API. dbt записывает базу в `/data/sales.duckdb`, FastAPI монтирует `/data` только для чтения. При замене Pod dbt заново строит витрину. |
| 5. ConfigMap или Secret | Через [ConfigMap](../lab4/manifests/config.yaml) передал API путь `DB_PATH=/data/sales.duckdb`, дашборду — адрес `API_URL=http://api:8000`. |
| 6. Хотя бы один Service | Создал два Service типа ClusterIP. Дашборд обращается к API по имени `api:8000`. Для доступа из браузера пробросил порт сервиса `dashboard:8501`. |
| 7. Liveness или Readiness | У API readiness проверяет через [`/health`](../api/main.py) чтение строки из витрины, liveness — доступность TCP-порта 8000. У дашборда readiness проверяет `/_stcore/health`. |
| 8. Метки помимо селекторов | По метке `app.kubernetes.io/part-of=sales` выбираю ресурсы приложения. По `app.kubernetes.io/component` различаю Pod с ролями `backend` и `frontend`. |

## Проверка работы

Оба Deployment перешли в состояние `1/1`. Из Pod дашборда запросил продажи за 1–3 марта 2026 года. Ответ API совпал с [пятью заказами из CSV](../seeds/orders.csv) и показателями дашборда при выборе «Без категории». Получил три оплаты на 650 ₽ и две отмены.

| Все категории | Без категории |
|---|---|
| ![Продажи за весь период](../lab4/screenshots/sales.png) | ![Пять заказов из CSV](../lab4/screenshots/orders.png) |

При первой замене Pod API один запрос завершился ошибкой соединения. Задал `minReadySeconds: 3` для новой реплики и задержку `preStop` на 5 секунд для старой. При повторной замене dbt успешно выполнил все 8 шагов, а все 100 запросов за тот же период вернули сумму 650 ₽.
