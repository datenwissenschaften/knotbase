import type { ReactNode } from 'react';
import { ThemeContext, useThemeState } from '../hooks/useTheme';

/** Applies the persisted (or system) light/dark preference as the `.dark` class used by
 * Tailwind and Flowbite, and makes it available to `useTheme()` anywhere in the tree. */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const value = useThemeState();
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}
