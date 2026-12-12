# ЛР3. Nextcloud и PostgreSQL в Kubernetes

В локальном кластере minikube развернули Nextcloud и PostgreSQL, настроили проверки состояния и проверили, что происходит при удалении Pod базы данных. После восстановления из резервной копии удалось войти прежним паролем и открыть файлы.

## Запуск

Эксперимент провели на macOS с minikube 1.39.0 и Kubernetes 1.37.0. Для запуска нужны Docker, minikube, kubectl и Python 3. Команды выполняются из корня репозитория.

**macOS с Colima** — отдельная виртуальная машина для ЛР3.

```bash
colima start lab3 --cpu 2 --memory 4 --disk 24 --activate=false
DOCKER_HOST="unix://$HOME/.colima/lab3/docker.sock" minikube start -p lab3 --driver=docker --cpus=2 --memory=3072mb
```

**Linux с Docker Engine** — Docker должен быть доступен без `sudo`.

```bash
minikube start -p lab3 --driver=docker --cpus=2 --memory=3072mb
```

**На обеих ОС** используем профиль `lab3`. Сначала создаём Secret, затем дожидаемся готовности PostgreSQL и запускаем Nextcloud.

```bash
kubectl config use-context lab3
kubectl config set-context --current --namespace=default
kubectl wait --for=condition=Ready node/lab3 --timeout=180s
python3 lab3/init-secrets.py
kubectl apply -f lab3/manifests/postgres.yaml
kubectl rollout status deployment/postgres --timeout=40m
kubectl apply -f lab3/manifests/nextcloud.yaml
kubectl rollout status deployment/nextcloud --timeout=40m
kubectl get deploy,pod,svc,configmap,secret
kubectl port-forward service/nextcloud 18083:80
```

Пока работает `port-forward`, [страница входа](http://127.0.0.1:18083/login) доступна на порту 18083. Логин — `labadmin`, пароль хранится в ключе `NEXTCLOUD_ADMIN_PASSWORD` объекта `nextcloud-secret`.

Первая загрузка образа Nextcloud заняла около 26 минут. После установки оба Pod перешли в состояние `1/1 Running`. В браузере проверили вход в Nextcloud 35.0.4.

| Вход | После авторизации |
| --- | --- |
| ![Форма входа](../lab3/screenshots/login.png) | ![Первый вход в Nextcloud](../lab3/screenshots/before.png) |

## Настройки приложений

| Ресурс | Что настроили |
| --- | --- |
| [PostgreSQL 14.25](../lab3/manifests/postgres.yaml) | В ConfigMap оставили `POSTGRES_DB`. База доступна внутри кластера через Service `postgres-service:5432` типа ClusterIP. |
| [Nextcloud](../lab3/manifests/nextcloud.yaml) | В ConfigMap перенесли адрес БД, доверенные домены, имя администратора, `NEXTCLOUD_UPDATE` и `ALLOW_EMPTY_PASSWORD`. Для приложения создали Service типа NodePort. |
| [Два Secret](../lab3/secrets.yaml.in) | Оба Deployment получают `POSTGRES_USER` и `POSTGRES_PASSWORD` из `postgres-secret`. Пароль администратора из `nextcloud-secret` получает только Nextcloud. |

[Скрипт инициализации](../lab3/init-secrets.py) генерирует учётные данные и передаёт заполненный шаблон в kubectl без записи паролей в репозиторий. При повторном запуске скрипт сохраняет существующую пару Secret. Контейнеры получают переменные через `envFrom`.

## Проверки состояния

| Проба | Что проверяет | Результат |
| --- | --- | --- |
| PostgreSQL · readiness | `pg_isready` на порту 5432 | Pod готов, когда сервер принимает подключения. |
| Nextcloud · startup | TCP-порт 80 | Даёт Apache до 10 минут на запуск перед включением остальных проб. |
| Nextcloud · liveness | TCP-порт 80 каждые 10 секунд | После трёх ошибок подряд kubelet перезапускает контейнер. |
| Nextcloud · readiness | Запрос к `oc_appconfig` и ответ `status.php` каждые 5 секунд | После двух ошибок подряд Service перестаёт направлять новые запросы этому Pod. |

Проверка `status.php` подтверждает, что Nextcloud установлен, не находится в режиме обслуживания и не требует обновления БД.

## Ответы на вопросы

### Важен ли порядок применения манифестов?

Да, для запуска контейнеров. Kubernetes примет Deployment даже без ConfigMap и Secret, но kubelet не запустит контейнер, пока не найдёт обязательные ресурсы из `envFrom`. В это время возможен статус `CreateContainerConfigError`.

Service можно создать заранее. Он начнёт направлять трафик, когда появятся готовые Pod с подходящими метками. При первой установке Nextcloud подключается к PostgreSQL, поэтому после `kubectl apply` дожидаемся готовности БД через `kubectl rollout status`.

### Что произойдёт при масштабировании PostgreSQL с 1 до 0 и обратно?

**После возврата к одной реплике вход в Nextcloud по-прежнему завершался ошибкой HTTP 500.** В учебной конфигурации у PostgreSQL нет постоянного тома. Вместе с Pod `10.244.0.3` исчезли данные. Новый Pod `10.244.0.5` запустил пустую БД с теми же учётными данными из Secret.

Перед экспериментом сохранили дамп через `pg_dump` и проверили архив. Затем командой `kubectl scale deployment/postgres` последовательно задали `--replicas=0` и `--replicas=1`. На каждом этапе проверяли готовность Pod, число таблиц и ответ страницы входа.

| Замер и вывод команд | PostgreSQL Ready | Таблиц в public | Nextcloud Ready | GET /login |
| --- | --- | ---: | --- | --- |
| [До эксперимента](../lab3/before.txt) | 1/1 | 139 | 1/1 | 200 |
| [После scale до 0](../lab3/zero.txt) | Pod удалён | — | 0/1 | 500 через 33,76 с |
| [После scale до 1](../lab3/empty.txt) | 1/1 | 0 | 0/1 | 500 |
| [После восстановления](../lab3/restored.txt) | 1/1 | 139 | 1/1 | 200 |

Pod Nextcloud сохранил IP `10.244.0.4` и ни разу не перезапустился. Apache слушал порт 80, поэтому liveness проходила. Readiness обнаружила недоступность БД и исключила Pod из доступных адресов Service.

Открытый ранее `port-forward` вёл напрямую к Pod. Это позволило увидеть ошибку даже при `ready=false`. При нуле реплик первый запрос превысил лимит 12 секунд, а повторный получил HTTP 500 через 33,76 секунды.

![Ошибка при открытии страницы входа после возврата одной реплики](../lab3/screenshots/empty.png)

### Как восстановили доступ

Первая попытка `pg_restore` завершилась откатом транзакции. В новой БД отсутствовала роль владельца таблиц, которую Nextcloud создал при установке. Дамп одной базы не содержит ролей кластера PostgreSQL.

[Воссоздали роль](../lab3/restore-role.php) по параметрам подключения из сохранившегося Pod Nextcloud и восстановили из дампа все 139 таблиц. Оба Pod снова стали готовы. Запрос к `status.php` через Service вернул HTTP 200 и `installed=true`. В новой сессии браузера проверили повторный вход и открыли список файлов.

![Файлы Nextcloud после восстановления PostgreSQL](../lab3/screenshots/restored.png)

Для сохранения данных между пересозданиями Pod нужны постоянные тома с PVC для PostgreSQL и Nextcloud, а также резервные копии данных, конфигурации и ролей БД.
