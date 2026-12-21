# Apollo playbook for lead generation

## Contents
1. Tools and what they cost
2. Credit estimate formula
3. Choosing industry keywords and codes (any industry)
4. Who buys what (titles by offer)
5. Buying signals (any offer)
6. Known quirks and fallbacks
7. Client history and deduplication
8. Verification checklist

## 1. Tools and what they cost

| Step | Tool | Cost |
|---|---|---|
| Account check | `apollo_users_api_profile` (`include_credit_usage`, `include_waterfall_capability`) | free |
| Client's lists | `apollo_labels_index` (`q_name`, `label_modality: "contacts"`) | free |
| Client's existing leads | `apollo_contacts_search` (`contact_label_ids`, `fields`) | free |
| Company search | `apollo_mixed_companies_search` | 1 credit per page with results |
| People search | `apollo_mixed_people_api_search` | free |
| Company enrichment | `apollo_organizations_bulk_enrich` (10 domains/call) | 1 credit per match |
| Contact enrichment | `apollo_people_bulk_match` (10 people/call) | 1 credit per match, phone reveals extra |
| Phone reveal result | `apollo_webhook_result_show` | free (poll) |
| Save new contacts | `apollo_contacts_bulk_create` | free |
| Add to list | `apollo_labels_add_entity_ids_to_label_names` | free |

Tool schemas are deferred: load them with ToolSearch (`select:<name>,...`) before the first call.
Always set `_model`, `_effort` and a stable `_conversation_ref` on Apollo calls.

## 2. Credit estimate formula

```
company search pages   ≈ 1–3 (one more if keeping companies with no revenue figure)
company enrichment     ≈ companies needed × 1.5, only for companies missing headcount/revenue/age
contact enrichment     = new (not already saved) leads × 1.2 for replacements
phone reveals          = extra per number found (only if mobile credits > 0)
```
Example: 30 leads, 3 per company → 10 companies → ~3 + 15 + 36 ≈ 54 credits, plus phone reveals.
People already saved for another client cost nothing to reuse.

## 3. Choosing industry keywords and codes (any industry)

1. Write 4–6 keyword variants: the trade term, the everyday term, singular/plural, and the main
   product words (e.g. "industrial valves", "valve distributor", "flow control").
2. Find the industry's NAICS / SIC codes and add them as `organization_naics_codes` /
   `organization_sic_codes` — they cut out companies that only mention the keyword. Codes are
   prefixes: a 4-digit NAICS covers its 5- and 6-digit children.
3. After the first search, look at the NAICS codes of the results: codes that keep appearing on
   wrong-fit companies are the ones to exclude with `not_organization_naics_codes`.

Typical neighbours to exclude, by kind of target:

| Target | Neighbours that often sneak in |
|---|---|
| Distributors / wholesalers (NAICS 42) | retailers (44–45), manufacturers (31–33), repair shops (811) |
| Manufacturers (31–33) | distributors (42), engineering consultancies (5413) |
| Professional services (54) | staffing agencies (5613), training providers (6114) |
| Healthcare providers (62) | pharma distributors (4242), medical device makers (3391) |
| Construction (23) | building-material traders (4233), real-estate firms (531) |
| Logistics (48–49) | freight software vendors (5112/5132), customs brokers if not wanted (48851) |
| Hospitality (72) | event agencies (5619), food distributors (4244) |

Example sets: auto parts wholesale NAICS 423120 / SIC 5013 (exclude car dealers 441110, repair 811111);
industrial machinery wholesale 423830; pharmaceuticals wholesale 424210; building materials 4233;
food service distribution 4244; IT services 5415.

## 4. Who buys what (titles by offer)

| Offer | Economic buyer | Champion / evaluator |
|---|---|---|
| ERP / finance software | CEO, Owner, MD, CFO | Finance Director, Financial Controller, IT Director, Head of Operations/Supply Chain |
| CRM / sales tools | CEO, Owner | Sales Director, Head of Sales, Commercial Director |
| Marketing services / agencies | CEO, Owner | Marketing Director, Head of Marketing, Brand Manager |
| HR / payroll / recruitment | CEO, CFO | HR Director, Head of HR, Talent Acquisition Lead |
| Logistics / warehousing | CEO, COO | Supply Chain Director, Head of Operations, Logistics Manager |
| IT / cloud / cybersecurity | CEO, CTO, CIO | IT Director, Head of IT, IT Security Manager |
| Facilities / energy / equipment | CEO, COO, CFO | Facilities Manager, Operations Director, Plant Manager |
| Training / consulting | CEO, MD | HR Director, L&D Head, the relevant department head |

