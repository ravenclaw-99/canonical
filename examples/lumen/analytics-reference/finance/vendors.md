---
id: register.vendors
type: register
title: Vendor register
owner: finance
status: reviewed
updated: 2026-10-12
system: NetSuite (AP) + this register
tags: [finance, expenses, ap]
---

## What this is
Every vendor Lumen pays over $10K a year, with how it's billed, its expense category, and when its contract renews. Used for expense tracking, AP forecasting, renewal planning, and the opex lines in [[model.operating-model]]. Smaller vendors are in NetSuite only. (All entries are fictional.)

**This register, not NetSuite, is the source for contract terms.** Accounts payable (`raw_netsuite.vendor_bills`) shows what was billed, not who it was for or when the contract ends.

| Vendor | Category | Billing | Terms | Owner | Renewal | Notice |
|---|---|---|---|---|---|---|
| AWS | COGS: hosting | monthly, usage; billed on the 3rd for the prior month | card | eng | EDP commit runs to 2027-06-30 | n/a |
| Snowflake | COGS: data platform | **AWS Marketplace** private offer, $22,000 a month **on the AWS invoice** | via AWS | data | 2027-01-31 | 30 days |
| Datadog | R&D: monitoring | **AWS Marketplace** private offer, $7,500 a month **on the AWS invoice** | via AWS | eng | 2027-04-30 | 30 days |
| Google Ads | S&M: paid acquisition | monthly, usage | card | growth | n/a | n/a |
| LinkedIn Ads | S&M: paid acquisition | monthly, usage | card | growth | n/a | n/a |
| WeWork | G&A: facilities | monthly membership, term to 2026-12-31 | net 15 | ops | 2026-12-31 | 30 days |
| Salesforce | S&M: CRM | annual | net 30 | revops | 2027-02-15 | 60 days |
| Gong | S&M: sales tools | annual | net 30 | revops | 2027-02-01 | 45 days |
| Slack | G&A: software | annual | net 30 | it | 2027-01-10 | 30 days |
| Zendesk | COGS: support tools | annual | net 30 | cx | 2027-03-05 | 30 days |
| Okta | G&A: software | annual | net 30 | it | 2027-04-20 | 60 days |
| Figma | R&D: design tools | annual | net 30 | eng | 2027-06-12 | 30 days |
| Carta | G&A: legal & equity | annual | net 30 | finance | 2027-05-15 | 30 days |
| Notion | G&A: software | annual | net 30 | it | 2027-09-01 | 30 days |
| Fivetran | G&A: data tooling | monthly | card | data | n/a | n/a |
| Gusto | G&A: payroll | monthly | auto-debit | finance | n/a | n/a |
| Harbor & Pine LLP | G&A: legal & equity | as billed | net 30 | finance | n/a | n/a |
| Meridian Audit Partners | G&A: audit & tax | annual engagement, billed March and April | net 30 | finance | engagement letter each January | n/a |

## Rules
- **The AWS invoice isn't all AWS.** Snowflake and Datadog are bought as AWS Marketplace private offers, so their charges are on the AWS invoice. Accounts payable shows one "Amazon Web Services" bill, coded to hosting. **Split them out at the amounts above before ranking vendors, comparing hosting cost, or planning renewals.** NetSuite still lists "Snowflake Inc." and "Datadog, Inc." from before they moved to Marketplace (February and May 2025). They're inactive in NetSuite, but we still use both.
- **Marketplace spend counts toward the AWS commit** (EDP: $900K a year through 2027-06-30). Cutting Snowflake or Datadog without replacing that spend puts the commit at risk. Talk to eng before renegotiating either one.
- **Act on a renewal by its renewal date minus the notice period.** Contracts renew automatically if nobody gives notice. Renewal planning starts 90 days before the notice deadline.
- Annual prepaids are amortized monthly in the P&L. AP forecasting uses the cash date.
- New vendors over $10K/yr need a row here before the first payment.
- Payment terms and accrual rules: [[register.ap-ar]].

## History
- **2026-10-12:** The Snowflake row was corrected (it still said "annual prepaid credits, renewal 2027-03-01"), and Datadog was added. Both came from proactive-enrichment finding `ENR-fc2f46`. From #procurement, 2026-10-07: "Heads up, Snowflake's Marketplace private offer is up Jan 31, 30 days' notice. It's on the AWS bill, so it won't show up in NetSuite under Snowflake."
