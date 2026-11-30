import type { Finding, Suggestion } from "./api/types";

// Templated fixes from the report, each tied to a finding id. The title is
// looked up from the matching finding and links to its card.
export default function Suggestions({
  suggestions,
  findings,
}: {
  suggestions: Suggestion[];
  findings: Finding[];
}) {
  const titles = new Map(findings.map((finding) => [finding.id, finding.title]));

  return (
    <section className="mt-10 border-t border-rule pt-10" aria-labelledby="suggestions-heading">
      <h2 id="suggestions-heading" className="font-serif text-2xl font-semibold text-ink">
        Suggested fixes
      </h2>
      <p className="mt-1 text-sm italic text-muted">
        Concrete actions tied to the format findings above. They do not change the
        coverage figure.
      </p>

      {suggestions.length === 0 ? (
        <p className="mt-6 text-sm text-muted">No suggestions.</p>
      ) : (
        <ul className="mt-6 list-none space-y-3">
          {suggestions.map((suggestion) => (
            <li
              key={suggestion.finding_id}
              className="rounded-sm border border-rule bg-paper p-3 [overflow-wrap:anywhere]"
            >
              <p className="text-sm font-semibold text-ink">
                <a
                  href={`#finding-${suggestion.finding_id}`}
                  className="inline-flex min-h-11 items-center py-2 underline decoration-rule underline-offset-2 hover:decoration-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
                >
                  {titles.get(suggestion.finding_id) ?? "Related finding"}
                </a>
              </p>
              <p className="mt-1 text-sm leading-relaxed text-ink">{suggestion.text}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
