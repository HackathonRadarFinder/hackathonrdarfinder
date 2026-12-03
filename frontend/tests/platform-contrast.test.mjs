import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const css = readFileSync(new URL('../src/platform.css', import.meta.url), 'utf8');
const lightBlock = css.match(/\.platform\s*\{([^}]+)\}/)?.[1];
const darkBlock = css.match(/\.platform-dark\s*\{([^}]+)\}/)?.[1];
assert.ok(lightBlock && darkBlock, 'light and dark theme tokens must exist');

function token(block, name) {
  const value = block.match(new RegExp(`--${name}:\\s*(#[\\da-f]{6}|#[\\da-f]{3})(?=\\s|;|$)`, 'i'))?.[1];
  assert.ok(value, `--${name} must be a hexadecimal color`);
  return value.length === 4 ? `#${[...value.slice(1)].map(channel => channel + channel).join('')}` : value;
}

function rgb(hex) {
  return hex.slice(1).match(/.{2}/g).map(channel => parseInt(channel, 16) / 255)
    .map(channel => channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4);
}

function contrast(first, second) {
  const luminance = color => {
    const [red, green, blue] = rgb(color);
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
  };
  const values = [luminance(first), luminance(second)].sort((a, b) => b - a);
  return (values[0] + 0.05) / (values[1] + 0.05);
}

test('theme text and links meet WCAG AA contrast against their rendered surfaces', () => {
  for (const [name, block] of [['light', lightBlock], ['dark', darkBlock]]) {
    const surface = token(block, 'surface');
    const page = token(block, 'bg-primary');
    const card = token(block, 'bg-card');
    for (const foreground of ['text-main', 'text-muted', 'accent']) {
      assert.ok(contrast(token(block, foreground), surface) >= 4.5, `${name} ${foreground} on surface`);
      assert.ok(contrast(token(block, foreground), card) >= 4.5, `${name} ${foreground} on card`);
    }
    assert.ok(contrast(token(block, 'text-muted'), page) >= 4.5, `${name} muted text on page`);
    for (const background of [surface, page]) {
      assert.ok(contrast(token(block, 'focus-ring'), background) >= 3, `${name} focus ring on ${background}`);
    }
  }
});

test('placeholder status text also meets WCAG AA in both themes', () => {
  const lightLabel = css.match(/\.placeholder-label\s*\{([^}]+)\}/)?.[1];
  const darkLabel = css.match(/\.platform-dark \.placeholder-label\s*\{([^}]+)\}/)?.[1];
  const lightColor = lightLabel?.match(/color:\s*(#[\da-f]{6})/i)?.[1];
  const darkColor = darkLabel?.match(/color:\s*(#[\da-f]{6})/i)?.[1];
  assert.ok(lightColor && darkColor, 'light and dark placeholder label colors must exist');
  assert.ok(contrast(lightColor, token(lightBlock, 'bg-primary')) >= 4.5, 'light placeholder label');
  assert.ok(contrast(darkColor, token(darkBlock, 'surface')) >= 4.5, 'dark placeholder label');
});
