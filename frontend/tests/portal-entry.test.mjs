import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const root = readFileSync(new URL('../src/Root.jsx', import.meta.url), 'utf8');
const live = readFileSync(new URL('../src/LivePlatform.jsx', import.meta.url), 'utf8');
const jobsPortal = readFileSync(new URL('../src/pages/JobsPortal.jsx', import.meta.url), 'utf8');

test('production portal never loads the fictional demo bundle', () => {
  assert.match(root, /import\(['"]\.\/App\.jsx['"]\)/);
  assert.doesNotMatch(root, /DemoPlatform|\/demo/);
});

test('public portal has no demo advertising and redirects old demo bookmarks', () => {
  assert.doesNotMatch(live, /href=["']\/demo\//);
  assert.doesNotMatch(live, /Fictional design demo|Explore the design demo|>Design demo</);
  assert.match(live, /path="\/demo\/\*" element=\{<Navigate replace to="\/explore" \/>\}/);
});

test('Jobs, Internships, and Investors have navigation, routes, and searchable categories', () => {
  for (const path of ['/jobs', '/internships', '/investors']) {
    assert.match(live, new RegExp(`NavLink to="${path.replace('/', '\\/')}"`));
    assert.match(live, new RegExp(`Route path="${path.replace('/', '\\/')}"`));
  }
  assert.match(live, /Route path="\/investors\/:id"/);
  assert.match(live, /api\.investors/);
  assert.match(live, /<h3>Jobs<\/h3>/);
  assert.match(live, /<h3>Internships<\/h3>/);
  assert.match(live, /<h3>Investors<\/h3>/);
  assert.match(live, /className="platform-unknown-badge">Unknown<\/span>/);
});

test('global search submits Enter and routes job terms to Jobs', () => {
  assert.match(live, /role="search" onSubmit=\{handleSearchSubmit\}/);
  assert.match(live, /function handleSearchSubmit\(event\)/);
  assert.match(live, /\/\\bjobs\?\\b/);
  assert.match(live, /\/\\binternships\?\\b/);
  assert.match(live, /\$\{categoryRoute\}\?q=\$\{encodeURIComponent\(rawSearch\)\}/);
  assert.match(live, /aria-label="Search events, universities, jobs, internships, and investors"/);
  assert.match(live, /navigate\(destination\)/);
});

test('investor directory and detail expose only supported portfolio filters', () => {
  assert.match(live, /className="investor-filters"/);
  assert.match(live, /Industry<input/);
  assert.match(live, /Country<input/);
  assert.match(live, /Stage<input/);
  assert.match(live, /Portfolio<input/);
  assert.match(live, /api\.investors\(filters, signal\)/);
  assert.match(live, /api\.investor\(id, filters, signal\)/);
});

test('Jobs and Internships use JobsPortal wired to live jobs and internships APIs', () => {
  assert.match(live, /Route path="\/jobs" element=\{<JobsPortal type="jobs" \/>}/);
  assert.match(live, /Route path="\/internships" element=\{<JobsPortal type="internships" \/>}/);
  assert.match(jobsPortal, /api\.jobs/);
  assert.match(jobsPortal, /api\.internships/);
  assert.match(jobsPortal, /items\.map/);
});

test('JobsPortal initializes its keyword from q and GlobalSearch preserves q in both destinations', () => {
  assert.match(jobsPortal, /searchParams\.get\('q'\)/);
  assert.match(jobsPortal, /role: query/);
  assert.match(live, /to=\{`\/jobs\?q=\$\{encodeURIComponent\(query\.trim\(\)\)\}`\}/);
  assert.match(live, /to=\{`\/internships\?q=\$\{encodeURIComponent\(query\.trim\(\)\)\}`\}/);
});

test('Unknown is used consistently for missing entity values and common placeholder strings', () => {
  assert.match(live, /function FieldValue\(\{ value \}\)/);
  assert.match(live, /'not provided', 'not available', 'n\/a', 'none', 'null', 'undefined'/);
  assert.match(live, /Number\.isFinite\(value\)/);
  assert.match(live, /<FieldValue value=\{event\.description\} \/>/);
  assert.match(live, /<FieldValue value=\{row\.name\} \/>/);
});

test('authenticated header renders a circular initials avatar and keeps sign out', () => {
  assert.match(live, /className="platform-user-avatar" role="img"/);
  assert.match(live, /\{userInitials\(user\.name\)\}/);
  assert.match(live, /<button disabled=\{isLoading\} onClick=\{logout\}>Sign out<\/button>/);
  assert.match(
    readFileSync(new URL('../src/platform.css', import.meta.url), 'utf8'),
    /\.platform-session > \.platform-user-avatar\s*\{[^}]*width:\s*42px;[^}]*height:\s*42px;[^}]*border-radius:\s*50%;/s,
  );
});
