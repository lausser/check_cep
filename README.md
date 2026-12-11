# check_cep

**End-to-end monitoring of websites for Nagios, Naemon and OMD, with
[Playwright](https://playwright.dev/).**

A ping or an HTTP check tells you that the web server answers. It does not tell
you that your customers can still log in and place an order. check_cep does: it
runs a real browser through your website, step by step, and reports the result
like any other monitoring plugin.

![check_cep teaser: Thruk lists end-to-end test services of websites, one goes CRITICAL; zoom into it shows its Playwright test script and the browser run failing with "Invalid credentials"; later the service is OK again, so its History link opens the run history, where the CRITICAL run's Report link opens the Playwright report with the error and the screenshot of the broken page](docs/teaser.gif)

## Try it

Two ready-made checks come with the repository. You need Linux (x86_64) with
Podman, Python 3.6 or newer and git. No monitoring system, nothing to configure.

```bash
git clone https://github.com/lausser/check_cep.git
cd check_cep
podman pull ghcr.io/lausser/check_cep:latest     # about 4.5 GB, once
```

### 1. An employee orders hardware

Our [demo web shop](https://lausser.github.io/check_cep/demo_webapp/index.html)
(a German page): sign in, fill the basket, pick a delivery point on a floor
plan, wait for the approval, sign out.

```bash
python3 src/check_cep --host-name acme --service-description portal \
  --image ghcr.io/lausser/check_cep:latest --probe-location local
```

A few seconds later you see what your monitoring system would see: the verdict,
and how long each step took.

```text
OK - test portal succeeded | 'Login'=713ms 'Basket'=163ms 'OrderForm'=115ms 'DeliveryPoint'=1145ms 'SubmitAndApproval'=2381ms 'SignOut'=30ms ...
```

(Not OK? The hosted shop has
[error switches that are shared by everybody](demo-portal/README.md#hosted-copy),
and somebody may have one on.)

### 2. Now break the shop

The demo shop can be told to lose its order page:

```bash
python3 src/check_cep --host-name acme --service-description portal \
  --image ghcr.io/lausser/check_cep:latest --probe-location local \
  --environ 'PORTAL_URL=https://lausser.github.io/check_cep/demo_webapp/index.html?rare404=1'
```

```text
CRITICAL - test portal failed | 'Login'=486ms 'Basket'=299ms 'OrderForm'=1105ms ...
Error: the portal shows its 404 page
```

The web server still answers, so an HTTP check would stay green. **Open
`var/tmp/check_cep/acme/portal/playwright-report/index.html`** in your browser:
there is the failed step, and a screenshot of what your customer saw.

### 3. A real website

```bash
python3 src/check_cep --host-name consol --service-description homepage \
  --image ghcr.io/lausser/check_cep:latest --probe-location local
```

### What you just ran

The two checks are plain Playwright tests:
[acme/portal](etc/check_cep/tests/acme/portal/portal.test.ts) and
[consol/homepage](etc/check_cep/tests/consol/homepage/homepage.test.ts).
The host name and service description picked the folder. check_cep ran it in a
fresh container, browser included, and turned the result into an exit code, a
status line, performance data and an HTML report.

Point one at your own website: [Your first own check](docs/writing-tests.md#your-first-own-check).
Or describe the check in plain language and
[let an AI write it](docs/ai-authoring.md).

## Where to go next

| You are … | Start here |
|---|---|
| a **tester** who knows Playwright | [Writing tests](docs/writing-tests.md): what is different when your test is a monitoring check |
| a **monitoring admin** | [Install](docs/install.md), then copy the [command, host and service definitions](docs/monitoring.md) |
| looking at a **red or UNKNOWN service** | [Troubleshooting](docs/troubleshooting.md) |
| **not a programmer**, but you know what must work | [AI authoring](docs/ai-authoring.md): you describe it, an AI writes the test |
| deciding **what to spend money on** | [Why check_cep](docs/why-check-cep.md): what it costs, compared with paying per check run |
| a **contributor** | [Contributing](docs/contributing.md): how the project is laid out and tested |

Also: [all options](docs/reference.md) ·
[visual matching](docs/vision.md) ·
[debugging](docs/debugging.md) ·
[report history in Thruk](docs/report-viewer.md) ·
[how it works inside](docs/how-it-works.md) ·
[demo web shop](demo-portal/README.md) ·
[what changed](CHANGES.md)

## License

Apache 2.0 with the Commons Clause: free to use, not to sell. See
[LICENSE](LICENSE).
