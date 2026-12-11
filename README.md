# check_cep

**End-to-end monitoring of websites for Nagios, Naemon and OMD, with
[Playwright](https://playwright.dev/).**

A ping or an HTTP check tells you that the web server answers. It does not tell
you that your customers can still log in and place an order. check_cep does: it
runs a real browser through your website, step by step, and reports the result
like any other monitoring plugin.

![check_cep teaser: Thruk lists end-to-end test services of websites, one goes CRITICAL; zoom into it shows its Playwright test script and the browser run failing with "Invalid credentials"; later the service is OK again, so its History link opens the run history, where the CRITICAL run's Report link opens the Playwright report with the error and the screenshot of the broken page](docs/teaser.gif)

## How it works

1. You write a Playwright test: open the page, sign in, check what must be there.
2. Your monitoring system calls `check_cep` on a schedule, like any other plugin.
3. `check_cep` runs the test in a fresh Podman container, browser included.

You get:

- **OK or CRITICAL**, with the usual plugin exit codes
- **performance data**: how long the test and each of its steps took
- an **HTML report** of every run, with a screenshot of the page when it failed

## Try it

You need Linux with Podman, Python 3.6 or newer, and git. No monitoring system
is needed for this.

```bash
git clone https://github.com/lausser/check_cep.git
cd check_cep
podman pull ghcr.io/lausser/check_cep:latest
```

## Check your own website

A check is a folder with a Playwright test in it. This one signs in to our
[demo shop](https://lausser.github.io/check_cep/demo_webapp/index.html)
(a German page; the user is `mmuster`, the password `demo`):

```bash
mkdir -p /tmp/my-check
cat > /tmp/my-check/login.test.ts << 'EOF'
import { test, expect } from '@playwright/test';

test('a user can sign in', async ({ page }) => {
  await page.goto('https://lausser.github.io/check_cep/demo_webapp/index.html');
  await page.getByLabel('Benutzername').fill('mmuster');
  await page.getByLabel('Passwort').fill('demo');
  await page.getByRole('button', { name: 'Anmelden' }).click();
  await expect(page.getByRole('heading', { name: 'Katalog' })).toBeVisible();
});
EOF
```

Run it:

```bash
python3 src/check_cep \
  --host-name demo \
  --service-description login \
  --image ghcr.io/lausser/check_cep:latest \
  --probe-location local \
  --test-artifact /tmp/my-check \
  --result-dir /tmp/my-check-results
```

The first line of the output is what your monitoring system shows:

```text
OK - test login succeeded | 'TestDuration'=1250ms 'duration'=5s ...
```

Open `/tmp/my-check-results/playwright-report/index.html` in a browser to see
what happened. Then change the password in the test to something wrong, run it
again, and look at the `CRITICAL` report.

Now point the test at your own website. How to write good tests is in
[WRITING-TESTS.md](WRITING-TESTS.md).

## Don't want to write the test yourself?

Describe the check in plain language, and an AI agent writes the Playwright test
while you watch:

```text
## Target URL
https://lausser.github.io/check_cep/demo_webapp/index.html

## Desired Flow
I sign in as user mmuster, put one item into the basket and open the basket.
You find the password in the environment variable PORTAL_PASSWORD.

## Success Criteria
The basket shows the item and a total greater than zero.
```

The AI is only used to write the test. When your monitoring runs it, no AI is
involved. Start here: [AI-AUTHORING.md](AI-AUTHORING.md).

## Add it to your monitoring

On an OMD site, put the test into
`$OMD_ROOT/etc/check_cep/tests/<host>/<service>/` and define a command and a
service:

```cfg
define command {
    command_name    check_cep
    command_line    $USER2$/check_cep \
                    --host-name '$HOSTNAME$' \
                    --service-description '$SERVICEDESC$' \
                    --image ghcr.io/lausser/check_cep:latest \
                    --probe-location '$ARG1$'
}

define service {
    use                     generic-service
    host_name               webshop
    service_description     login
    check_command           check_cep!datacenter-eu
}
```

The server needs a short one-time setup first, and in production you pin a
release instead of `latest`. Both are explained in [INSTALL.md](INSTALL.md).

## Documentation

| If you want to … | read |
|---|---|
| install check_cep on a monitoring server | [INSTALL.md](INSTALL.md) |
| write tests | [WRITING-TESTS.md](WRITING-TESTS.md) |
| let an AI write tests | [AI-AUTHORING.md](AI-AUTHORING.md) |
| find out why a check fails, or watch the browser | [DEBUGGING.md](DEBUGGING.md) |
| look up an option: thresholds, passwords, proxies, shared test code | [REFERENCE.md](REFERENCE.md) |
| browse past runs and their reports in Thruk | [REPORT-VIEWER.md](REPORT-VIEWER.md) |
| know what happens inside | [TECHNICAL-DETAILS.md](TECHNICAL-DETAILS.md) |
| work on check_cep itself | [CONTRIBUTING.md](CONTRIBUTING.md) |

What changed in each version: [CHANGES.md](CHANGES.md). For a bigger example
than the one above, see the [demo portal](demo-portal/README.md).

## License

See [LICENSE](LICENSE).
