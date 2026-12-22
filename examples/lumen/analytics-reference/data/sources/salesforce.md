---
id: source.salesforce
type: source
title: Salesforce (CRM)
owner: revops
status: reviewed
updated: 2026-10-19
system: Salesforce
sync: Fivetran, every 6 hours, into raw_salesforce.*
see_also: [source.stripe, entity.customer, metric.net-revenue-retention]
tags: [crm, bookings, revenue]
---

## Authoritative for
- Pipeline, bookings, and what was signed when (`close_date`)
- Sales-assisted contract terms: term length, contract type, special terms
- Account segment (`segment__c`) and account owner

## Not authoritative for
- **ARR, or anything derived from it.** Bookings aren't ARR. ARR comes only from [[source.stripe]] through [[query.fct-arr-daily]].
- Self-serve (monthly) customers. They never touch Salesforce.

## Tables
- `raw_salesforce.accounts`: one row per sales-assisted account. `stripe_customer_id__c` joins to [[entity.customer]].
- `raw_salesforce.opportunities`: one row per deal. `type` is New Business, Expansion, or Renewal.

## Known issues
- **Opportunity `amount` is the annual contract value at signing, not ARR.** It counts from `contract_start_date__c`, which is usually the signature date. A renewal's `amount` is the renewed value, not the change, so summing Expansion and Renewal amounts double-counts.
- **Launch Program contracts have free months that Salesforce doesn't show** (`contract_type__c = 'Launch Program'`, first signed 2026-10-14). The customer gets the first months of an add-on free. The free months are written only in the signed order form. `special_terms__c` just says "Launch Program terms per Order Form …". Salesforce carries the full `amount` from `contract_start_date__c`. In Stripe, billing ops set the subscription up as `active` from the start, with a 100%-off coupon for the free months (see [[source.stripe]]). **Free months aren't ARR, and they aren't expansion in [[metric.net-revenue-retention]].** The add-on counts from its first paid month ([[metric.arr]]).
  - Acme Logistics, Order Form LP-0007: Automations add-on, $216K a year, 3 free months, first paid month starting 2027-01-15.

## History
- **2026-10-19:** Added from proactive-enrichment finding `ENR-e022cd`. Acme Logistics signed the first Launch Program contract on 2026-10-14. From #deal-desk, the same day: "Acme LP-0007 is closed. First 3 months free per the order form; billing ops is putting a 100% coupon on it so it doesn't invoice. SFDC shows full ACV, finance please note." Finance accepted and re-certified [[query.fct-arr-daily]] to exclude free months.
