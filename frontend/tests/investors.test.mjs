import test from 'node:test';
import assert from 'node:assert/strict';
import {
  INVESTOR_TYPES,
  UNKNOWN_VALUE,
  buildInvestorQueryParams,
  formatCheckSizeRange,
  formatCheckSizeValue,
  formatListOrUnknown,
  getCheckSizeSourceUrl,
  getInvestorById,
  getInvestors,
  normalizeCheckSizeAmount,
  normalizeFactSourceUrl,
  normalizeInvestor,
  normalizeInvestorList,
  normalizeInvestorType,
  normalizeSourceUrls,
  normalizeStringArray,
  normalizeText,
} from '../src/apiClient.js';
import {
  extractInvestorFilterOptions,
  filterInvestors,
  formatSourceLabel,
} from '../src/utils/investorData.js';
import { DEMO_INVESTORS_NOTICE, demoInvestors } from '../src/demo/investorDemoData.js';

test('normalizeText falls back to Unknown for null, undefined, blank, or NaN-like strings', () => {
  assert.equal(normalizeText('  Sequoia  '), 'Sequoia');
  for (const val of [null, undefined, '', '   ', 'NaN', 'undefined', 123, {}]) {
    assert.equal(normalizeText(val), UNKNOWN_VALUE);
  }
});

test('normalizeInvestorType maps individual, firm, fund and falls back to Unknown', () => {
  assert.equal(normalizeInvestorType('individual'), INVESTOR_TYPES.INDIVIDUAL);
  assert.equal(normalizeInvestorType('Angel Investor'), INVESTOR_TYPES.INDIVIDUAL);
  assert.equal(normalizeInvestorType('VC Firm'), INVESTOR_TYPES.FIRM);
  assert.equal(normalizeInvestorType('fund'), INVESTOR_TYPES.FUND);
  assert.equal(normalizeInvestorType(null), UNKNOWN_VALUE);
  assert.equal(normalizeInvestorType('other'), UNKNOWN_VALUE);
});

test('normalizeStringArray handles arrays, CSV strings, nulls, and deduplication', () => {
  assert.deepEqual(normalizeStringArray(['AI', ' ai ', '', null, 'FinTech']), ['AI', 'FinTech']);
  assert.deepEqual(normalizeStringArray('Seed, Series A, seed'), ['Seed', 'Series A']);
  assert.deepEqual(normalizeStringArray(null), []);
  assert.deepEqual(normalizeStringArray(undefined), []);
  assert.equal(formatListOrUnknown([]), UNKNOWN_VALUE);
  assert.equal(formatListOrUnknown(['Seed', 'Series A']), 'Seed, Series A');
});

test('check size normalization and formatting never return NaN or undefined', () => {
  for (const invalid of [null, undefined, '', Number.NaN, Infinity, -500, 'abc', true]) {
    assert.equal(normalizeCheckSizeAmount(invalid), null);
    assert.equal(formatCheckSizeValue(invalid), UNKNOWN_VALUE);
  }
  assert.equal(formatCheckSizeValue(50_000), '$50K');
  assert.equal(formatCheckSizeValue(1_500_000), '$1.5M');
  assert.equal(formatCheckSizeRange(null, null), UNKNOWN_VALUE);
  assert.equal(formatCheckSizeRange(undefined, Number.NaN), UNKNOWN_VALUE);
  assert.equal(formatCheckSizeRange(100_000, 1_000_000), '$100K – $1M');
  assert.equal(formatCheckSizeRange(250_000, null), 'From $250K');
  assert.equal(formatCheckSizeRange(null, 500_000), 'Up to $500K');
});

test('normalizeSourceUrls drops unsafe or invalid URLs and supports HTTP/HTTPS', () => {
  const urls = normalizeSourceUrls([
    { label: 'Official', url: 'https://example.com/investor' },
    { label: 'HTTP Mirror', url: 'http://example.net/profile' },
    { label: 'XSS', url: 'javascript:alert(1)' },
    { label: 'Data URI', url: 'data:text/html,<script>alert(1)</script>' },
    { label: 'Creds', url: 'https://user:pass@example.com' },
    { label: 'Malformed', url: 'not-a-valid-url' },
    'https://www.example.org/fund',
    null,
  ]);
  assert.deepEqual(urls, [
    { label: 'Official', url: 'https://example.com/investor' },
    { label: 'HTTP Mirror', url: 'http://example.net/profile' },
    { label: 'Source', url: 'https://www.example.org/fund' },
  ]);
  assert.equal(formatSourceLabel(urls[0]), 'Official');
  assert.equal(formatSourceLabel(urls[2]), 'example.org');
  assert.equal(formatSourceLabel({ label: 'Source', url: 'javascript:alert(1)' }), 'General source');
  assert.deepEqual(normalizeSourceUrls(null), []);
  assert.deepEqual(normalizeSourceUrls([]), []);
});