For an offer not listed: the economic buyer is whoever owns the budget it comes out of; the champion
is the head of the team that will use it daily.

## 5. Buying signals (any offer)

Work out the signals by asking: *what changes at a company right before it buys this?*

| Signal | Filter | How to set it for the offer |
|---|---|---|
| Already uses the client's product or a direct competitor (exclude) | `currently_using_any_of_technology_uids` (test search) or company keywords | uids of the product and its direct competitors |
| Uses a tool the offer replaces (favour) | same | uids of entry-level or legacy tools in that category |
| Hiring for the need | `q_organization_job_titles`, `organization_job_posted_at_range` (last 90 days) | the roles that would use or run the offer |
| Growing | `organization_headcount_growth_past_n_months` + `organization_headcount_growth_range` | e.g. ≥ 10% over 12 months |
| Size of the relevant team | `organization_department_or_subdepartment_counts` | the department that buys/uses it, e.g. `master_finance`, `master_sales`, `master_information_technology` |
| Multi-site complexity | `num_retail_locations` in results | offers that get harder with more branches |
| Funding | `latest_funding_date_range`, `latest_funding_amount_range` | offers bought after raising money |

Examples: ERP → hiring accountants/ERP roles, on QuickBooks/Tally/Sage, growing. CRM → hiring sales reps,
no CRM in tech stack. Cybersecurity → hiring IT security roles, recent funding, regulated sector.
Recruitment services → many open job postings. Marketing agency → hiring marketing roles, new product
launch keywords.

Technology uids use underscores for spaces and dots; if a uid returns nothing, try variants. Company
keywords returned by enrichment often name the systems in use.

## 6. Known quirks and fallbacks

The account is treated as a paid plan: use `revenue_range` and phone reveals directly. Fall back only if
Apollo refuses:
- **Plan-gated filter error** (e.g. "Cannot access advanced filters revenue_range…"): drop the filter,
  check the value after company enrichment, and tell the user the account's plan blocked it.
- **No mobile credits** → `phone_enrichment.status: "skipped"`, no number: don't poll; use the company
  main line and tell the user.
- **Missing headcount in search results**: `estimated_num_employees` is often blank in search results;
  the range filter still works, and exact numbers come from company enrichment or the `organization`
  block of a contact enrichment.
- **Search results are huge** (100 rows ≈ 100 KB): extract with
  `jq -r '.organizations[] | [.id,.name,.primary_domain,.estimated_num_employees,.organization_revenue_printed,.phone,(.naics_codes//[]|join(","))] | @tsv'`.
- **Location**: `organization_locations` is the company HQ; `person_locations` is where the person
  lives. Set both when contacts must be local.
- **Mis-linked people**: Apollo sometimes attaches people from a same-named company abroad. Check the
  person's country and current employment after enrichment.
- **Catch-all domains**: `email_domain_catchall: true` but `email_status: verified` — keep it, note it
  in Criteria Check.
- **Masked names in search results** (`last_name_obfuscated`): always enrich by Apollo `id`.
- **Group companies**: holding groups match through one division; include only if that division is
  clearly in the target industry, and say so.

## 7. Client history and deduplication

- A client's lists are the Apollo contact lists whose name starts with `<ClientName>_`. Match the
  client name exactly as the user gave it.
- Exclusion set = person ids, emails and LinkedIn URLs of contacts in those lists. Check new
  candidates against all three (a person can be saved twice under different emails).
- People saved for other clients (`is_saved_contact: true` in people search) are allowed. Reuse their
  saved data, don't re-enrich, and don't send them to `apollo_contacts_bulk_create` — it would
  overwrite their record. Add them to the new list by contact id.
- Within one run, never pick the same person twice (e.g. listed under two related companies).

## 8. Verification checklist (every final row)

- [ ] `email_status` = `verified`
- [ ] Current employment (`employment_history[].current: true`) is at this company
- [ ] Person's `country` = target country (if contacts must be local)
- [ ] Not in the client's exclusion set, not duplicated in this run
- [ ] Company HQ country = target
- [ ] Industry fits (keywords + codes), not an excluded business type
- [ ] Employees ≥ minimum
- [ ] Revenue ≥ minimum, or missing and the user chose "keep and flag"
- [ ] Founded year satisfies the minimum age, if one was set
- [ ] Company has exactly N final contacts
