export function DiffView({ diff }: { diff: string }) {
  const lines = diff.split("\n");
  return (
    <pre className="max-h-80 overflow-auto rounded-md border border-border bg-background p-3 font-mono text-xs leading-relaxed">
      {lines.map((line, i) => {
        let cls = "text-ink-muted";
        if (line.startsWith("+") && !line.startsWith("+++")) cls = "bg-green-50 text-green-800";
        else if (line.startsWith("-") && !line.startsWith("---")) cls = "bg-red-50 text-red-800";
        else if (line.startsWith("@@")) cls = "bg-accent-soft text-accent";
        else if (line.startsWith("---") || line.startsWith("+++")) cls = "font-semibold text-ink";
        return (
          <div key={i} className={cls}>
            {line || " "}
          </div>
        );
      })}
    </pre>
  );
}
