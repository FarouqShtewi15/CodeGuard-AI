import { Fragment } from "react";

/** Render `backticked` spans of a message as inline code; everything else stays plain text. */
export function InlineText({ text }: { text: string }) {
  const parts = text.split(/(`[^`]+`)/g);
  return (
    <>
      {parts.map((p, i) =>
        p.startsWith("`") && p.endsWith("`") && p.length > 2 ? (
          <code key={i} dir="ltr" className="mx-0.5 rounded-md bg-fg/8 px-1.5 py-0.5 font-mono text-[0.92em] text-fg">
            {p.slice(1, -1)}
          </code>
        ) : (
          <Fragment key={i}>{p}</Fragment>
        ),
      )}
    </>
  );
}
