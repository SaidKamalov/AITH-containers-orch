# ЛР3. Nextcloud и PostgreSQL в Kubernetes

Nextcloud обращается к PostgreSQL по адресу `postgres-service:5432`. У каждого приложения свой Deployment с одной репликой. Для PostgreSQL оставлен только внутрикластерный доступ (ClusterIP), для Nextcloud создан NodePort. В браузере используется локальный туннель к Nextcloud.

## Состав

| Файл | Назначение |
| --- | --- |
| [postgres.yaml](../lab3/manifests/postgres.yaml) | ConfigMap с именем БД, Service и Deployment PostgreSQL 14 |
| [nextcloud.yaml](../lab3/manifests/nextcloud.yaml) | ConfigMap с настройками Nextcloud, Service и Deployment |
| [secrets.yaml.in](../lab3/secrets.yaml.in) | Шаблон двух Secret. Логин и пароль БД общие для обоих приложений. Пароль администратора получает только Nextcloud |
| [init-secrets.py](../lab3/init-secrets.py) | Генерирует случайные значения и передаёт манифесты в kubectl через stdin. При повторном запуске сохраняет существующую пару Secret |

`envFrom` передаёт ключи ConfigMap и Secret контейнерам как переменные окружения. Имя БД берётся из одной ConfigMap в обоих Deployment. Шаблон с подстановками нельзя применять напрямую. Кодирование Secret в Base64 не защищает от чтения пользователем с доступом к Secret.

## Запуск на macOS и Linux

Выполняйте команды из корня репозитория. Выберите вариант для своей ОС, затем переходите к общему шагу 2. Полный эксперимент выполнен на macOS.

### 1а. macOS с Colima

Нужны Colima, Docker CLI, Python 3 и Homebrew. Для ЛР3 выделена отдельная виртуальная машина. Параметр `--activate=false` сохраняет основной Docker-контекст.

```bash
brew install kubectl minikube
colima start lab3 --cpu 2 --memory 4 --disk 24 --activate=false
DOCKER_HOST="unix://$HOME/.colima/lab3/docker.sock" minikube start -p lab3 --driver=docker --cpus=2 --memory=3072mb
```

### 1б. Linux с Docker Engine

