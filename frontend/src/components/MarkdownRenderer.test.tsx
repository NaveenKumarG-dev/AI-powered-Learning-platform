import { describe, expect, test } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MarkdownRenderer } from './MarkdownRenderer';

describe('MarkdownRenderer safe GFM + KaTeX rendering (PQA-14)', () => {
  test('renders GFM tables, KaTeX math, code blocks, and strips unsafe raw HTML', () => {
    const md = [
      '# Formula Guide',
      '',
      'Inline math: $x^2 + 1$',
      '',
      '$$',
      'E = mc^2',
      '$$',
      '',
      '| Method | Error |',
      '| --- | --- |',
      '| OLS | MSE |',
      '',
      '```python',
      'print("ok")',
      '```',
      '',
      '<script>window.__xss = true;</script>',
      '<img src="x" onerror="window.__xss = true" />',
    ].join('\n');

    const { container } = render(<MarkdownRenderer content={md} />);

    expect(screen.getByRole('heading', { name: 'Formula Guide' })).toBeInTheDocument();
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText('OLS')).toBeInTheDocument();
    expect(screen.getByText('MSE')).toBeInTheDocument();
    expect(container.querySelector('.katex')).not.toBeNull();
    expect(container.querySelector('.katex-display')).not.toBeNull();
    expect(container.querySelector('script')).toBeNull();
    expect(container.querySelector('img[onerror]')).toBeNull();
  });
});
