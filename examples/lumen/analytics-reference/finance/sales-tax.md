---
id: register.sales-tax
type: register
title: Sales tax (Texas and New York, from 2027-01-01)
owner: finance
status: reviewed
updated: 2026-11-16
system: Stripe Tax + this register
uses: [source.stripe]
see_also: [metric.arr, query.fct-arr-daily]
tags: [finance, tax, billing]
---

## What changed
Lumen passed the sales-tax registration thresholds in Texas and New York in 2026 and has registered in both. From **2027-01-01**, every invoice to a taxable customer in either state carries sales tax. Nothing changes anywhere else. The rules below come from our outside tax advisor's memo (2026-11-10). (All entries are fictional.)

## Who gets charged
1. **Tax follows where the customer's users work, not where the bill goes.** For sales-assisted customers, that's the "primary use location" on the signed order form. Stripe's `address_state` is the billing address, which is often a headquarters or AP office in another state. Every customer where the two differ is listed below. For self-serve customers, use the Stripe address.
2. **Customers with an exemption certificate on file aren't charged.** Billing ops keeps the certificates. They're listed below. Stripe's `tax_exempt` flag was never maintained (it says `none` for every customer), so don't use it.
3. **Subscriptions are taxable in both states.** Texas taxes software like ours as a data processing service, on 80% of the price.

## Rates for estimates
| State | Rate | Applied to | Effective rate |
|---|---|---|---|
| Texas | 8.25% (6.25% state + 2% local) | 80% of the price | 6.6% |
| New York | 8.875% (New York City; most of our New York users are there) | the full price | 8.875% |

Stripe Tax works out the exact rate on each invoice. For "how much tax a year", apply these rates to each taxable customer's current [[metric.arr]], from the certified query [[query.fct-arr-daily]].

## Exemption certificates on file
| Customer | Stripe ID | State | Type | Certificate expires |
|---|---|---|---|---|
| Willowworks Learning | `cus_tMTjfCbYtB4klp` | TX | Public university | 2029-04-22 |
| Lakemark Health | `cus_vEcDpbDkkMrEZC` | NY | Nonprofit hospital, 501(c)(3) | 2029-08-06 |
| Northworks Health | `cus_7qRp8FKwOC7ALv` | TX | Nonprofit hospital, 501(c)(3) | 2030-08-24 |
| Goldenstead Learning | `cus_TWDEriPU9kKQio` | NY | Public university | 2027-06-16 |
| Lakeport Clinics | `cus_3NKE8w7ImuWYpy` | TX | Nonprofit clinic network, 501(c)(3) | 2029-11-04 |
| Silverpath Health | `cus_pOsnSxRfvDjtMM` | NY | Nonprofit hospital, 501(c)(3) | 2030-05-05 |
| Harborpoint Health | `cus_HeOtd62yh30KD6` | TX | Nonprofit hospital, 501(c)(3) | 2028-05-08 |

Other hospitals, clinics and schools are taxed like anyone else until billing ops has their certificate.

## Where the users aren't where the bill goes
From the signed order forms. Every other customer's users are in its billing state.

| Customer | Stripe ID | Billed to | Users in | Taxed from 2027-01-01? |
|---|---|---|---|---|
| Basaltbridge Pharmacy | `cus_FlKuljy4BpWv5Z` | CA | TX | Yes, Texas |
| Granitespring Dental | `cus_xBu0esQFAWTaPl` | CT | NY | Yes, New York |
| Summitbridge Partners | `cus_P1ktfGIafnhodC` | IL | TX | Yes, Texas |
| Prairieworks Freight | `cus_OM3UNxHOFtoiti` | DE | NY | Yes, New York |
| Prairiepoint Systems | `cus_hW2KTGc1trvi1c` | CA | TX | Yes, Texas |
| Tamarackspring Pharmacy | `cus_lIrqksw0dOfMOU` | NJ | NY | Yes, New York |
| Falconspring Systems | `cus_1Te9MpbIf0cVAa` | IL | TX | Yes, Texas |
| Brightvale Studios | `cus_N5bQObLkjlUtCW` | NJ | NY | Yes, New York |
| Pinefield Builders | `cus_FZwcc39NsWDIUB` | CA | TX | Yes, Texas |
| Riverstone Builders | `cus_oclZPxy6hnNy7f` | NJ | NY | Yes, New York |
| Maplewood Energy | `cus_Y0670yXPOFxJtO` | CO | TX | Yes, Texas |
| Clearport Insurance | `cus_PrsatahCScANlk` | CA | NY | Yes, New York |
| Goldenfield Analytics | `cus_5YNsq0Sq5p0Dd7` | TX | OK | No |
| Copperstone Retail | `cus_Y1Si4MeggX3X8i` | NY | NJ | No |
| Highlandstone Builders | `cus_aqaWxuu0PAfWeZ` | TX | LA | No |

## History
- **2026-11-16:** Added from proactive-enrichment finding `ENR-61a5b1`. From #billing-ops, 2026-11-12: "Tax memo is in. TX and NY go live 1/1. Tax goes by where the users are per the order form, not the bill-to address, so we'll have to fix a bunch of customers in Stripe. We have exemption certs for the nonprofit hospitals and clinics and the two public universities, don't charge them. And ignore the tax_exempt field in Stripe, nobody has ever filled it in." Finance accepted, with the order-form locations and the certificate list attached.
