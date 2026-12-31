export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge badge-${status}`}>{status}</span>;
}

export function RiskFlags({ flags }: { flags: string[] }) {
  if (flags.length === 0) return <span className="muted">—</span>;
  return (
    <>
      {flags.map((f) => (
        <span key={f} className="badge badge-flag">
          {f}
        </span>
      ))}
    </>
  );
}

export function formatTime(iso: string): string {
  return iso.slice(0, 19).replace('T', ' ');
}

export function shortId(id: string): string {
  return id.slice(0, 8);
}
