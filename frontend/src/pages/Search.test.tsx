// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { ThemeContext } from '../lib/theme';
import SearchPage from './Search';

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it('renders a successful empty search', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
    Response.json({ results: [], count: 0, query: 'demo', source: 'all' }),
  ));

  render(
    <ThemeContext.Provider value={{ theme: 'dark', toggle: vi.fn() }}>
      <SearchPage initialQuery="" onSelectPackage={vi.fn()} />
    </ThemeContext.Provider>,
  );

  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'demo' } });
  fireEvent.click(screen.getByRole('button', { name: 'Search' }));
  expect(await screen.findByText('No packages found matching "demo".')).toBeTruthy();
});
