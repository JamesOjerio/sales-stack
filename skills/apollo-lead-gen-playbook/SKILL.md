---
name: apollo-lead-gen-playbook
description: Run a lead generation campaign in Apollo.io for any client, industry and country. Asks a fixed set of intake questions (client name first), finds companies and decision-makers matching the ICP, enforces strict qualification (verified emails only, contacts in the target country, exact N contacts per company, headcount/revenue/age rules, buying signals tied to what the client sells, no lead the client already has), enriches them, saves them to a ClientName_Industry_JobTitle_Date list in Apollo and delivers a spreadsheet. Use this whenever the user asks to find leads, prospects, decision-makers, contacts or target companies in Apollo, build a prospect or lead list for a client, "find me X companies in Y with Z employees", or run a lead generation campaign, even if they don't say "skill" or "Apollo" explicitly.
---

# Apollo Lead Gen Playbook

Turn a client's ideal-customer description into a list of companies and decision-makers that pass every
criterion, with verified emails, saved to Apollo and delivered as a spreadsheet.

The user runs this for **many clients, in many industries and countries**. Nothing about a previous
campaign carries over: the industry, offer, exclusions, titles and buying signals all come from this
run's answers. The user cares most about **quality over quantity**: every row must hit every criterion.
A short list of perfect leads beats a long list with one wrong-country contact or one unverified email.
When in doubt, drop the lead and find a replacement rather than shipping it with a caveat.

Read `references/apollo-playbook.md` before the first Apollo call: it lists the exact filters, credit
costs, how to pick industry codes and buying signals for any industry, and the Apollo quirks to watch for.

## Step 1 — Ask the intake questions

Ask all of these in one message, numbered, before calling any credit-spending Apollo tool. If the
user already answered some in their request, list those answers back as pre-filled and ask only the rest.

1. What is the client's name?
2. How many leads/contacts do you need in total?
3. Do you have a specific requirement on how many contacts per company? (Example: 3 contacts per company.)
4. What are you selling?
5. What's your target industry?
6. Target company location?
7. What should be the job title of your ideal contact person?
8. Must contacts be based in the target country? (Default: yes.)
9. Which business types should be excluded? (Optional. If you don't say, I'll decide which to exclude.)
10. What is the minimum employee count? (Optional. If undecided, I'll pick mid-tier companies based on what Apollo returns.)
11. What is the company's minimum annual revenue? Should companies with no revenue figure in Apollo be kept and flagged, or dropped?
12. Should there be a minimum company age? (Default: none.)

Do not ask about credit budget. Apply the defaults in brackets when the user skips a question, and say
which defaults you applied.

Build the campaign name now, used for both the Apollo list and the spreadsheet:
`ClientName_Industry_JobTitle_YYYY-MM-DD` — client name from Q1, industry from Q5, today's date. The
job title is the single title that appears most often in the final list, so fill it in at Step 7.

## Step 2 — Check the account, load the client's history, announce the estimate

1. Call `apollo_users_api_profile` with `include_credit_usage: true` and `include_waterfall_capability: true`.
   Note remaining credits, mobile (direct-dial) credits, and whether waterfall is enabled.
2. **Load the client's existing leads** so this run never repeats one for the same client:
   - `apollo_labels_index` with `q_name: <client name>` and `label_modality: "contacts"`; keep the lists
     whose name starts with `<ClientName>_`.
   - `apollo_contacts_search` with those `contact_label_ids`, `per_page: 100`, paging to the end, and
     `fields: [{"contacts": ["id", "person_id", "name", "email", "linkedin_url", "organization_name"]}]`.
   - Keep the person ids, emails and LinkedIn URLs as this client's **exclusion set**. A first-time
     client has none; say so.
   People saved for *other* clients are allowed for this client, as long as they qualify.
3. Tell the user, in one short message: credits left, mobile credits available, how many leads the
   client already has, a rough estimate of the campaign spend (playbook formula), and the qualification
   rules you will apply. Apollo's tools require an explicit go-ahead before spending credits, so end with
   a single "Do you want to proceed?" using the cost wording Apollo's tool descriptions require. This is
   the only confirmation for the whole campaign: once the user says yes, run every remaining step
   without asking again, unless the spend would exceed the estimate you gave.

## Step 3 — Find candidate companies

Use `apollo_mixed_companies_search` (1 credit per page that returns results):
- `organization_locations`: the target location.
- `q_organization_keyword_tags`: 4–6 keyword variants of the target industry (trade term, everyday
  term, singular/plural, common synonyms). Add `organization_naics_codes` / `organization_sic_codes`
  when the industry has clear codes (see playbook) — codes are more precise than keywords.
- `organization_num_employees_ranges`: from the minimum headcount up. If the user was undecided, run
  the search without it first, look at the spread of company sizes, and pick the middle band; say what
  you chose.
- `revenue_range`: the minimum revenue. If the user chose to keep companies with no revenue figure, run
  a second search without `revenue_range` and mark those companies "revenue not listed".
- `organization_founded_year_range`: only if a minimum age was given.
- `per_page: 100`, and fetch further pages while the shortlist is thin.

Results are large: save them to a file and extract id, name, domain, phone, employees, revenue,
NAICS/SIC with `jq`.

Shortlist: keep companies whose name, domain and codes fit the industry; remove excluded business
types. If the user gave no exclusions, decide them yourself from what the search actually returned —
look for neighbours that matched the keywords but aren't the target (resellers vs. manufacturers,
retailers vs. distributors, service shops, unrelated sectors sharing a word) — and state them.

