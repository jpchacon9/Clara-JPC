# BillPay Mexico: what is happening, what it is worth, and the bet for two quarters

**From:** Juan Pablo Chacon Bonansea · **For:** Clara, Product Lead case study, Payments Mexico · **Date:** December 15, 2026

**Bottom line.** BillPay is not losing customers to price, and half the base is not inactive. The FIN0_120 offer bought customers who left when financing stopped being free. Mid-size companies leave when their payment run never moves into BillPay with invoice references. That second loss is the expensive one, and it is fixable. **Bet: A (link every payment) + F (measure and test).** Leave out price/win-back, the ERP integration, the provider move and the collections pilot.

## 1. What is happening
- **The dashboard overstates the loss.** 454 of 900 companies older than six months show no payment in 30 days. Of those, 94 paid since 1 May (60 only pay RCV/INFONAVIT every two months), 90 had nothing due and 30 lost their SAT/ERP connection. **Really lapsed: 240 (26.7%).** The "month-5 drop" is the offer ending on day 120: offer cohorts go from 86.0% to 50.3% between periods 4 and 5, the rest from 77.7% to 76.0%.
- **The offer bought weak customers at a loss.** Offer companies lapse 45% vs 17.5% for the rest, and they are 135 of the 240 lapsed. Those with a one-person finance team lapse 67%. Contribution was MXN -603k during the free months, with MXN 158M financed for free. Accountant-referred companies of the same months, which were not eligible, lapse 18.3%, as before the offer.
- **Mid-size companies (finance team of 3 or more) are the real loss, and the cause is workflow.** They lapse 36.6%, vs 7.6% for small ones.
  - **Payment workflow.** Mid companies whose first 30 days are mostly SINGLE payments lapse **91%** (n=67); those that send their payment run as a bulk file lapse **4.5%** (n=110). Mid companies whose bulk payments mostly lack the invoice UUID lapse 78%, vs 13%.
  - **Linking.** Unreferenced payments fall to a matcher that tries once, at provider confirmation. Provider A sends per-payment detail a day later, so its matcher links 25% of them (56% on Provider B). Customers link the rest by hand: **50 minutes per payment**, mostly at month-end close.
  - **It shows by day 30.** A score built only from a company's first 30 days and signup profile ranks a leaver above a stayer 90% of the time on 216 companies it never saw (segment alone: 69%). CS can act at day 30, which is where F intervenes.
- **Price does not explain it.** Only 1 of 75 lapsed mid companies stopped after April 2026, when Fintech A went free; 60 left in 2025. The "price" survey fired at offer end and after every 60-day gap, and 58 of 521 recipients answered. SPEI fees are MXN 0.3M against MXN 35.5M of financing fees: **financing is 99.2% of revenue.**

## 2. What it is worth
- **Mid companies are 54% of last-12-month contribution** (MXN 11.9M), MXN 8.0k a month each when active. Lapses cost **MXN 5.1M a year** at pre-lapse run rate (mid 3.5M, small 1.6M). Lapsed offer companies were net negative (MXN -0.37M a year), so winning them back at the old price loses money.
- **At stake now:** 28 active mid companies with a rising unlinked share, worth MXN 1.96M a year; that pattern preceded 11 of 14 late mid lapses. Also 25 new mid companies paying one by one at day 30, 18 of them still paying in June.

## 3. What the data cannot tell us
Why a given company left (no reason field, anonymous survey); departures after 1 May, so Fintech A's effect is not yet visible; whether a payment carried a UUID (inferred from link timing); price elasticity (everyone paid MXN 9).

## 4. The bet for two quarters
- **Do.** **Q3: A stage 1** (bulk template that requires the UUID, matcher retry on Provider A's next-day detail file, better matching screen; 12 eng-wk) **+ F** (retention view; CS enrolls every new mid company at day 30: half move to the UUID bulk file, half are held out; 8 eng-wk). **Q4: A stage 2** (several invoices or part of one; 12 eng-wk), only if stage 1 and F's first readout pass.
- **Leave out.** D (wrong diagnosis; re-buys customers who left the offer), B (reaches 41% of companies, lands too late), E (A's retry gets the same gain without new contracts), C (section 6).
- **Cost against capacity (Annex 7).** 32 of 72 eng-wk (Q3 20, Q4 12; limit 36 a quarter), 5 of 12 design-wk, 70 of 160 CS hours (the rest funds the treatment arm), MXN 220k of 900k. The 40 eng-wk left are a buffer: Provider A slipped its last two commitments by 4 and 9 weeks.
- **What would change course.** F shows no retention gain by week 10 (stage 2 stops; its 12 weeks go to B), payments on the UUID template stay above 5% unlinked, or May–June shows own-funds payers leaving for free SPEI (then I test price on own-funds payments only).

## 5. Who buys, who uses, and why BillPay over the bank or the ERP
**Small companies:** the owner decides, wants to pay later, and stays. **Mid companies:** the controller buys; an accounts-payable analyst uses it and lives month-end close. The bank portal is free and takes bulk files but links no invoices and gives no credit; the ERP reconciles but moves no money. BillPay wins on paying later plus the invoice inbox, and keeps them only if the payment run reconciles without extra work (39% of finance leads in the 2025 survey, against 41% for price).

## 6. Retention vs the collections pilot, on one measure
Measure: 12-month incremental contribution minus cost (engineer-week MXN 28k), base case; 24 months adds a year at the month-12 rate. Equal at 12 months, opposite in direction:

| Option | Cost | Net, 12 months | Net, 24 months | Run rate at month 12 |
|---|---|---|---|---|
| A + F, link every payment + measure | MXN 1,116k | -882k | **+323k** | **+1.21M a year** |
| C, collections pilot | MXN 598k | **-872k** | **-1.28M** | **-0.41M a year** |

**A + F pays back in month 21, C not within 36 months.** C nets -380k even in its best case: it replaces a 1.5% financing margin with a 0.3% fee nobody has agreed to pay, and needs a credit-policy change.
