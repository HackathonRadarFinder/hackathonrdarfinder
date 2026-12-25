# India hackathon discovery review — 25 December 2026

**Observed:** 2026-12-25 08:38:47 IST (Asia/Kolkata)  
**Scope:** India college/university hackathons; public official organizer/institution pages and corroborating public listings.  
**Disposition:** Review-only. No production event, source-policy, institution, or permission record was changed.

## Production comparison

Read-only inspection of Supabase project `hackathon-radar-db`:

- `hackathons`: 9
- `institutions`: 54,522
- `sources`: 0
- `discovery_sources`: 0
- `discovery_announcements`: 0
- `discovery_events`: 0
- `audit_logs`: 1

The production event table returned no title/URL matches for the candidates below (and no match for SCETATHON 2.0). The query is a title/URL candidate comparison, not a fuzzy identity certification. Existing event rows have null registration deadlines (9/9).

The institution directory contains name/location matches for:
- Nitte Meenakshi Institute of Technology, Bengaluru — AISHE:C-1352
- Kuppam Engineering College, Chittoor — AISHE:C-26974
- CHRIST COLLEGE OF ENGINEERING, Thrissur — AISHE:C-61341
- SARVAJANIK COLLEGE OF ENGG. & TECH., SURAT — AISHE:C-57
- SKN SINHGAD COLLEGE OF ENGINEERING, Korti/Pandharpur — AISHE:C-15745 (not a candidate in this report)

These records currently have `permission_status=awaiting_permission`, `website=null`, and `website_verified_at=null`. The name/location match is not an approved source association and must not be written to an event. No verified directory match was established for JSPM's RSCOE or Manipal University Jaipur.

## Candidate findings

### 1. India AI Fest 2027 — AI Hackathon and AI Robothon
- **Organizer:** Internet and Mobile Association of India (IAMAI)
- **College partner:** Nitte Meenakshi Institute of Technology (NMIT), Bengaluru
- **Official event URL:** https://nitte.edu.in/nmit/india-ai-festival/
- **Dates:** India AI Fest 15–18 February 2027; competition finals at NMIT campus on 15 February 2027; awards 17 February 2027.
- **Registration:** Official page says registration opened 18 December and closes 31 December 2026; advertised open at observation time.
- **Other dated milestones:** Preliminary system design due 7 January 2027; readiness video due 26 January; in-person semi-final 4–5 February.
- **Evidence:** Official event page identifies IAMAI as organizer and NMIT as hackathon partner; it separately describes the AI Hackathon and AI Robothon. The event page gives eligibility, dates and deadlines.
- **Directory:** NMIT name/location record found (AISHE:C-1352); website verification and reuse permission are absent.
- **Pending:** No approved factual-listing source policy exists; source is not registered in production. Do not treat the college partner as the event organizer.

### 2. NEXITH '26 — 24-Hour Hackathon
- **Host:** Kuppam Engineering College; Department of Computer Science & Engineering.
- **Official event URL:** https://nexith26-kec.netlify.app/
- **Dates:** 29–30 December 2026.
- **Registration deadline:** 25 December 2026; exact cutoff time is not stated on the official page.
- **Registration:** The official page advertises registration closing today and displays a registration link; form submission was not tested. Registration is advertised free; ₹500/team applies only to shortlisted teams.
- **Other details:** 2–4 members; screening 26 December; shortlist announced 26 December night.
- **Evidence:** Official event page; corroborating IEEE vTools event page https://events.vtools.ieee.org/m/604420.
- **Directory:** Kuppam Engineering College record found (AISHE:C-26974), with no verified website and permission awaiting.
- **Discrepancy:** IEEE vTools labels Kuppam as Tamil Nadu; the official event site identifies Kuppam, Andhra Pradesh. Use the official organizer location only after human reconciliation; retain the discrepancy in review.
- **Pending:** No registered/authorized source policy; location conflict in corroborating listing; cutoff time unknown.

### 3. BeachHack Season 8 (BeachHack S08)
- **Host institution:** Christ College of Engineering (Autonomous), Irinjalakuda.
- **Organizer:** CODe club, Department of Computer Science and Engineering.
- **Official event URL:** https://www.beachhack.in/
- **Dates:** 5–7 February 2027; 36-hour build at Nidhi Cottage, Chavakkad beach, Thrissur, Kerala.
- **Registration deadline:** 8 January 2027, 11:59 PM (official site FAQ and timeline).
- **Registration:** BeachHack Open applications advertised open; free; teams of exactly four. This is the nationwide open track. HackForChrist is a separate campus-only track and has already closed.
- **Evidence:** Official organizer site states host club, eligibility, venue, event dates, deadline and fees; it links to Unstop registration.
- **Directory:** Christ College of Engineering record found (AISHE:C-61341), but directory website verification and reuse permission are absent.
- **Pending:** No approved source policy/registry entry. Keep BeachHack Open distinct from the closed HackForChrist campus track.

