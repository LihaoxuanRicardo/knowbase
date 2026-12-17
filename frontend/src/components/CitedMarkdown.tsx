import React from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface CitedMarkdownProps {
  content: string;
  onClickCitation?: (citationId: number) => void;
}

const CITATION_REGEX = /(\[\d+\])/g;

function renderWithCitations(
  children: React.ReactNode,
  onClickCitation?: (citationId: number) => void,
): React.ReactNode {
  return React.Children.map(children, (child) => {
    if (typeof child === 'string') {
      const parts = child.split(CITATION_REGEX);
      if (parts.length === 1) return child;
      return parts.map((part, idx) => {
        const match = /^\[(\d+)\]$/.exec(part);
        if (!match) return <React.Fragment key={idx}>{part}</React.Fragment>;
        const id = Number(match[1]);
        return (
          <button
            key={idx}
            type="button"
            onClick={() => onClickCitation?.(id)}
            className="inline-flex items-center justify-center mx-0.5 px-1.5 py-0 rounded bg-[#1F5FBF]/10 hover:bg-[#1F5FBF]/20 text-[#1F5FBF] font-mono text-[11px] font-semibold align-baseline transition-colors cursor-pointer"
          >
            [{id}]
          </button>
        );
      });
    }
    if (React.isValidElement<{ children?: React.ReactNode }>(child) && child.props?.children) {
      return React.cloneElement(child, {
        children: renderWithCitations(child.props.children, onClickCitation),
      });
    }
    return child;
  });
}

export function CitedMarkdown({ content, onClickCitation }: CitedMarkdownProps) {
  return (
    <div className="kb-prose text-sm text-slate-800 break-words">
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          p: ({ children }) => <p>{renderWithCitations(children, onClickCitation)}</p>,
          li: ({ children }) => <li>{renderWithCitations(children, onClickCitation)}</li>,
          td: ({ children }) => <td>{renderWithCitations(children, onClickCitation)}</td>,
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