## Step 4 — Find decision-makers for free and pre-qualify companies

People search (`apollo_mixed_people_api_search`) costs no credits, so do all filtering here, before
enriching anyone. Search the shortlisted `organization_ids` with:
- `contact_email_status_v2: ["verified"]` — verified emails only.
- `person_locations`: the target country (when contacts must be local — the default). The company
  location filter only covers the HQ, so without this you get people abroad.
- `person_titles` for the requested titles, then a second pass with `person_seniorities`
  (`owner`, `founder`, `c_suite`, `partner`, then `vp`, `director`, `head`) to find more.
- If mobile credits exist, add `phone_number_statuses: ["valid_number"]` in a pass to see who has a phone.
- Don't set `prospected_by_current_team`: people saved for other clients are allowed.

Remove anyone in the client's exclusion set (match on person id, email or LinkedIn URL) and any duplicate
within this run. Then count qualified people per company. **A company qualifies only if it has at least
N qualified contacts** (N from Q3). Drop the rest now — this costs nothing.

Choosing the N contacts per company, in order:
1. Exact title matches from Q7.
2. Other owners, founders, C-suite.
3. Directors/heads whose function owns the buying decision for what the client sells (playbook's
   "who buys what" table). Skip functions unrelated to the offer.
Spread the picks across functions where possible (economic buyer + user champion).

## Step 5 — Rank by buying signals

Prioritize companies that show a signal tied to what the client sells (Q4). Work out the signals for
this offer with the playbook's buying-signal method, then check them:
- **Technology fit** — exclude companies already using the client's product or a direct competitor;
  favour those on tools the offer replaces.
- **Hiring** — job postings for roles that signal the need.
- **Growth** — headcount growth over 6–12 months.
- **Team size / funding / locations** — when relevant to the offer.

Pick companies with the strongest signals first until you reach the number needed
(total leads ÷ contacts per company). Record each company's signal; it goes in the spreadsheet.

**If fewer companies qualify than needed**, don't lower the bar. Tell the user how many qualified, then
recommend 2–4 related industries that also buy what the client sells, with a one-line reason each, and
ask which to add. Run Steps 3–5 again for the chosen ones.

## Step 6 — Enrich and verify

1. **Company check** — for qualifying companies whose headcount, revenue or founding year is unknown,
   run `apollo_organizations_bulk_enrich` (1 credit each, 10 per call). Drop companies that fail
   *before* paying for their contacts. Apply the user's answer on missing revenue.
2. **Contact enrichment** — people the search marks `is_saved_contact: true` are already in Apollo
   (saved for another client): use their saved email, phone and LinkedIn, no credits needed. Enrich
   the others with `apollo_people_bulk_match` by Apollo `id` (10 per call; follow the tool's current
   guidance for larger batches).
   - Mobile credits > 0: set `reveal_phone_number: true` and poll `apollo_webhook_result_show`. Use the
     contact's mobile or direct number as the primary phone; fall back to the company main line only
     for contacts where no number was found.
   - Mobile credits = 0: don't request a reveal; use the company main line.
3. **Verify every row** (playbook checklist): verified email; current employer is this company; country
   matches; company HQ, industry, headcount, revenue and age rules pass; not in the client's exclusion
   set; not duplicated in this run. Any failure → drop the contact. If a company falls below N, find a
   replacement at the same company (free search, then enrich); if none, drop the company and bring in
   the next-best company from Step 5.

## Step 7 — Save to Apollo, deliver, report

1. Finish the campaign name: `ClientName_Industry_JobTitle_YYYY-MM-DD`, using the job title that
   appears most often in the final list. If a list with that name already exists, add `_2`, `_3`, …
2. Save **only new people** with `apollo_contacts_bulk_create` (it overwrites matching records, so never
   send people who are already saved contacts). Then add every final contact — new and already-saved —
   to the list with `apollo_labels_add_entity_ids_to_label_names` (creates the list if needed). This
   keeps people saved for other clients in those clients' lists too.
3. Build the spreadsheet with `scripts/build_leads_xlsx.py` (input format in its docstring), named
   `<campaign name>.xlsx`, and send it to the user.
4. Re-check the balance with `apollo_users_api_profile` and report: companies and contacts delivered,
   credits used this run, credits left, the Apollo list name and link, and anything dropped and why.

## Rules that always apply

- Verified emails only. No unverified, guessed or pattern-built addresses.
- No lead twice for the same client: exclude everyone already in that client's lists, and dedupe within
  the run. The same person may appear for different clients if they qualify for each.
- Never invent data. Phones and emails come only from Apollo responses. Unknown revenue is shown as
  "Not listed in Apollo", never estimated.
- Exactly N contacts per company when N was given; companies with fewer are dropped, not padded.
- Every final row must pass every criterion; the "Criteria Check" column says so explicitly.
- Nothing industry-specific is assumed from earlier campaigns.
