import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import rehypeHighlight from 'rehype-highlight';
import 'katex/dist/katex.min.css';
import { cn } from '../app/components/ui/utils';

interface MarkdownRendererProps {
  content: string;
  compact?: boolean;
  className?: string;
}

/**
 * Safe Markdown + GFM tables + KaTeX math + syntax-highlighted code renderer.
 * Intentionally omits rehype-raw so arbitrary untrusted HTML is never executed.
 */
export function MarkdownRenderer({ content, compact = false, className }: MarkdownRendererProps) {
  return (
    <div className={cn('prose prose-gray max-w-none markdown-content break-words', compact && 'prose-sm', className)}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[
          [rehypeKatex, { throwOnError: false, strict: false }],
          [rehypeHighlight, { detect: true, ignoreMissing: true }],
        ]}
        components={{
          h1: ({ ...props }) => (
            <h1 className={cn('font-bold text-neutral-900', compact ? 'text-sm mt-3 mb-1' : 'text-2xl mt-8 mb-4')} {...props} />
          ),
          h2: ({ ...props }) => (
            <h2 className={cn('font-bold text-neutral-900', compact ? 'text-sm mt-3 mb-1' : 'text-xl mt-8 mb-3')} {...props} />
          ),
          h3: ({ ...props }) => (
            <h3 className={cn('font-semibold text-neutral-900', compact ? 'text-xs mt-2 mb-1' : 'text-lg mt-6 mb-2')} {...props} />
          ),
          p: ({ ...props }) => (
            <p className={cn('text-gray-700 leading-relaxed', compact ? 'mb-1.5' : 'mb-4')} {...props} />
          ),
          code: ({ className: codeClass, ...props }) => {
            const isInline = !(codeClass?.includes('language-') || codeClass?.includes('hljs'));
            if (isInline) {
              return <code className="markdown-inline-code" {...props} />;
            }
            return <code className={cn(codeClass, 'markdown-code')} {...props} />;
          },
          pre: ({ ...props }) => (
            <pre className={cn(compact ? 'bg-[#1e1e1e] text-[#d4d4d4] rounded-lg p-3 overflow-x-auto my-2 text-xs' : 'markdown-pre', 'not-prose')} {...props} />
          ),
          ul: ({ ...props }) => (
            <ul className={cn('list-disc text-gray-700', compact ? 'ml-4 mb-2 space-y-1' : 'ml-6 mb-4 space-y-2')} {...props} />
          ),
          ol: ({ ...props }) => (
            <ol className={cn('list-decimal text-gray-700', compact ? 'ml-4 mb-2 space-y-1' : 'ml-6 mb-4 space-y-2')} {...props} />
          ),
          blockquote: ({ ...props }) => (
            <blockquote className="border-l-4 border-neutral-200 pl-4 italic my-4 text-neutral-600" {...props} />
          ),
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