### 4. Eureka — Technotsav 2026
- **Host institution:** JSPM's Rajarshi Shahu College of Engineering (RSCOE), Tathawade, Pune.
- **Organizers shown on registration page:** EV Club RSCOE, Department of Electrical Engineering; Rotaract Club of RSCOE.
- **Official registration/event URL:** https://technotsav.rynartech.com/register/hackathon
- **Dates:** Round 1 Ideathon 28 December 2026; Round 2 Hackathon 29 December 2026 (09:00–15:00); listed event umbrella ION: The Last Charge, 28–30 December 2026.
- **Registration deadline:** 25 December 2026, 23:59 IST.
- **Registration:** Page advertises deadline today; ₹300/team; 1–4 members. Form submission not tested.
- **Evidence:** Registration page identifies Eureka, the two rounds, deadline, fee, organizers and host institution.
- **Directory:** No verified exact institution match was established in the directory query. A similarly named Rajarshi Shahu College of Engineering record is not sufficient to assert identity.
- **Pending:** Host/source authorization not verified on an official institution domain; no registered source policy; event name is a sub-event within Technotsav and must retain that context.

### 5. OrbitX — Premier Hackathon by Cosmos: The Science Club
- **Host/listing attribution:** Manipal University Jaipur, as attributed by the Unstop listing; organizer named as Cosmos: The Science Club.
- **Official event URL:** No official university event page located. Public listing: https://api.unstop.com/hackathons/orbitx-premier-hackathon-by-cosmos-the-science-club-manipal-university-mu-jaipur-1801235
- **Dates:** Round 1 25 December 2026, 12:00 PM to 5 January 2027, 12:00 PM; overnight hackathon phase 13–14 January; presentations 14–15 January 2027.
- **Registration deadline:** 5 January 2027, 12:00 AM IST per listing's deadline field; the round-1 submission window ends 5 January at 12:00 PM, so distinguish these fields rather than conflating them.
- **Registration:** Listing says register; round 1 begins at 12:00 PM on 25 December.
- **Evidence:** Unstop listing attributes it to Manipal University Jaipur and gives the round schedule, team size and deadline.
- **Directory:** No verified institution match returned.
- **Pending:** No official host page corroboration; listing URL slug says COSMOTHON while displayed event title says OrbitX; listing deadline and round-1 cutoff differ by 12 hours. Do not publish until reconciled.

## Existing backlog rechecked

### SCETATHON 2.0
- **Host:** Sarvajanik College of Engineering & Technology (SCET), constituent institute of Sarvajanik University, Surat.
- **Official event URL:** https://www.scetathon.com/
- **Institutional announcement:** https://www.scet.ac.in/news/college-news/24-hour-offline-hackathon/
- **Registration deadline:** 26 December 2026.
- **Finale:** 29–30 January 2027.
- **Status:** Official timeline advertises registration open on 25 December; registration free; ₹750/team only for finalist teams after Round 2.
- **Directory:** Exact institution name/location record found (AISHE:C-57); website verification and permission are absent.
- **Production:** No matching production title/URL found.
- **Pending:** Source policy/permission is not registered. High urgency due to deadline tomorrow.

### OpenVerse '26 — excluded from college/university candidate queue
Unstop shows registration closed after the 24 December 2026 deadline. It is described as a CampusCode national online hackathon, not as a college/university-hosted event. It is therefore not included as a qualifying college-hosted candidate.

## Source policy and publication gate

The repository's India discovery operating guide explicitly requires actual permission basis/reference, reviewer, review/expiry timestamps, terms permission, enabled policy and source registration before collection. It also says directory presence, public accessibility and robots allowance do not themselves establish reuse permission.

Production currently has zero rows in both `sources` and `discovery_sources`. No source permission was inferred or modified. The candidates above were discovered through public search and official organizer/institution pages; this review does not authorize recurring crawling or portal publication.

**No event was inserted, no source or institution permission flag was changed, no prior edition was overwritten, and no participant personal data was collected.** No directory association was written. All candidates remain review-only until an authorized source policy and the application's reviewed, audited publication path are available.

## Runtime / health

- Supabase project: `hackathon-radar-db`, status `ACTIVE_HEALTHY`; SQL read-only queries succeeded.
- Render backend service: latest deployment reports `live` for commit `118d4c4fcc9ad22e87718435d063b882ccef7fd5`; service health endpoint `/ready` could not be fetched by the public web checker, so API readiness is unconfirmed.
- Render frontend service: latest deployment reports `live`; public root could not be fetched by the public web checker, so frontend availability is unconfirmed.
- Existing production events: 9.
- New publications: 0.
- Candidate title/URL matches in production: 0.
- Pending candidates in this review: 5 new leads plus 1 urgent existing backlog item (SCETATHON 2.0); OrbitX is the most uncertain.
- Production writes this run: 0.

## Review actions
1. Obtain and record explicit permission for each official source, with current terms/robots basis and expiry; do not bulk-enable sources.
2. Verify directory website URLs and institution identity with evidence before associating.
3. Reconcile the NEXITH location discrepancy and OrbitX title/deadline discrepancy.
4. Use the protected announcement review endpoint only after real source registration and reviewer approval; retain attributable URL, date precision and audit history.
5. Recheck the 26 December SCETATHON registration deadline before any later publication.
