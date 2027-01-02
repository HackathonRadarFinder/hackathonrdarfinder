# India hackathon discovery — 2027-01-02

Observed: 2027-01-02 08:39:52 IST  
Scope: newly surfaced official college/university hackathon pages; this does not assert that every event was announced today.

## Candidate 1 — Genisys, E-Summit '27

- Host: Malaviya National Institute of Technology Jaipur; organizer: Entrepreneurship Cell, MNIT Jaipur.
- Official event URL: https://esummit.ecellmnit.org.in/events/esummit27-genisys
- Event: 16 January 2027; 24-hour offline grand finale spans 16–17 January 2027 at VLTC, MNIT Jaipur. Official page also says event time 16 January 2027, 08:00.
- Registration deadline: not stated.
- Registration status: official page says registrations open.
- Team size: 2–5. Online qualification is free; ₹499/team payable only after qualification for the offline finale.
- Evidence: official event page https://esummit.ecellmnit.org.in/events/esummit27-genisys and E-Summit events index https://esummit.ecellmnit.org.in/events.
- Directory match: no exact MNIT Jaipur record returned by targeted exact-name query.
- Pending reason: production source registry has zero approved sources; no source reuse permission reference/review/expiry is recorded. Do not publish.

## Candidate 2 — TechFiesta'27 (International Hackathon)

- Host: Pune Institute of Computer Technology (PICT), Pune.
- Official event URL: https://techfiesta.pict.edu/
- Event: online evaluation 2–17 January 2027; results 20 January; offline finale at PICT, Pune on 20–21 February 2027 (the guidelines describe finale dates as tentative).
- Registration deadline: 23 December 2026 (extended deadline for team nomination and idea submission).
- Registration status: closed; official registration page and FAQ both say registrations are closed.
- Team size: up to 6. Fee: ₹600 for teams of 1–5; ₹700 for teams of 6.
- Evidence: official event page https://techfiesta.pict.edu/; guidelines https://techfiesta.pict.edu/guidelines; registration https://techfiesta.pict.edu/registration; FAQ https://techfiesta.pict.edu/faqs.
- Directory match: institution row id 21328, AISHE:C-42072, “Pune Institute of Computer Technology, Dhankawadi, Pune”, Maharashtra. Directory website is null and permission_status is awaiting_permission; this is a name/location match only, not website verification or source approval.
- Pending reason: source reuse permission is not recorded; event finale date is explicitly tentative. If later approved, registration must remain closed.

## Candidate 3 — Webathon 3.0

- Host: Anjuman-I-Islam's M.H. Saboo Siddik College of Engineering, Byculla, Mumbai; organizer: ACM–MHSSCOE Student Chapter.
- Official event URL: https://webathon.mhsscoe.acm.org/
- Event: Round 1 online idea presentation on 2 January 2027; shortlisting on 5 January; offline grand finale at MHSSCOE on 21 January 2027, 09:00.
- Registration deadline: 22 December 2026, 11:59 AM IST (extended deadline).
- Registration status: closed.
- Team size: exactly 4; undergraduate and diploma students; cross-college teams allowed. Fee: ₹400 + applicable taxes/team.
- Evidence: official event page https://webathon.mhsscoe.acm.org/ and rules/timeline https://webathon.mhsscoe.acm.org/ (official page states the registration close, Round 1 date and finale details).
- Directory match: institution row id 15939, AISHE:C-33770, Anjuman-I-Islam's M.H. Saboo Siddik College of Engineering, Maharashtra. Directory website is null and permission_status is awaiting_permission; name/location match only.
- Pending reason: source reuse permission is not recorded. The 2 January milestone is for already registered teams; do not present registration as open.

## Candidate 4 — RAGNA-THON (VBT 2027 hackathon arena)

- Host: Avantika University, Ujjain, Madhya Pradesh.
- Official event URL: https://vbt.avantikauniversity.edu.in/initiative
- Event: 8 January 2027. Official itinerary lists briefing 10:15–10:30, problem release 10:30–11:00, kickoff 11:00, and final evaluation ending 20:00.
- Registration deadline: not stated.
- Registration status: official VBT FAQ says registrations are open across all five arenas.
- Team size: 1–4; hybrid mode; fee ₹1,000 (official initiative page).
- Evidence: official initiative https://vbt.avantikauniversity.edu.in/initiative; itinerary https://vbt.avantikauniversity.edu.in/itinerary.
- Directory match: no exact Avantika University record returned by targeted exact-name query.
- Pending reason: source reuse permission is not recorded; directory match not verified. Do not infer an institution identifier.

## Additional lead not counted as a candidate

- OBSCURA_27, attributed to The Astro Club, Bhilai Institute of Technology Durg; Unstop listing states 28–29 January 2027 and 24-hour offline format. Public listing: https://api.unstop.com/hackathons/obscura-27-the-astro-club-1894840.
- Directory match: row id 5628, AISHE:C-16658, Bhilai Institute of Technology Durg, Chhattisgarh; website null and permission_status awaiting_permission.
- Excluded from candidate count pending a first-party BIT Durg/organizer announcement and source authorization. Do not treat the directory name match as event-host verification.

## Production comparison and governance

Read-only production Supabase project: hackathon-radar-db (dqgvtocesyqlvuvzhyif), status ACTIVE_HEALTHY.

Counts at observation:
- public.hackathons: 9
- public.institutions: 54,522
- public.discovery_sources: 0
- public.discovery_announcements: 0
- public.discovery_events: 0
- public.audit_logs: 1

The current nine hackathon rows were inspected. None matches Genisys, TechFiesta'27, Webathon 3.0 or RAGNA-THON by title or official URL. Exact duplicate count among these four: 0. No production writes were made.

The repository operating policy at docs/operations/INDIA-DISCOVERY.md requires actual source permission basis/reference, reviewed_at/expires_at, terms_permit=true, enabled=true and policy checks. Public accessibility is not permission. The production discovery source registry is empty. No policy flags were changed, no institution associations were written, and no event was published.

## Deployment inspection

Render service records:
- Backend service hackathonrdarfinder (srv-dbik82mtlv9c73avbprg), branch develop, not suspended, health path /ready, updated 25 November 2026.
- Frontend service hackathon-radar-frontend (srv-dbouejjncjis73a1ks6g), branch feat/render-full-frontend-20261109, not suspended, no health path, updated 25 November 2026.

Public HTTP requests to https://hackathonrdarfinder.onrender.com/ready and https://hackathon-radar-frontend-vgx1.onrender.com/ were inaccessible to the web checker. Public HTTP health is therefore unconfirmed; Render's not-suspended state is not proof of application health.

## Outcome

- New surfaced candidates: 4
- Additional unverified lead: 1
- Exact production duplicates: 0
- Published: 0
- Pending: 4
- Production writes: 0
- Pending blockers: zero authorized source policies; missing permission evidence; directory identity/website verification for some hosts; TechFiesta finale marked tentative.
