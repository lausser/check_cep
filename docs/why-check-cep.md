# Why check_cep

For whoever decides where the money goes. One page, no code.

## The problem

Your web server answers, every dashboard is green, and nobody can place an
order: the login form is broken, a payment page returns "not found", a button
stopped working after an update. Simple monitoring does not notice. Your
customers do.

The remedy is a robot customer that goes through the real website every few
minutes and raises an alarm when something fails. Vendors sell this as
*synthetic monitoring* or *end-to-end monitoring*.

## The eye-opener: count your runs

Synthetic monitoring services typically charge by the check or by the run
(look at your own quote). Runs add up quickly:

> 20 customer journeys × every 5 minutes × 3 locations =
> **518,400 runs per month**

At a price of only one tenth of a cent per run, that is about 518 per month, or
**6,200 per year**, in your currency. At one cent per run it is ten times that.
These prices are examples for the arithmetic, not any vendor's price list: put
in the number from your quote.

**With check_cep there is no price per run.** Checking more often, adding a
journey or adding a location costs no license fee.

## What it does cost

**Computing power.** Measured on the two example checks that come with check_cep:

| One run | CPU time | Peak memory | Duration |
|---|---|---|---|
| Order in a demo web shop, 6 steps | 5.5 s | 490 MB | 8 s |
| Find a page on a company website | 6.0 s | 630 MB | 5 s |

By CPU time alone, one processor core has room for about 50 such checks every
5 minutes. That is arithmetic from single runs, not a load test: plan with a
generous reserve. Still, dozens of customer journeys fit on one small server,
quite possibly the monitoring server you already have.

**People.** Someone writes the checks and adapts them when the website changes.
You pay this with a commercial product too. check_cep can have an
[AI write the first version](ai-authoring.md) from a plain-language description.

**What you do not get.** No vendor hotline or service-level agreement comes with
it. Check locations around the world are servers you run yourself.

## Why the risk is small

- **It fits what you have.** It is a plugin for Nagios, Naemon and OMD. Alerts,
  escalations, graphs and reports work as they do today.
- **Standard technology.** The checks are ordinary
  [Playwright](https://playwright.dev/) tests, a widely used open-source tool
  from Microsoft. Many testers already know it, and the tests remain useful if
  you ever switch.
- **Your data stays with you.** Checks, passwords and screenshots stay on your
  servers. The exception is the optional AI authoring, which sends what it sees
  of the website to the AI model you choose.

## License

Apache 2.0 **with the Commons Clause**. Using it in your own company costs
nothing. Selling it, or offering it to others as a paid service, needs a
commercial license; see [LICENSE](../LICENSE).

## Compare it yourself

| | Commercial service | check_cep |
|---|---|---|
| Runs per month (journeys × runs per day × 30 × locations) | | |
| Price per run, or per check | | 0 |
| License or subscription per year | | 0 |
| Servers per year | included | your cost |
| Work to write and maintain checks | your cost | your cost |
| Setup and operation | | your cost |
| Vendor support | | not included |

To see it work before you decide, ask a technician to spend a few minutes on
the [three commands in the README](../README.md#try-it).
