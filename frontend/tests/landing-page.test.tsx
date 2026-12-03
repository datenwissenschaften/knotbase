import { renderToStaticMarkup } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { ThemeProvider } from '../src/components/theme-provider';
import LandingPage from '../src/features/landing/components/LandingPage';

function renderLanding(): string {
  return renderToStaticMarkup(
    <MemoryRouter>
      <ThemeProvider>
        <LandingPage authenticated={false} registrationEnabled={false} onGetStarted={() => {}} onLogin={() => {}} />
      </ThemeProvider>
    </MemoryRouter>,
  );
}

describe('landing page', () => {
  it('given a visitor, when the page renders, then it points to the source code and a self-hosting quickstart', () => {
    const html = renderLanding();

    expect(html).toContain('href="https://github.com/datenwissenschaften/knotbase"');
    expect(html).toContain('docker compose up --build');
  });

  it('given a visitor, when the page renders, then it offers no plans or prices', () => {
    const html = renderLanding().toLowerCase();

    for (const word of ['pricing', 'price', 'plan', 'enterprise', 'upgrade', '€', '$19']) {
      expect(html).not.toContain(word);
    }
  });
});