test('normalizeInvestor handles empty, null, and partial records with Unknown fallbacks', () => {
  const empty = normalizeInvestor(null);
  assert.equal(empty.id, '');
  assert.equal(empty.name, UNKNOWN_VALUE);
  assert.equal(empty.description, UNKNOWN_VALUE);
  assert.equal(empty.investorType, UNKNOWN_VALUE);
  assert.equal(empty.firm, UNKNOWN_VALUE);
  assert.equal(empty.fund, UNKNOWN_VALUE);
  assert.equal(empty.country, UNKNOWN_VALUE);
  assert.equal(empty.industryLabel, UNKNOWN_VALUE);
  assert.equal(empty.investmentStageLabel, UNKNOWN_VALUE);
  assert.equal(empty.minCheckSize, null);
  assert.equal(empty.maxCheckSize, null);
  assert.equal(empty.checkSizeLabel, UNKNOWN_VALUE);
  assert.deepEqual(empty.industries, []);
  assert.deepEqual(empty.investmentStages, []);
  assert.deepEqual(empty.portfolioStartups, []);
  assert.deepEqual(empty.coInvestors, []);
  assert.deepEqual(empty.sourceUrls, []);

  assert.deepEqual(normalizeInvestorList(null), []);
});

test('buildInvestorQueryParams encodes supported filters cleanly', () => {
  const params = buildInvestorQueryParams({
    industry: 'AI',
    country: 'India',
    stage: 'Seed',
    portfolioStartup: 'Acme',
    q: 'Venture',
    page: 2,
    pageSize: 24,
  });
  assert.deepEqual(Object.fromEntries(params), {
    page: '2',
    page_size: '24',
    q: 'Venture',
    industry: 'AI',
    country: 'India',
    stage: 'Seed',
    portfolio_startup: 'Acme',
  });
});

test('getInvestors and getInvestorById reject with 501 without fabricating responses', async () => {
  await assert.rejects(
    getInvestors({ industry: 'AI' }),
    (err) => err.status === 501 && err.code === 'INVESTOR_API_NOT_IMPLEMENTED'
  );
  await assert.rejects(
    getInvestorById('123'),
    (err) => err.status === 501 && err.code === 'INVESTOR_API_NOT_IMPLEMENTED'
  );
  await assert.rejects(getInvestorById(''), /Invalid investor ID/);

  const controller = new AbortController();
  controller.abort();
  await assert.rejects(getInvestors({}, controller.signal), (err) => err.name === 'AbortError');
});

test('demoInvestors are clearly labelled and use Unknown for undisclosed figures', () => {
  assert.match(DEMO_INVESTORS_NOTICE, /Demonstration placeholder records only/);
  assert.ok(demoInvestors.length > 0);
  for (const item of demoInvestors) {
    assert.equal(item.checkSizeLabel, UNKNOWN_VALUE);
    assert.deepEqual(item.coInvestors, []);
    assert.deepEqual(item.sourceUrls, []);
  }
});

test('extractInvestorFilterOptions builds sorted unique options excluding Unknown', () => {
  const sample = normalizeInvestorList([
    {
      id: '1',
      name: 'Alpha Angel',
      firm: 'Alpha Firm',
      fund: 'Alpha Fund',
      country: 'India',
      industries: ['FinTech', 'AI & ML'],
      investmentStages: ['Seed'],
      portfolioStartups: ['StartupOne'],
    },
    {
      id: '2',
      name: 'Beta Investor',
      country: null,
      industries: ['AI & ML', 'Climate Tech'],
      investmentStages: ['Pre-Seed', 'Seed'],
      portfolioStartups: ['StartupTwo', 'StartupOne'],
    },
  ]);

  const options = extractInvestorFilterOptions(sample);
  assert.deepEqual(options, {
    industries: ['AI & ML', 'Climate Tech', 'FinTech'],
    countries: ['India'],
    stages: ['Pre-Seed', 'Seed'],
    portfolioStartups: ['StartupOne', 'StartupTwo'],
  });
});

