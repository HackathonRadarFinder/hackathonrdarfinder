# India college hackathon discovery — 26 December 2026

Observed: 2026-12-26 08:38 IST. Review-only; no production writes or source-permission changes.

## Freshly verified candidates

### PeakHacks
- Host/organizer: National Institute of Technology Hamirpur; Google Developer Groups on Campus, NIT Hamirpur.
- Official URL: https://gdg.nith.ac.in/peakhacks/
- Dates: 16–17 January 2027; 24-hour hackathon at New Lecture Hall, NIT Hamirpur.
- Registration: official application link displayed; no registration closing date stated on the reviewed page. Form submission not tested.
- Evidence: official organizer page states the event, organizer, venue, schedule, tracks, team size 2–4 and free entry.
- Directory match: no NIT Hamirpur record returned by the targeted institution lookup.
- Status: pending source authorization, deadline (if any), and institutional directory identity.

### LOOP 2.0 — National Level Hackathon
- Host: Bharati Vidyapeeth College of Engineering, Navi Mumbai.
- Official URL: https://www.loophackathon.online/
- Registration: 14 Dec 2026–15 Jan 2027; free initial registration. Unstop states this clearly.
- Event: official website states 24 hours and grand finale 11–12 March (year not explicit on that page); Unstop page presents an on-campus finale but the date needs confirmation against the organizer page.
- Evidence: organizer website identifies host and event; Unstop lists exact registration dates, but its event schedule has a material date/year mismatch against the organizer page.
- Directory match: likely institution-name match AISHE:C-33566 (Bharati Vidyapeeths College of Engineering, Sector 7, CBD Belapur, Navi Mumbai); website verification and permission are absent.
- Status: pending finale-date/year reconciliation, source authorization, and institution verification.

### HACKMoR 2027
- Host attributed by organizer listing: Manav Rachna University, Faridabad.
- Official event URL: no institutional event URL independently established; public listing: https://api.unstop.com/hackathons/hackmor-2027-manav-rachna-university-faridabad-1851375
- Dates: 28–29 January 2027; 36 hours.
- Registration deadline: 6 January 2027 (listing also shows 7 Jan 00:00 IST; timezone/cutoff discrepancy).
- Registration: listing says open.
- Evidence: Unstop listing names host, dates, team size, mode, fees and deadline; it also disclaims responsibility for organizer content. Institutional corroboration is missing.
- Directory match: no exact Manav Rachna University match returned by targeted query.
- Status: pending official institutional corroboration, exact deadline, source authorization and directory match.

## Existing candidates and status changes

### India AI Fest 2027 — IAMAI, with NMIT as hackathon partner
- Official URL: https://nitte.edu.in/nmit/india-ai-festival/
- Organizer states two distinct competitions: AI Hackathon (teams 2–5) and AI Robothon (teams 3–6); both registration 18–31 Dec 2026. Finals 15 Feb 2027 at NMIT; awards on 17 Feb at The Lalit Ashok, Bengaluru. AI Robothon semi-final 4–5 Feb. Do not conflate the two competition formats.
- Directory: NMIT AISHE:C-1352 exists, but website is null, website_verified_at null and permission_status awaiting_permission.
- Previously discovered; this is a factual clarification, not a new event.
- Status: pending source authorization and permission-backed institution verification.

### SCETATHON 2.0
- Host: Sarvajanik College of Engineering & Technology, Surat.
- Official URL: https://www.scetathon.com/timeline
- Registration closes 26 Dec 2026 (today; page does not specify a clock time). Event 29–30 Jan 2027; team 3–5; free registration, ₹750/team only for finalists after Round 2.
- Institutional announcement: https://scet.ac.in/news/student-news/scetathon-20/
- Directory candidate: AISHE:C-57, exact institutional name; website and permission fields are unverified/awaiting_permission.
- Previously discovered; deadline-day recheck only.
- Status: registration deadline is today; do not claim still open beyond the published date. Pending source authorization and institution permission.

### NEXITH '26
- Host: Kuppam Engineering College, Department of CSE.
- Official URL: https://nexith26-kec.netlify.app/
- Event 29–30 Dec 2026; published registration deadline 25 Dec 2026. As observed 26 Dec 08:38 IST, initial registration deadline has passed; label closed unless organizer posts a verified extension.
- Directory candidate AISHE:C-26974; website null and permission awaiting_permission.
- Not eligible as a new open-registration publication.

### Deadline checks
- DeFy'27: official listing says deadline 24 Dec 2026 11:59 PM IST; closed as of this observation.
- MIT India Hackathon Indore: official registration window 25 Nov–25 Dec 2026; closed as of this observation. https://www.mitindia.com/events2027/indore/hackathon/
- HackCrypt 2.0: previously advertised deadline 25 Dec; no verified extension found in this run.
- Lokmanya TechFest 2027: organizer says registration 1–14 Jan 2027; not yet open. https://www.lokmanya.ac.in/techfest

## Production comparison (read-only)
- Supabase project: hackathon-radar-db; status ACTIVE_HEALTHY.
- Production hackathons: 9.
- Institution directory: 54,522.
- sources: 0; discovery_sources: 0; discovery_announcements: 0; audit_logs: 1.
- Exact candidate title matches in production: 0 (for PeakHacks, LOOP 2.0, HACKMoR, India AI Fest, SCETATHON 2.0, NEXITH '26).
- Production writes: 0; newly published: 0.
- Directory: NMIT AISHE:C-1352 and Bharati Vidyapeeth College of Engineering Navi Mumbai AISHE:C-33566 matched by name; both website_verified_at null and permission_status awaiting_permission. Kuppam AISHE:C-26974 and SCET AISHE:C-57 also exist but are awaiting permission. No NIT Hamirpur or Manav Rachna University exact match returned.

## Deployment / health
- Render backend service and frontend service are not suspended; latest listed deployments are live, backend commit 118d4c4.
- Public GET checks of https://hackathonrdarfinder.onrender.com/ready and https://hackathon-radar-frontend-vgx1.onrender.com/ were inaccessible through the web checker; HTTP health is therefore unconfirmed, not declared offline.
- Frontend Render service has no configured healthCheckPath.
- Production deploys are manual/autoDeploy off; no deploy triggered.

## Publication decision
No candidate satisfies every gate. The production sources and discovery_sources tables are empty; there is no recorded permission policy/current approval reference. Institution website verification and permissions are absent. LOOP 2.0 has conflicting finale timing; HACKMoR lacks institutional corroboration; PeakHacks lacks a stated closing date. Do not change source flags, create source records, associate institutions, or publish. This report is review-only.