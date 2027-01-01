# India hackathon discovery — 2027-01-01

Observed at: 2027-01-01T08:47:44+05:30 (Asia/Kolkata)
Scope: newly surfaced college/university hackathon opportunities; this report does not claim every event was first announced today.

## Publication gate

No candidates were published. The current repository policy in `docs/operations/INDIA-DISCOVERY.md` requires a registered, enabled, permission-backed source with actual permission basis/reference, reviewed/expiry timestamps, terms permission and applicable robots checks. The production `sources` and `discovery_sources` tables each currently contain 0 rows. Public visibility and organizer attribution do not substitute for source permission.

Production read-only inventory: 9 hackathons, 54,522 institutions, 9 organizations, 0 sources, 0 discovery sources, 0 discovery announcements, 0 discovery events, 1 audit log. No database writes were made.

## Candidates

### 1. CODE RED 5.0 — Hackathon
- Host: Vivekananda Global University (VGU), Jaipur; presented by ACIC–VGU Foundation.
- Official event page: https://www.blog.vgu.ac.in/code-red-5-0-hackathon-2027
- Institutional calendar corroboration: https://vgu.ac.in/campus-life/events
- Dates: 24–25 January 2027; VGU calendar independently lists 24–25 January.
- Registration deadline: 13 January 2027, 11:59 PM (as stated by VGU blog).
- Registration: advertised open through 13 January; no live checkout was attempted.
- Hackathon-specific team size: 2–4; 24-hour challenge; ₹1,000/team advertised, with additional finalist-stage fee described by organizer.
- Evidence: VGU blog and VGU official events calendar. The blog describes three separate tracks; only the Hackathon track is a candidate.
- Directory match: no exact VGU institution record returned in the targeted directory query.
- Pending: source reuse permission/reference and directory verification.

### 2. Hack For Tomorrow 2026
- Host: Government Model Engineering College, Kochi; flagship hackathon of Excel 2026.
- Official organizer page: https://hft.excelmec.org/
- Event listing: https://hft2026.devfolio.co/
- Dates: 2–3 January 2027; 24-hour offline event at MEC, Thrikkakara, Kochi.
- Registration deadline: 5 December 2026.
- Registration: closed.
- Team size: 2–4; free registration.
- Evidence: official Excel/MEC organizer page gives the deadline, venue, dates and explains that registration does not guarantee a finalist place; shortlisted teams attend the campus hackathon.
- Directory match: no exact Government Model Engineering College record returned.
- Pending: source permission/reference. Do not show registration as open.

### 3. UEC BuildFest Hackathon 2027
- Host/organizer: Ujjain Engineering College (UEC), GDG on Campus–UEC.
- Official event page: https://uec-buildfest.devfolio.co/
- Dates: online screening 15 December 2026–3 January 2027; shortlist 10 January 2027; on-campus 24-hour finale 16–17 January 2027.
- Registration: Devfolio page displays Apply Now; exact cutoff is ambiguous. Page header gives a broad run window through 15 January, while the detailed screening phase ends 3 January.
- Team size: 2–4; undergraduate/postgraduate students; free.
- Evidence: event page lines 48–70 and repeated schedule lines 91–112.
- Directory match: name/location match to AISHE:C-36192, Ujjain Engineering College, Sanwer Road, Ujjain (directory ID 17652). Stored directory name has a leading quote artifact; website is null and permission is awaiting_permission. This is a name/location match only, not website verification or publication approval.
- Pending: resolve registration cutoff, source permission/reference and institution website evidence.

### 4. TecHacks 5.0
- Organizer: TecHacks community; venue partner: Chitkara University, Rajpura, Punjab.
- Official event page: https://techacks05.devfolio.co/
- Organizer site: https://techacks.tech/
- Dates: 15–16 January 2027; 24-hour in-person event at Chitkara University.
- Registration deadline: 10 January 2027.
- Registration: advertised open until deadline; free.
- Team size: 2–4; 18+.
- Evidence: Devfolio event page identifies the venue, dates, registration close and MLH member-event status.
- Directory match: no exact Chitkara University record returned in targeted query.
- Pending: source permission/reference and confirmation of host/venue relationship from institution.

