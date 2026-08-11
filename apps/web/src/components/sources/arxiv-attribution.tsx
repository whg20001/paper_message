export function ArxivAttribution({ compact = false }: { compact?: boolean }) {
  return (
    <p className={compact ? "arxiv-attribution compact" : "arxiv-attribution"}>
      Thank you to arXiv for use of its open access interoperability.
    </p>
  );
}
