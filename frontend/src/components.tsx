import { ArrowUpRight } from "lucide-react";
import { memo } from "react";
export type Source = {
  author?: string;
  license?: string;
  name: string;
  url?: string;
  published?: string;
};
function Wave() {
  return (
    <svg
      className="wave"
      viewBox="0 0 900 240"
      preserveAspectRatio="none"
      aria-hidden
    >
      <defs>
        <linearGradient id="flow">
          <stop stopColor="#716dff" />
          <stop offset=".45" stopColor="#b09afe" />
          <stop offset=".75" stopColor="#60e2ff" />
          <stop offset="1" stopColor="#57c7ff" />
        </linearGradient>
      </defs>
      {Array.from({ length: 45 }, (_, i) => (
        <path
          key={i}
          fill="none"
          stroke="url(#flow)"
          opacity={0.26 + i * 0.009}
          strokeWidth=".9"
          d={Array.from({ length: 181 }, (_, j) => {
            const x = j * 5,
              t = i / 44;
            return (
              (j ? "L" : "M") +
              x +
              " " +
              (126 +
                Math.sin(x / 65 + t * 3) *
                  Math.exp(-(((x - 660) / 190) ** 2)) *
                  100 +
                Math.sin(x / 59 - t * 4) * 34 +
                t * 42)
            );
          }).join(" ")}
        />
      ))}
    </svg>
  );
}
export const Waveform = memo(Wave);
export function Sources({ items }: { items: Source[] }) {
  return (
    <div className="sources">
      {items.map((s, i) => (
        <span key={i}>
          {s.url?.startsWith("https://") ? (
            <a target="_blank" rel="noreferrer" href={s.url}>
              {s.name} <ArrowUpRight size={15} />
            </a>
          ) : (
            s.name
          )}{" "}
          {s.published?.slice(0, 10)} {s.author}
          {s.license === "CC BY 4.0" && (
            <a
              href="https://creativecommons.org/licenses/by/4.0/"
              target="_blank"
              rel="noreferrer"
            >
              Adapted · CC BY 4.0
            </a>
          )}
        </span>
      ))}
    </div>
  );
}
