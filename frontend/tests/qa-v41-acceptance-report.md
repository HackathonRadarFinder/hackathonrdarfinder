# QA Acceptance Report — v4.1 Desktop/Mobile UI Audit

**Date:** 2026-12-08  
**Branch:** `qa/desktop-mobile-acceptance`  
**Baseline:** `origin/develop` at `d430321`  
**Scope:** Jobs/Internships, Investors, Universities/AISHE, responsive UI and accessibility

## 1. Summary

Automated backend and frontend checks completed successfully. The existing browser acceptance suite passed its tested routes and accessibility scans.

This report also records two frontend coverage findings:
- The Universities page contains a state-dependent District dropdown in the latest develop code.
- Investor backend APIs and tests exist, but no investor directory or investor profile UI integration was found in the inspected frontend source.

Jobs/Internships, Investors and Universities have not yet been covered by the existing browser acceptance suite. Their full desktop/mobile and WCAG acceptance is therefore not claimed as complete.

## 2. Backend verification

### BAC-05 — College directory district filters

**Command:** `python -m pytest tests/test_college_directory.py -v`

**Result:** 2 passed.

The tests exercise `/colleges` and `/institutions`, including state and district filtering, university/type/country filters, external IDs and linked hackathon behavior.

Tests use temporary SQLite data and synthetic fixtures; no production database or real user data was used.

**Warning:** Starlette reports a deprecation warning about using `httpx` with `starlette.testclient`.

### Investor API and v4.1 tests

**Command:** `python -m pytest tests/test_investors.py tests/test_investors_v41.py tests/test_api_v1_router.py -v`

**Result:** 24 passed, 1 skipped, 0 failed.

Verified areas include:
- Investor detail and linked portfolio data.
- Portfolio filtering.
- Rejection of unsourced investment amounts.
- Investor/startup deduplication and preservation of unknown values (SQLite).
- Safe retry after transient collector failure.
- Investor API registration and versioned route compatibility.

The PostgreSQL-specific investor deduplication test was skipped. Three deprecation warnings were reported.

## 3. Frontend automated verification

| Check | Result |
|---|---|
| `npm test` | 33 passed, 1 skipped, 0 failed |
| `npm run build` | Passed |
| `npm run lint` | 0 errors, 1 warning |
| `npm run test:browser` | 30 checks passed |

The skipped frontend test is the disposable-backend integration test.

The lint warning is `react(set-state-in-effect)` in `src/components/ReportIssueModal.jsx:22`. It was not changed because this QA task is restricted to test and acceptance verification.

## 4. Browser and accessibility evidence

The browser acceptance suite tested:
- Routes: `/explore`, `/login`, `/register`, `/predictions`.
- Viewports: 320px, 390px, 768px and 1440px.
- Responsive layout and horizontal overflow.
- Keyboard navigation and menu behavior.
- Form validation and accessible error announcements.
- Reduced-motion behavior and other acceptance checks.

**Result:** 30 checks passed; 22 Axe scans reported no violations for the tested pages.

Evidence was generated under `.test-support/browser-evidence`, including responsive screenshots and `acceptance.json`. The recorded run used a temporary SQLite fixture.

**Coverage limitation:** These browser results do not establish responsive or accessibility acceptance for Jobs, Internships, Investors or Universities/AISHE.

## 5. Feature inspection and findings

### Jobs and Internships

The `JobsPortal` source was inspected. It fetches jobs and internships, provides filters and pagination, and includes fallbacks for unavailable compensation, source and date fields.

The component contains a 14-day freshness display.

**Not yet verified:** Jobs/Internships-specific browser behavior, the 14-day visibility rule against backend responses, and WCAG 2.2 AA behavior at the required viewport sizes.

### Investors

Backend investor endpoints and automated tests are present and passed as recorded above.

The inspected frontend source contains saved-investor and investor-preference sections, but no investor directory or investor profile UI integration was found.

**Finding:** Investor discovery/profile frontend integration is not present in the inspected frontend source. This is a frontend acceptance gap to raise with the team; no production feature code was added in this QA task.

### Universities and AISHE

The latest `origin/develop` source contains a District dropdown on the Universities page. It is populated from district facets and is disabled until a state is selected or while facets are loading/erroring.

The BAC-05 district API tests passed.

**Finding:** The District dropdown is present in the latest pulled develop code; it should not be reported as missing.

**Not yet verified:** Full Universities page browser acceptance, cascading filter behavior in a live browser, and WCAG 2.2 AA coverage for this page.

### Unknown and unavailable fields

Source inspection found fallbacks such as `Unknown` and `Not provided` for some unavailable fields.

**Not yet verified:** End-to-end rendering of unknown fields across Jobs, Investors and Universities using browser fixtures.

## 6. Environment and test limitations

- Tests used local test fixtures and a disposable SQLite backend where applicable.
- No production database or real user data was used.
- One PostgreSQL-specific investor test and one frontend integration test were skipped.
- `npm install` reported two high-severity dependency audit findings. No automatic dependency fixes were applied.
- The existing browser suite does not cover all pages named in this assignment.

## 7. QA conclusion

The executed automated checks passed, with the skips and warnings documented above. BAC-05 district API behavior and the investor backend tests are verified by their local test suites. The Universities District dropdown is present in the latest develop source.

The remaining acceptance work is to perform and record page-specific desktop/mobile and accessibility checks for Jobs/Internships and Universities, verify unknown-field rendering with suitable fixtures, and raise the missing investor directory/profile UI integration with the team.

This report is QA documentation only. No production API or UI feature implementation was added.

## 8. Latest retest after merging develop — 2026-12-11

**Updated baseline:** `origin/develop` at `3125380`, merged into `qa/desktop-mobile-acceptance`.

### Frontend automated checks

| Check | Latest result |
|---|---|
| `npm test` | 55 passed, 1 skipped, 0 failed |
| `npm run build` | Passed |
| `npm run lint` | 0 errors, 1 warning |
| Browser responsive checks | 24 passed across 320px, 390px, 768px and 1440px |
| Keyboard focus/theme check | Passed |
| Browser Jobs search check | Failed: expected `Search requested: junior jobs` text was not found |

The lint warning remains at `src/components/ReportIssueModal.jsx:22` (`react(set-state-in-effect)`). No production code was changed.

### Jobs and Internships API smoke checks

- `GET /api/v1/jobs` returned `Jobs fetched successfully`, with `total: 0`.
- `GET /api/v1/internships` returned `Internships fetched successfully`, with `total: 0`.

Both endpoints respond successfully, but no records were returned. Listing display, filtering against actual records and the 14-day visibility rule remain unverified.

### Jobs frontend finding

The inspected `JobsPortal.jsx` currently displays an unavailable message stating that the backend does not provide Jobs or Internships APIs. It does not demonstrate integration with the available endpoints.

**Finding:** Backend endpoints exist and respond, but Jobs/Internships frontend integration and listing acceptance are not verified.

### Browser test limitation

The responsive checks passed for the tested routes and viewport widths. The browser suite subsequently failed while waiting for the expected Jobs search confirmation text. This failure is recorded rather than treated as a pass.

Updated conclusion

Latest frontend automated tests and build passed, with one skipped test and one lint warning. The browser run partially passed but did not complete successfully. Jobs and Internships endpoints responded with empty results. Full v4.1 desktop/mobile acceptance, page-specific WCAG 2.2 AA coverage and end-to-end feature verification are still outstanding.