Установите [Docker Engine](https://docs.docker.com/engine/install/), [kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/), [minikube](https://minikube.sigs.k8s.io/docs/start/) и Python 3. Запустите Docker и убедитесь, что текущий пользователь может выполнить `docker info` без `sudo`. Для этого варианта Colima не нужна.

```bash
docker info >/dev/null
python3 --version
kubectl version --client
minikube version
minikube start -p lab3 --driver=docker --cpus=2 --memory=3072mb
```

### 2. Проверка кластера и развёртывание на обеих ОС

Имя профиля `lab3` используется в скрипте создания Secret. Следующие команды переключат текущий контекст kubectl на учебный кластер.

```bash
kubectl config use-context lab3
kubectl config set-context --current --namespace=default
kubectl wait --for=condition=Ready node/lab3 --timeout=180s
kubectl get nodes
kubectl get pods -A
```

Сначала создаём Secret, затем запускаем БД и дожидаемся, пока она начнёт принимать подключения. На первой загрузке образы могут скачиваться несколько минут.

```bash
python3 lab3/init-secrets.py
kubectl apply -f lab3/manifests/postgres.yaml
kubectl rollout status deployment/postgres --timeout=40m
kubectl apply -f lab3/manifests/nextcloud.yaml
kubectl rollout status deployment/nextcloud --timeout=40m
kubectl get deploy,pod,svc,configmap,secret
kubectl describe service nextcloud
kubectl port-forward service/nextcloud 18083:80
```

### 3. Вход в Nextcloud

Оставьте `port-forward` запущенным. Откройте [Nextcloud](http://127.0.0.1:18083/login) под именем `labadmin`. Во втором терминале скопируйте пароль в буфер обмена командой для своей системы. После входа очистите буфер.

**macOS**

```bash
kubectl --context lab3 -n default get secret nextcloud-secret -o jsonpath='{.data.NEXTCLOUD_ADMIN_PASSWORD}' | base64 -D | pbcopy
# После входа
pbcopy < /dev/null
```

**Linux с Wayland** (пакет `wl-clipboard`)

```bash
kubectl --context lab3 -n default get secret nextcloud-secret -o jsonpath='{.data.NEXTCLOUD_ADMIN_PASSWORD}' | base64 --decode | wl-copy
# После входа
wl-copy --clear
```

**Linux с X11** (пакет `xclip`)

```bash
kubectl --context lab3 -n default get secret nextcloud-secret -o jsonpath='{.data.NEXTCLOUD_ADMIN_PASSWORD}' | base64 --decode | xclip -selection clipboard
# После входа
xclip -selection clipboard < /dev/null
```

## Важен ли порядок применения манифестов?

API принимает Deployment до появления Secret или ConfigMap. Но kubelet не запустит контейнер без обязательных ссылок из `envFrom`. До появления конфигурации возможен статус `CreateContainerConfigError`. Service можно создать заранее, его список доступных адресов заполнится после появления готовых Pod с подходящими метками. Nextcloud при первой установке подключается к PostgreSQL, поэтому надёжнее дождаться готовности БД. Успешный `kubectl apply` подтверждает создание объектов, готовность проверяется отдельно.

## Проверки состояния

- У PostgreSQL `pg_isready` проверяет, принимает ли сервер TCP-подключения.
- У Nextcloud `startupProbe` даёт Apache до 10 минут на первый запуск. Затем `livenessProbe` каждые 10 секунд проверяет TCP-порт 80. После трёх ошибок kubelet перезапустит контейнер. Открытый порт сам по себе не гарантирует работу PHP.
- `readinessProbe` проверяет запрос к таблице `oc_appconfig` и ответ `status.php`. Приложение должно быть установлено, не требовать обновления БД и не находиться в режиме обслуживания. После двух ошибок с интервалом 5 секунд Service перестаёт направлять новые запросы этому Pod. Проверка рассчитана на стандартный префикс таблиц `oc_`.

## Результат запуска

Проверено на minikube 1.39.0, Kubernetes 1.37.0, PostgreSQL 14.25 и Nextcloud 35.0.4. Узел `lab3` перешёл в Ready после запуска сетевого плагина kindnet. Загрузка Nextcloud заняла около 26 минут с учётом ожидания. При первой попытке подключения Apache ещё не слушал порт. После завершения установки оба Pod показали `1/1 Running`, а браузер открыл форму входа и после авторизации показал приветствие Nextcloud.

| Вход | После авторизации |
| --- | --- |
| ![Форма входа](../lab3/screenshots/login.png) | ![Первый вход в Nextcloud](../lab3/screenshots/before.png) |

## Что произойдёт при масштабировании PostgreSQL с 1 до 0 и обратно?

**Вход не восстановился при возврате к одной реплике.** PostgreSQL создал новую БД без таблиц Nextcloud. В учебной конфигурации нет постоянного тома. Старый Pod с IP `10.244.0.3` был удалён вместе с данными, а новый получил `10.244.0.5`. Сохранившийся Secret задаёт учётные данные при инициализации PostgreSQL, но не восстанавливает таблицы и пользователей Nextcloud.

| Замер и вывод команд | PostgreSQL Ready | Таблиц в public | Nextcloud Ready | GET /login |
| --- | --- | ---: | --- | --- |
| [До эксперимента](../lab3/before.txt) | 1/1 | 139 | 1/1 | 200 |
| [После scale до 0](../lab3/zero.txt) | Pod удалён | — | 0/1 | 500 через 33,76 с |
| [После scale до 1](../lab3/empty.txt) | 1/1 | 0 | 0/1 | 500 |
| [После восстановления](../lab3/restored.txt) | 1/1 | 139 | 1/1 | 200 |

Во всех четырёх замерах Pod Nextcloud имел IP `10.244.0.4` и 0 перезапусков. Apache продолжал слушать порт, поэтому liveness проходила. Readiness исключила Pod из доступных адресов Service. Ранее открытый `kubectl port-forward` соединялся с выбранным Pod напрямую, поэтому через него удалось увидеть ошибку приложения даже при `ready=false`. В первом запросе с лимитом 12 секунд curl показал 000 из-за тайм-аута. Повторный запрос с лимитом 50 секунд получил HTTP 500.

![Ошибка при открытии страницы входа после возврата одной реплики](../lab3/screenshots/empty.png)

### Воспроизведение и восстановление

**Только для одноразового учебного кластера.** Масштабирование удалит текущие данные БД. Сначала сохраните дамп вне Git и проверьте его. Оставьте Pod Nextcloud запущенным. Его конфигурация и файлы тоже не защищены постоянным томом.

```bash
kubectl config use-context lab3
umask 077
backup=$(mktemp)
kubectl exec deploy/postgres -- sh -c 'pg_dump -Fc -U "$POSTGRES_USER" "$POSTGRES_DB"' > "$backup"
export KUBECTL_REMOTE_COMMAND_WEBSOCKETS=false
kubectl exec -i deploy/postgres -- sh -ec 'cat >/tmp/check.dump; pg_restore -l /tmp/check.dump | grep -c "TABLE DATA"' < "$backup"
```

В проверенном архиве было 139 записей TABLE DATA. При ошибке проверки остановитесь до масштабирования.

```bash
kubectl scale deployment/postgres --replicas=0
kubectl wait --for=delete pod -l app=postgres --timeout=90s
kubectl wait --for=condition=Ready=false pod -l app=nextcloud --timeout=90s
kubectl get pods,endpointslices
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:18083/login

kubectl scale deployment/postgres --replicas=1
kubectl rollout status deployment/postgres
kubectl get pods,endpointslices
kubectl exec deploy/postgres -- sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "\dt"'
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:18083/login
```

При первом восстановлении PostgreSQL сообщил об отсутствии роли владельца таблиц. Установщик Nextcloud создаёт отдельную роль, а `pg_dump` одной базы не сохраняет роли кластера. Транзакция откатилась. Для пустой БД [скрипт восстановления роли](../lab3/restore-role.php) использует параметры подключения внутри исходного Pod Nextcloud. Затем можно вернуть таблицы из архива.

```bash
kubectl exec -i deploy/nextcloud -- php < lab3/restore-role.php
kubectl exec -i deploy/postgres -- sh -ec 'umask 077; cat > /tmp/restore.dump; pg_restore --single-transaction -U "$POSTGRES_USER" -d "$POSTGRES_DB" /tmp/restore.dump; unlink /tmp/restore.dump' < "$backup"
kubectl wait --for=condition=Ready pod -l app=nextcloud --timeout=90s
kubectl get pods,endpointslices
kubectl exec deploy/nextcloud -- curl -fsS -H 'Host: 127.0.0.1:18083' http://nextcloud/status.php
```

Запрос через Service с доверенным заголовком Host вернул HTTP 200 и `installed=true`. В новой браузерной сессии удалось войти прежним паролем и открыть список файлов.

![Файлы Nextcloud после восстановления PostgreSQL](../lab3/screenshots/restored.png)

Для сохранения данных между пересозданиями Pod нужны постоянные тома с PVC для PostgreSQL и Nextcloud, а также резервные копии данных, конфигурации и ролей БД.