test('filterInvestors supports search by name, firm, fund and multi-filter combinations', () => {
  const sample = normalizeInvestorList([
    {
      id: '1',
      name: 'Alice Investor',
      firm: 'Horizon Ventures',
      fund: 'Horizon Fund I',
      country: 'India',
      industries: ['AI & ML'],
      investmentStages: ['Seed'],
      portfolioStartups: ['AcmeAI'],
    },
    {
      id: '2',
      name: 'Bob Investor',
      firm: 'Peak Capital',
      fund: 'Peak Growth II',
      country: 'United States',
      industries: ['Climate Tech'],
      investmentStages: ['Series A'],
      portfolioStartups: ['GreenGrid'],
    },
  ]);

  assert.equal(filterInvestors(sample, { q: '' }).length, 2);
  assert.deepEqual(filterInvestors(sample, { q: 'Alice' }).map((i) => i.id), ['1']);
  assert.deepEqual(filterInvestors(sample, { q: 'Peak Capital' }).map((i) => i.id), ['2']);
  assert.deepEqual(filterInvestors(sample, { q: 'Horizon Fund' }).map((i) => i.id), ['1']);

  assert.deepEqual(filterInvestors(sample, { industry: 'Climate Tech' }).map((i) => i.id), ['2']);
  assert.deepEqual(filterInvestors(sample, { country: 'India' }).map((i) => i.id), ['1']);
  assert.deepEqual(filterInvestors(sample, { stage: 'Series A' }).map((i) => i.id), ['2']);
  assert.deepEqual(filterInvestors(sample, { portfolioStartup: 'AcmeAI' }).map((i) => i.id), ['1']);

  assert.deepEqual(
    filterInvestors(sample, { q: 'Horizon', industry: 'AI & ML', country: 'India', stage: 'Seed' }).map((i) => i.id),
    ['1']
  );
  assert.deepEqual(
    filterInvestors(sample, { country: 'India', stage: 'Series A' }),
    []
  );
  assert.equal(filterInvestors(demoInvestors, { country: 'India' }).length, 1);
});

test('fact-level checkSizeSourceUrl supports known check sizes and hides Unknown or unsafe links', () => {
  const withValidSource = normalizeInvestor({
    id: 'inv-1',
    name: 'Known Check Fund',
    min_check_size: 100_000,
    max_check_size: 500_000,
    check_size_source_url: 'https://example.com/check-size-filing',
    source_urls: [{ label: 'Official Site', url: 'https://example.com' }],
  });
  assert.equal(withValidSource.checkSizeLabel, '$100K – $500K');
  assert.equal(withValidSource.checkSizeSourceUrl, 'https://example.com/check-size-filing');
  assert.equal(getCheckSizeSourceUrl(withValidSource), 'https://example.com/check-size-filing');
  assert.deepEqual(withValidSource.sourceUrls, [
    { label: 'Official Site', url: 'https://example.com/' },
  ]);

  const withoutCheckSource = normalizeInvestor({
    id: 'inv-2',
    name: 'No Check Source Fund',
    minCheckSize: 250_000,
    sourceUrls: [{ label: 'General Site', url: 'https://example.org' }],
  });
  assert.equal(withoutCheckSource.checkSizeSourceUrl, null);
  assert.equal(getCheckSizeSourceUrl(withoutCheckSource), null);
  assert.equal(withoutCheckSource.sourceUrls.length, 1);

  const unknownWithSource = normalizeInvestor({
    id: 'inv-3',
    name: 'Unknown Check Fund',
    minCheckSize: null,
    maxCheckSize: null,
    checkSizeSourceUrl: 'https://example.com/check-size',
  });
  assert.equal(unknownWithSource.checkSizeLabel, UNKNOWN_VALUE);
  assert.equal(unknownWithSource.checkSizeSourceUrl, null);
  assert.equal(getCheckSizeSourceUrl(unknownWithSource), null);

  for (const unsafeUrl of [
    'javascript:alert(1)',
    'data:text/html,<script>alert(1)</script>',
    'https://user:secret@example.com/filing',
    'not-a-url',
    '',
    null,
  ]) {
    const unsafe = normalizeInvestor({
      id: 'inv-4',
      name: 'Unsafe Check Source',
      minCheckSize: 50_000,
      checkSizeSourceUrl: unsafeUrl,
    });
    assert.equal(normalizeFactSourceUrl(unsafeUrl), null);
    assert.equal(unsafe.checkSizeSourceUrl, null);
    assert.equal(getCheckSizeSourceUrl(unsafe), null);
  }
});
