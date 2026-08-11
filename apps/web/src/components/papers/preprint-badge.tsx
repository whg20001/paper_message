export function PreprintBadge({ version }: { version?: string | null | undefined }) {
  return (
    <span className="preprint-badge">
      预印本{version ? ` · ${version}` : ""}
    </span>
  );
}
