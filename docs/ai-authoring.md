# AI-Assisted Test Authoring

You describe a check in plain language. An AI agent, supervised by you, explores
the website and writes an ordinary Playwright test. When that test later runs on
a schedule, **no AI is involved**.

| You want to … | Read |
|---|---|
| understand which files to write, review, and run | [The files of a check](#the-files-of-a-check) |
| build a check for your own website | [1. Your first own check](#1-your-first-own-check) |
| only describe what should be checked (no coding) | [2. Writing a good intent file](#2-writing-a-good-intent-file) |
| use it on a production monitoring system | [3. Running it for real](#3-running-it-for-real) |
| fix a problem, or improve a test you already have | [Troubleshooting](#troubleshooting), [Improving a test later](#improving-a-test-later) |
| know what happens inside | [4. Under the hood](#4-under-the-hood) |

To try it out, section 1 is all you need.

Three words you will meet:

- **Intent file** (`<service>.ai`): your plain-language description of the check.
- **Service folder**: `etc/check_cep/tests/<host>/<service>/`. It holds the
  intent file and the generated test, and the scheduled check runs it from
  there. `<host>` names the monitored website, `<service>` one check of it.
- **Authoring session**: a shell inside the `ai` container image, started with
  `check_cep --authoring`, in which you run the AI agent `opencode`.

### The files of a check

| File in the service folder | Who writes it, and what for |
|---|---|
| `<service>.ai` | **You**, before authoring: the starting URL, the steps a user takes, what they must see for the check to pass, and any values to record. The agent builds the test from it and is measured against it. It adds its own findings only under *Lessons Learned*. |
| `<service>.test.ts` | **The agent.** Your steps and success criteria as Playwright actions and assertions. This is the code the scheduled check runs, with its settings in `playwright.config.ts`, helpers in `functions/` and reference files in `assets/`. |
| `VERIFICATION.md` | **The agent**, for you to review before the check goes live: what the test verified, assumptions, gaps, deviations, what to inspect in a browser, and the custom metrics you requested. If the intent cannot be tested faithfully, it holds the reason and a proposed revision. |
| `../KNOWLEDGE.md` | **The agent**, shared by all checks of the same host: findings another check can reuse, such as how to dismiss the site's consent dialog. |

Editing the intent alone does not change what monitoring checks: the test
changes only when you [author it again](#improving-a-test-later).

A finished example is a login check: its
[intent](../.agents/skills/cep-test-authoring/examples/MultiPageJourney/intent.ai),
[test](../.agents/skills/cep-test-authoring/examples/MultiPageJourney/MultiPageJourney.test.ts) and
[verification report](../.agents/skills/cep-test-authoring/examples/MultiPageJourney/VERIFICATION.md).

---

## 1. Your first own check

One pass through the whole loop: prepare, describe, author, review, run.

### What you need

- **Podman**, rootless is fine. On an OMD site, do the one-time
  [rootless Podman setup](install.md#1-rootless-podman-setup-for-the-site-user)
  first.
- **A clone of this repository**
  (`git clone https://github.com/lausser/check_cep.git`).
- **Internet access**, to get the images and to reach the AI model. The
  default model is free and needs no key.

OMD is optional. The commands below use `${OMD_ROOT:-.}`, which means your OMD
site if you are in one and the current directory otherwise.

### Step 1: Get the images (once)

```bash
cd /path/to/check_cep       # your clone
podman pull ghcr.io/lausser/check_cep:latest   # runs checks
make image-ai                                  # for authoring; takes a few minutes
alias check_cep="python3 $PWD/src/check_cep"   # so the commands below work as written
```

The authoring image is not published, so you build it yourself; it is called
`localhost/check_cep:ai-latest`. Run `make image-ai` again after you update the
clone.

### Step 2: Create the service folder

```bash
export MYHOST=webserver01        # the website this check monitors
export SERVICE=LoginCheck        # the name of this check
export DIR="${OMD_ROOT:-.}/etc/check_cep/tests/$MYHOST/$SERVICE"
mkdir -p "$DIR/assets"
cp .agents/skills/cep-test-authoring/references/intent-template.ai "$DIR/$SERVICE.ai"
```

### Step 3: Describe the check

Edit `$DIR/$SERVICE.ai`. Use your own website, or practise on
`https://practice.expandtesting.com/`, a public site made for this:

```text
## Target URL
https://practice.expandtesting.com/login

## Desired Flow
I opened the login page. I typed the username practice and the password, which
you find in the environment variable PRACTICE_PASSWORD, then clicked "Login".

## Success Criteria
I am logged in and see the message "You logged into a secure area!"
```

[Section 2](#2-writing-a-good-intent-file) explains all sections of the file.

### Step 4: Start the authoring session

```bash
export PRACTICE_PASSWORD='SuperSecretPassword!'   # the practice site's public password
check_cep --host-name "$MYHOST" --service-description "$SERVICE" \
          --image localhost/check_cep:ai-latest --probe-location dev \
          --environ PRACTICE_PASSWORD --authoring
```

(`--probe-location` is a label for the place the check runs from; any word will
do while you experiment.)

You are now in a shell inside the container, already in your service folder.
Want to watch the AI's browser on your desktop? Add `--headed`, see
[Watching the session](#watching-the-session).

### Step 5: Let the AI write the test

```bash
opencode
```

Then give it this prompt (with the name of your intent file):

```text
Use the cep-test-authoring skill. Author the test described in @LoginCheck.ai.
```

The agent explores the website, writes the test, and runs it until it passes
reliably. It **asks you** when your description has gaps, for example a cookie
dialog you did not mention. It does not invent a passing test: if the website
does not do what you described, it tells you.

### Step 6: Review what it did

When the agent is done, quit opencode and read its report, `VERIFICATION.md`:

```bash
cat VERIFICATION.md
exit                 # leaves the container
```

The report says what was *Verified*, *Assumed*, *Could not verify*, and where
the website *Deviated* from your description. If something is wrong, **change
the intent file and run the session again**. Do not patch the generated test by
hand: then it no longer matches the intent.

Leave with `exit`, not by closing the terminal. A killed `check_cep` cannot
save what the session learned about the website.

### Step 7: Run your check

```bash
check_cep --host-name "$MYHOST" --service-description "$SERVICE" \
          --image ghcr.io/lausser/check_cep:latest --probe-location dev \
          --environ PRACTICE_PASSWORD
```

You should get an `OK - ...` line. Note the image: the plain one, without AI.

That is the whole loop. To put the check into monitoring, see
[Adding it to Naemon](#adding-it-to-naemon).

---

## 2. Writing a good intent file

This part is for the person who knows **what** should be checked. You write no
code and no selectors. Ask your admin for `intent-template.ai`, copy it to
`<service>.ai`, and fill it in.

| Section | What to write |
|---|---|
| Title, site, requested by, date | Who wants this check |
| `## Target URL` | The address where the check starts |
| `## Desired Flow` | **The most important part.** The protocol of a session you did yourself: "I opened …, I clicked …, I typed …, then I saw …". More detail is better. |
| `## Element Hints` *(optional)* | Anything that helps to find things: button labels, unusual layouts, elements that appear only sometimes |
| `## Values to Capture` *(optional)* | Numbers to record at every run, e.g. "the basket total in EUR". No alert thresholds: those are configured in monitoring, not in the test. |
| `## Browser` *(optional)* | The [language and time zone](#language-and-time-zone) the website should see |
| `## Success Criteria` | What must be true for the check to be OK, e.g. *"I am logged in, the basket shows the item I added, and the total is greater than zero."* |
| `## Lessons Learned` | Leave empty. The authoring sessions fill it. |

**Screenshots.** For a tricky element, crop a small screenshot, put it into the
`assets/` folder next to the intent file, and refer to it as
`@assets/login-button.png`.

**Other files.** You can refer to files of any type the same way, for example
`@assets/testdata.txt`. Use only letters, digits, `.`, `_`, `-` and `/` in the
names, no spaces. What the test must fulfil belongs in the intent file itself:
the critic of an unattended run does not see the contents of images or text
files.

**Labels.** Quote buttons and fields exactly as you see them, in the language you
see them in. The test uses these labels. A translation in parentheses, as in
*"Anmelden" (Sign in)*, helps the reader; the test never uses it. If the website
has no such label but words it differently in the same language, the test uses the
website's wording, and `VERIFICATION.md` lists both under *Deviations*.

**Cookie dialogs.** Some websites show a cookie dialog only sometimes: at
random, at certain hours, or only to visitors from countries whose law demands
it. If yours may, write *"If a cookie dialog appears, accept it."* under Element
Hints: the test then accepts it whenever it appears and records whether it did.
A success criterion that names the dialog makes it required, and the check fails
whenever it is missing.

**Passwords.** Better write where the password is than the password itself:
*"You find the password in the environment variable `APP_PASSWORD`."* Tell your
admin the value separately. Writing it in cleartext is allowed, for example for
a demo or a test application that protects nothing. Then everyone who can read
the files sees it, and the session [warns you](#passwords-and-tokens).

**The one rule.** The line *"DO NOT ALTER THE LINES ABOVE"* splits the file:

- **Above it is yours.** The test is measured against it, and the AI never
  changes it. You may change it between sessions, not while one is running.
- **Below it is the AI's**: it writes its *Lessons Learned* there.

When you are done, send `<service>.ai` and the `assets/` folder to your admin.

### Language and time zone

Many websites choose their language from the browser's. The check should see the
page you described, so the session fixes a browser language and a time zone
before it starts. Each is taken from the first place that names it:

1. the intent file:

   ```text
   ## Browser
   Language: en-US
   Time zone: UTC
   ```

   Write the heading and the lines exactly like this, without list or bold
   markers. Both lines are optional. Text inside `<…>`, such as the template's example,
   is ignored.
2. the authoring call: `--environ CEP_LOCALE=en-US --environ CEP_TIMEZONE=UTC`
3. the existing test, when you improve one that sets them
4. the machine you run `check_cep --authoring` on: its `LANG` and its time zone
   (UTC and `C` count as not set)

A test that sets neither ran with Playwright's `en-US` and UTC. When you improve
it, your machine's values apply; the session warns about the change. To keep it
as it was, write `Language: en-US` and `Time zone: UTC` into the intent.
A test that an earlier run left unfinished counts as existing, too: name the
values in the intent if it carries the wrong ones.

Usually you need none of this: your own machine already has the language you see
the website in. Name the values when the website is for users in another country.

The session shows the result before the prompt, and `cep_browser show` repeats
it later:

```text
check_cep: browser language en-US (intent)
check_cep: browser time zone none (Playwright default UTC)
```

An invalid value ends the session right there with exit code 2 and names the
place it came from. `none` means that the test sets nothing and runs with
Playwright's `en-US` and UTC; the AI explores with the same.

The values are written into the test, so the scheduled check presents them on
every host. `VERIFICATION.md` lists them with their source. To run a check with
other values once, see [the reference](reference.md#browser-language-and-time-zone).

**If the website answers in another language** (some decide by IP address or by
a cookie), the AI does not translate your labels. If it can still reach them, it
uses them and notes the difference under *Deviations*. If it cannot, it writes no
test and [refuses](#troubleshooting). Its revised intent then proposes a step
that switches the language on the page, or a `## Browser` section, or it says
that neither helps and quotes the labels the website shows.

**The test always starts at your Target URL.** If the AI finds what you describe
only at another address, for example the German shop at `/de`, it refuses and
proposes that address in the revised intent.

---

## 3. Running it for real

### A service that is already monitored

The session writes into the folder the check runs from. So **disable the
service's active checks** on every monitoring host that uses the folder, and
enable them again afterwards. Never author one folder in two sessions at once.

A check that is started on the same site with the same host name and service
description ends with `UNKNOWN - authoring in progress for <service> (PID N)`.
That is a courtesy, not a lock: a check on another monitoring host, or one that
reaches the folder under another name, runs the half-written test.

### Passwords and tokens

Pass each variable that the intent file names to the session, the same way the
production check gets it:

```bash
export APP_PASSWORD=...
check_cep … --authoring --environ APP_PASSWORD
```

The generated test reads the variable, so the check command in monitoring needs
the same `--environ`. The bare form `--environ NAME` forwards the value from
your shell, so it does not appear in the process list.

A `.env` file in the service folder works too (see
[Secrets in tests](writing-tests.md#secrets-in-tests)). Protecting it is the
monitoring admin's responsibility.

**Cleartext passwords.** If the intent file contains one, the agent asks whether
to use an environment variable instead. If you say no, the test uses the
password as written. The unattended `cep_authoring` run cannot ask and keeps it.
In both cases you get a `WARNING: CLEARTEXT PASSWORD`, also noted in
`VERIFICATION.md`.

### Adding it to Naemon

Host name and service description select the service folder, so an authored
check needs nothing but a normal service definition:
[Add your own check](monitoring.md#add-your-own-check). If the test reads a
password, see [A password](monitoring.md#a-password).

### Services with layers or archives

"The authored test is the scheduled test" holds when the check command reads the
default service folder. If it passes `--test-artifact` layers or a `.tgz`, the
session sees neither. Then:

1. Author the layer you want to change:
   `check_cep … --authoring --test-artifact <layer directory>` (exactly one
   directory; archives are refused). `KNOWLEDGE.md` is then taken from its
   parent folder.
2. Rebuild the archive, if the command uses one.
3. Run the full check command once before you enable the check again.

### Watching the session

Add `--headed` to the authoring command (or `--vnc` where that fails, e.g.
Wayland with SELinux). See
[Headed Mode](debugging.md#headed-mode--watch-tests-live-on-your-desktop) for
what your desktop needs. Two browsers appear in turn:

- the AI's **exploration** browser, while it looks for stable ways to find the
  elements;
- the **verification** run of the generated test. `export CEP_SLOW_MO=400`
  slows it down enough to follow.

The scheduled check never opens a window. (`CEP_SPECTATE` is something else: it
is only read by this project's own test suite.)

### Keep the check short

The check runs under `check_cep --timeout`, by default **60 s**. A monitoring
check should be quick and focused, not a tour through the website. If a flow
needs longer, agree on a timeout with whoever owns the service.

### Improving a test later

Start the same authoring command again. The intent file with its *Lessons
Learned*, the test and `assets/` are there as you left them. Change the intent
if the goal changed, then ask the agent to improve the existing test.

### Moving the test somewhere else

For another monitoring site or for S3, run `cep_package` in the authoring shell.
It builds `<name>-<YYYYMMDD>.tar.gz` in the results folder
(`var/tmp/check_cep/<host>/<service>/`), where `<name>` is the name of the `.ai`
file. Everything sits in a top-level folder `<name>/`. Use it with
`--test-artifact <archive>` or upload it to S3.

The archive includes the intent file, the test and any `.env`. If those hold
real credentials, treat the archive as a secret. `cep_package` warns when it
finds what looks like a cleartext password.

### Troubleshooting

| You see | What to do |
|---|---|
| `--authoring workspace does not exist` | Create the folder the message names (`mkdir -p <path>/assets`) and put the intent file there |
| `WARNING: no intent file` or `several intent files` | The session starts anyway. Keep exactly one `<service>.ai` in the folder |
| `UNKNOWN - authoring in progress for <service> (PID N)` on a scheduled check | A session holds the service. End it with `exit` |
| `WARNING: authoring left unexpected file in workspace` | The session left something that is not part of a test. Nothing is deleted; remove it if the check does not need it |
| A warning that `KNOWLEDGE.md` changed during the session | [Merge the two files by hand](#site-knowledge) |
| cannot create or write the test folder | The folder is not writable for the user who runs `check_cep`. On OMD, run `--authoring` as the site user |
| `crun: make '…/overlay/…/merged' private: Permission denied` | See [this fix](troubleshooting.md#permission-denied-making-overlay-merged-private) |
| Long silence, no output | The free model has a daily limit and may stall instead of failing. Retry later, or use [another model](#other-ai-models) |
| The agent will not call the test done | It found a real difference between your description and the website. Change the intent file, not the test |
| `cep_browser: invalid language …` or `invalid time zone …`, the session ends at once | Correct the value at the place the message names. The form is `en-US`, not `en_US.UTF-8`; `Europe/London`, not `GMT+1` |
| `cep_browser: language of the existing test cannot be determined` | The message says why. Name the value in the intent's `## Browser` section or with `--environ CEP_LOCALE=…` |
| `cep_browser: the session started with …` | The intent was changed after the session started. Leave with `exit` and start it again |
| `CRITIC: answer … has no readable verdict` in an unattended run | Nothing to do if the run goes on: the AI reviewer is asked once more. If it happens often, read the answers in `<service>-critic-unreadable.txt` in the results folder; the model may be overloaded or too weak |
| `REFUSED — see …/VERIFICATION.md` and a `HINT:` line, exit code 3 | The AI found no faithful test for the intent. Its reason and a revised intent are in `VERIFICATION.md`; change the intent file as the HINT says and run again |

### Exit codes of an unattended run

`cep_authoring` (the unattended loop) ends with one of these codes. They are
shell codes, not monitoring states.

| Code | Outcome (`<service>-metrics.json`) | What to do |
|---|---|---|
| 0 | `packaged` | Review and deploy the package |
| 1 | `cap_reached` | Read the progress report; refine the intent or finish the test in a session |
| 2 | `preflight_fail`, `workspace_unwritable`, or a usage error | Fix what the message names |
| 3 | `refused` | The AI found no faithful test for the intent. Fix the intent as the log's `HINT:` says (reason and revised intent in `VERIFICATION.md`) and run again |
| 3 | interrupted (no metrics; formerly 130) | Run again |

`check_cep --authoring` passes 0 to 3 through. It maps a container exit 130
(Ctrl-C) to 3 with `authoring session interrupted (exit 130)`, and every other
code above 3 to 3 with `authoring session ended with exit code N`. It also
returns 3 when the session's site knowledge could be saved nowhere. The output
tells these cases apart: a refusal has the `REFUSED — see` line and
outcome `refused`, a failed knowledge sync its own message.

### Coming from check_cep before 0.30.0

See [Migrating from the host-level layout](#migrating-from-the-host-level-layout-check_cep-before-0300).

---

## 4. Under the hood

### The service folder

```
etc/check_cep/tests/<host>/
├── KNOWLEDGE.md              what sessions learned about the website, shared by its services
└── <service>/                service folder = authoring workspace = scheduled test
    ├── <service>.ai          intent (exactly one)
    ├── <service>.test.ts     the generated test
    ├── playwright.config.ts
    ├── functions/            helpers
    ├── assets/               reference files: cropped screenshots, documents
    ├── VERIFICATION.md       the session's report
    └── .env                  optional
```

[Where tests and results live](monitoring.md#where-tests-and-results-live)
compares the paths of a scheduled check and an authoring session.

### What the session sees

| In the container | What it is | After the session |
|---|---|---|
| `/home/pwuser/tests` | the service folder, read-write; the shell starts here. Other services are not visible | kept |
| `$CEP_KNOWLEDGE_FILE` (`/home/pwuser/knowledge/KNOWLEDGE.md`) | a copy of the host's `KNOWLEDGE.md` | copied back |
| `/home/pwuser/scratch/` | for exploration: probe scripts, trial screenshots, Playwright output | discarded |
| `/home/pwuser/results/` | progress reports, metrics, packages | kept |

At the end, `check_cep` warns about every new file in the service folder that is
not part of the layout above. It deletes nothing.

The `ai` image adds the agent `opencode`, `playwright-cli` (the agent's view
into the browser: snapshot, eval, console, network requests, screenshots) and
the `cep-test-authoring` skill with the agent's instructions.

`playwright-cli` is the CLI of the image's own Playwright and explores on the
browser a check runs on: Playwright's Chromium at 1280×720, the headless shell
headless and full Chromium with `--headed`/`--vnc`
(`/home/pwuser/.playwright/cli.config.json`). The skill forbids `--browser`
and `PLAYWRIGHT_MCP_BROWSER`, which would switch to another browser. Tests for
Lightpanda or with `channel: 'chrome'` ([Google Chrome as an
opt-in](writing-tests.md#google-chrome-instead-of-chromium)) are explored in
Chromium as well; the RUN phase then checks them on their own browser. The
image has no Microsoft Edge.

### Site knowledge

After the session, `check_cep` copies the changed `KNOWLEDGE.md` back.

- If someone else changed the host's file meanwhile (for example a second
  session on another service), your version is saved next to it as
  `KNOWLEDGE.md.<service>.<YYYYMMDD-HHMMSS>.new`, and a warning names both
  files. Merge them by hand, then delete the `.new` file.
- If the host folder is not writable, your version goes to `KNOWLEDGE.md` in the
  results folder.
- If it can be saved nowhere, the temporary folder is kept and `check_cep`
  exits 3.

### No AI at run time

A scheduled check is an ordinary deterministic Playwright test. It needs no AI
credential (the credentials of the tested website are still needed) and none of
the authoring tools. Nothing is forwarded into the container implicitly: only
the names you give with `--environ` arrive there, even if your shell has
`OPENCODE_API_KEY` or `GEMINI_API_KEY` set.

### Other AI models

The default is opencode's free model `opencode/big-pickle`. Others are chosen
with `--environ`:

```bash
# a paid model of the same provider
export OPENCODE_API_KEY=...
check_cep … --authoring \
    --environ OPENCODE_MODEL=opencode/<paid-model> --environ OPENCODE_API_KEY

# Google Gemini
export GEMINI_API_KEY=...
check_cep … --authoring \
    --environ OPENCODE_MODEL=google/gemini-3.1-flash-lite --environ GEMINI_API_KEY

# your own or a third-party provider, described in a file
check_cep … --authoring \
    --opencode-config ~/.config/opencode/cep-providers.json \
    --environ OPENCODE_MODEL=myllm/my-model \
    --environ MYLLM_API_KEY
```

The file given to `--opencode-config` is an opencode configuration fragment,
typically just the providers. opencode merges it over the configuration in the
image, so do not copy the other sections. An OpenAI-compatible endpoint:

```json
{
  "providers": {
    "myllm": {
      "name": "My LLM gateway",
      "package": "aisdk:@ai-sdk/openai-compatible",
      "settings": {
        "baseURL": "https://llm.example.com/v1",
        "apiKey": "{env:MYLLM_API_KEY}"
      },
      "models": {
        "my-model": {
          "name": "my-model",
          "settings": { "reasoningEffort": "high" },
          "variants": [
            { "id": "fast", "settings": { "reasoningEffort": "low" } }
          ]
        }
      }
    }
  }
}
```

The older form with `provider`, `npm` and `options` still works; opencode
converts it.

`OPENCODE_MODEL` is `<provider>/<model>`, where `<provider>` is the key under
`providers` (here `myllm`) and `<model>` the key under `models`. Append
`#<variant>` to pick a variant, e.g. `myllm/my-model#fast`. The model must
resolve in the session's configuration:

- In an interactive `--authoring` session it becomes opencode's default model:
  start `opencode` in the shell and it is already selected. A model that does
  not resolve gives a warning, and the shell starts anyway with opencode's own
  default:

  ```
  cep_model: warning: model 'myllm/nosuch' does not resolve; available providers: myllm, opencode
  ```

- An unattended `cep_authoring` run stops in PREFLIGHT with exit code 2 and
  the same message without `warning:`. It never falls back to another model.
  The resolved reasoning effort is recorded as `effort` in
  `<service>-metrics.json`.

`cep_model check` in the authoring shell shows what the session resolves, e.g.
`model=myllm/my-model effort=high`.

### Migrating from the host-level layout (check_cep before 0.30.0)

Earlier versions mounted the whole folder `tests/<host>/` and kept the intent
file next to the test folder. This layout is neither detected nor migrated. Move
the files by hand, once per service:

```bash
cd "$OMD_ROOT/etc/check_cep/tests/$MYHOST"
mkdir -p "$SERVICE/assets"
mv "$SERVICE.ai" "$SERVICE/"                  # the intent goes into the service folder
mv *.png "$SERVICE/assets/" 2>/dev/null       # reference images the intent names
rm -f "$SERVICE"-progress.md "$SERVICE"-metrics.json   # these now go to the results folder
```

Change `@name.png` in the intent file to `@assets/name.png`. `KNOWLEDGE.md`
stays where it is. Old `<service>-<date>.tar.gz` archives in the host folder are
no longer needed.

### How the workflow is tested

The workflow runs against a self-contained sample application with hand-written
pairs of intent and ideal test in `tests/authoring-eval/`. The evaluation with a
real AI model only runs with `CEP_AI_EVAL=1`. See
[tests/authoring-eval/README.md](../tests/authoring-eval/README.md).
