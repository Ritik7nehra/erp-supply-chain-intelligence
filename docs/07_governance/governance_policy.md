# Data and AI governance

A proposed policy for this project. The roles are job titles, not real people.
What exists and how good it is are in the generated
[data inventory and scorecard](data_inventory.md).

## 1. Who owns what

| Role | Owns | Decides |
|---|---|---|
| Data lead | Reference data, the pipeline, the quality rules | What blocks a load |
| Materials data steward | Material master | Merges, units, costs |
| Engineering lead | BOMs, routings, production history | Structure corrections |
| Warehouse lead | Stock, locations | Counts and adjustments |
| Procurement lead | Vendors, info records, purchasing | Vendor merges, terms |
| Commercial lead | Customers, sales, prices, retail data | Prices, customer handling |

## 2. Classification and handling

| Level | Means | Rules |
|---|---|---|
| Restricted | Identifies an individual | Migration and ERP only. Never in the warehouse, dashboards or BI extracts. Deleted from migration copies 90 days after go-live. |
| Confidential | Costs, prices, orders, product structure | Project team and owning role. |
| Internal | Reference data | Anyone in the company. |
| Public | Published competition data | No limit beyond its licence. |

The pipeline enforces the first rule twice: a dbt test fails if an individual's
name, street, account number or postal code is in the warehouse, and the
inventory step stops if it finds any.

Data that is not needed is not extracted: passwords, payment cards, human
resources records, phone numbers and e-mail addresses.

## 3. Quality issues

| Severity | Handling | Time limit |
|---|---|---|
| Reject | Record is left out of the load until the steward fixes it | Before the next mock load |
| Warn | Loaded and listed for the steward | Before go-live, or a signed waiver |

A rule change needs the data lead's approval and a test. The error ledger used
to measure the rules is never read by the rules or by the corrections.

## 4. New requests: analytics, automation or AI

Every request is sorted before anyone builds it (see [`triage/`](../../triage/)).

| Route | When | Examples of what gets built |
|---|---|---|
| Analytics | Someone needs to know or understand something | Query, dashboard, one-off study |
| Automation | Steps follow fixed rules and repeat | Schedule, workflow, integration, form check |
| AI | The work needs prediction, or reading of free text, images or speech | Model, with monitoring and a human fallback |

Start with the simplest route that works. A rule that can be written down is
automation, even if someone asks for "AI".

## 5. Extra review

A request goes to the governance review before build if it:

* uses personal data;
* affects a person's job, pay, credit or access;
* acts on money or stock without a person approving;
* would send company data to an outside service.

For AI work the review asks: what happens when it is wrong, who notices, what the
fallback is, and what baseline it has to beat.
