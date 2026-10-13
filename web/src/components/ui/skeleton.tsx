export function Skeleton({ label }: { label: string }) {
  return (
    <div className="flex flex-col gap-3" aria-busy="true">
      <p className="sr-only">{label}</p>
      <div className="h-24 rounded-md bg-accent" />
      <div className="h-24 rounded-md bg-accent" />
    </div>
  );
}
