# Demo portal: Acme Procurement

A small, self-contained web application to demonstrate check_cep: login, catalog,
basket, an order form with a floor plan drawn on a canvas, confirmation, sign-out,
in German and English. No backend, no build, no network.

| Folder | Content |
|---|---|
| `portal/` | the application; this folder alone is the demo |
| `check/` | a short smoke check, its reference images and the script that captures them |

**Demo account:** user `mmuster`, password `demo`. Both are public and protect nothing.

## Open it

Open `portal/index.html` in a browser (`file://…/portal/index.html`). Copy the
folder anywhere; nothing else is needed.

### In a container

```bash
podman run --rm -v ./demo-portal/portal:/usr/share/nginx/html:ro,z -p 8080:80 \
  docker.io/library/nginx:stable-alpine
```

Then open <http://localhost:8080/>. Any static web server works, if it

- answers a missing file with a real 404 (no fallback to `index.html`), and
- does not send `X-Content-Type-Options: nosniff`.

Otherwise the error files below are misread.

### In Kubernetes (example, not tested on a cluster)

An init container fetches the folder from the public repository. Use one
replica: error files are created in the pod and lost when it is replaced.

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: demo-portal
spec:
  replicas: 1
  selector:
    matchLabels: {app: demo-portal}
  template:
    metadata:
      labels: {app: demo-portal}
    spec:
      initContainers:
        - name: fetch
          image: docker.io/alpine/git
          command: [sh, -c]
          args:
            - git clone --depth 1 https://github.com/lausser/check_cep /tmp/src &&
              cp -r /tmp/src/demo-portal/portal/. /html/
          volumeMounts:
            - {name: html, mountPath: /html}
      containers:
        - name: web
          image: docker.io/library/nginx:stable-alpine
          ports:
            - containerPort: 80
          volumeMounts:
            - {name: html, mountPath: /usr/share/nginx/html}
      volumes:
        - name: html
          emptyDir: {}
```

Add a Service or use `kubectl port-forward deploy/demo-portal 8080:80`.

## Break it on demand

An empty file in the portal folder switches an error on, for as long as it exists:

| File | Effect |
|---|---|
| `account_locked.error` | valid credentials give "account locked", no session |
| `checkout_page_404.error` | the order form is replaced by the 404 page |

Any other `*.error` file has no effect. No restart or cache clearing is needed:

```bash
touch demo-portal/portal/account_locked.error    # file:// and podman
rm    demo-portal/portal/account_locked.error
kubectl exec deploy/demo-portal -c web -- touch /usr/share/nginx/html/account_locked.error
kubectl exec deploy/demo-portal -c web -- rm    /usr/share/nginx/html/account_locked.error
```

When the portal is a check_cep test layer, `touch` works on the folder that is
the layer and takes effect at the next check; a `.tgz` layer cannot be switched
this way. The files are in `.gitignore`.

### A rare error

`index.html?rare404` shows the 404 page at about 1 in 100 openings of the order
form, `?rare404=N` at 1 in N (N ≥ 1). Without the addition it never happens. The
query string survives navigation. A check every five minutes turns CRITICAL
about three times a day at the default rate.

## Smoke check

`check/portal.test.ts` signs in, fills the basket, finds the delivery point by its
reference image, submits, waits for the approval and signs out. Both folders are
test layers:

```bash
check_cep --host-name demo --service-description portal \
  --image check_cep:latest --probe-location local \
  --test-artifact demo-portal/portal --test-artifact demo-portal/check \
  --result-dir /tmp/demo-portal
```

It opens the portal by `file://`; for a web server add
`--environ PORTAL_URL=http://host.containers.internal:8080/index.html`.

Watch it in a visible browser (`--vnc` in addition on Wayland):

```bash
CEP_SLOW_MO=400 check_cep … --headed --timeout 300
```

### Recapture the reference images

Needed when the symbols or the browser in the image change. From the repository root:

```bash
podman run --rm --userns=keep-id:uid=1001,gid=1001 --security-opt label=disable \
  -v ./demo-portal:/home/pwuser/demo-portal:rw check_cep:latest \
  node demo-portal/check/capture-templates.mjs
```

It writes the five files in `check/assets/`.

## Example monitoring service

Runs every five minutes with the rare error on. Every run keeps its own result
folder (`%t`); one CRITICAL is a hard state at once; 168 hours keep about 20
errors. Copy `portal/` and `check/` to the two layer folders first, and replace
`<site>`. `--history-url` and `--report-url` need the
[report viewer](../docs/REPORT-VIEWER.md). In the history, the admin picks the red
run and opens its report, which contains a screenshot of the 404 page.

```
define service {
    use                     generic-service,srv-perf
    host_name               DEMOHOST
    service_description     DEMOPORTAL
    check_command           cep_execute!$USER2$/check_cep \
        --host-name '$HOSTNAME$' --service-description '$SERVICEDESC$' \
        --image 'localhost/check_cep:latest' \
        --probe-location 'local' \
        --test-artifact '$USER4$/etc/check_cep/demo-portal/portal' \
        --test-artifact '$USER4$/etc/check_cep/demo-portal/check' \
        --environ 'PORTAL_URL=file:///home/pwuser/tests/index.html?rare404' \
        --result-dir '$USER4$/var/tmp/check_cep/%h/%s/%t' \
        --report-url '/<site>/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&ts=%t' \
        --history-url '/<site>/thruk/cgi-bin/check_cep.cgi?host=%h&service=%s&show_history=1' \
        --report-retention 168h \
        --timeout 60
    check_interval          5
    retry_interval          5
    max_check_attempts      1
}

define command {
    command_name            cep_execute
    command_line            $ARG1$
}
```
