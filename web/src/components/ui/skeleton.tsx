export function Skeleton({ label }: { label: string }) {
  return (
    <div className="flex flex-col gap-3" aria-busy="true">
      <p className="sr-only">{label}</p>
      <div className="grid gap-4 md:grid-cols-3">
        <div className="shimmer h-28 rounded-xl" />
        <div className="shimmer h-28 rounded-xl" />
        <div className="shimmer h-28 rounded-xl" />
      </div>
      <div className="shimmer h-40 rounded-xl" />
    </div>
  );
}
