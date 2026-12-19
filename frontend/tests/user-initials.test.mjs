import test from 'node:test';
import assert from 'node:assert/strict';
import { userInitials } from '../src/utils/userInitials.js';

test('user initials use the first and last name initials', () => {
  assert.equal(userInitials('Khushi Sahu'), 'KS');
  assert.equal(userInitials('  Khushi   Priya Sahu  '), 'KS');
});

test('single-name users use one initial', () => {
  assert.equal(userInitials('khushi'), 'K');
});

test('missing or empty names use the user fallback', () => {
  for (const name of [undefined, null, '', '   ', 42]) {
    assert.equal(userInitials(name), 'U');
  }
});