### 5. HackJNU 5.0
- Host: School of Engineering, Jawaharlal Nehru University, New Delhi (as stated on event page).
- Official event page: https://hackjnu5.devfolio.co/
- Dates: 29–30 January 2027; 30+ hours, on-site.
- Registration deadline: not stated on the inspected page.
- Registration: Apply Now displayed; availability not independently confirmed.
- Team size: 2–4; undergraduate students; free.
- Evidence: Devfolio page identifies it as the fifth edition of the School of Engineering, JNU flagship hackathon and gives dates, eligibility and format.
- Directory match: no exact JNU institution record returned in targeted query.
- Pending: independent JNU announcement, exact deadline and source permission/reference.

### 6. Makeathon 9.0
- Host/organizer: Microsoft Learn Student Chapter, Thapar Institute of Engineering and Technology, Patiala.
- Official organizer page: https://makeathon9.mlsctiet.com/
- Event application page: https://makeathon-9.devfolio.co/overview
- Dates: 30–31 January 2027; 24-hour in-person hackathon at Thapar Institute.
- Registration deadline: not stated on inspected official pages.
- Registration: Devfolio displays Apply Now; official organizer page describes free team registration.
- Team size: 2–4; undergraduate students.
- Evidence: organizer site gives dates, host, format, prize breakdown, free entry and application steps; Devfolio page identifies the Microsoft Learn Student Chapter flagship hackathon.
- Directory match: no exact Thapar Institute record returned in targeted query.
- Pending: source permission/reference and exact deadline.

## Classification-only lead

### VISAI 2027 — 17th International Project Competition & Exhibition
- Host: Vel Tech, Chennai.
- Official page: https://veltech.edu.in/visai2027/
- The official page describes an industry hackathon with 103 problem statements from 16 industries, alongside an SDG project competition.
- Payment deadline extended to 20 January 2027.
- No overall event/finale date was established from the inspected official page; do not infer one from the payment deadline.
- Not counted as a standalone hackathon candidate until the organizer confirms the event dates and the precise distinction between project competition and hackathon participation.
- Directory: no exact Vel Tech university record; similarly named engineering colleges in the directory are not assumed to be the same institution.
- Pending: date/format clarification and source permission/reference.

## Existing production comparison

The current 9-row `public.hackathons` inventory was queried directly. It contains BPUT Hackathon 2026, Lokmanya TechFest 2027, KU Hackathon 2027, SSETC Hackathon 2026, RSET Faculty AI Hackathon 2026, ATLAS Hackathon 2026, MFSS SUSTAIN-AI 2026, IIT Madras Winter School on Decentralised Trust 2026, and HackWithAditya 2026.

No exact title or official event URL match was found for the six candidates above. Duplicate count for this candidate set: 0. Existing rows were not altered.

## Infrastructure snapshot

- Supabase project `hackathon-radar-db` (`dqgvtocesyqlvuvzhyif`): ACTIVE_HEALTHY.
- Render backend service `hackathonrdarfinder`: not suspended; configured health path `/ready`; auto-deploy off; branch `develop`; service updated 25 November 2026.
- Render frontend service `hackathon-radar-frontend`: not suspended; no health-check path; auto-deploy off; branch `feat/render-full-frontend-20261109`; updated 25 November 2026.
- Public HTTP checks for https://hackathonrdarfinder.onrender.com/ready and https://hackathon-radar-frontend-vgx1.onrender.com/ were inaccessible through the web checker. HTTP application health is therefore unconfirmed.
- Repository README states that the release report's persistent local app was at 127.0.0.1 and explicitly distinguishes local readiness from public deployment. Do not claim Render's service state proves public portal health.

## Outcome

- Newly surfaced hackathon candidates: 6.
- Classification-only lead: 1.
- Exact duplicates in production: 0.
- New publications: 0.
- Pending: all 6 candidates; blockers are source authorization/terms references, plus event-specific identity/date/deadline uncertainties above.
- Production writes: 0.
- No source permission flags, institution records, prior editions or participant data were changed or added.
