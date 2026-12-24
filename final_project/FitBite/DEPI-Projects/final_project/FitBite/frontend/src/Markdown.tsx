import { Fragment, ReactNode } from "react";

/** Tiny, safe Markdown renderer for chat bubbles (no HTML injection, no extra packages).
 *  Supports: **bold**, *italic*, `code`, # headings, - / * / 1. lists, | tables |, paragraphs. */

function inline(text: string, key = ""): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*\n]+?\*\*|__[^_\n]+?__|`[^`\n]+`|\*[^*\s][^*\n]*?\*)/g;
  let last = 0, m: RegExpExecArray | null, i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const t = m[0];
    if (t.startsWith("**") || t.startsWith("__")) out.push(<strong key={`${key}b${i}`}>{inline(t.slice(2, -2), `${key}b${i}`)}</strong>);
    else if (t.startsWith("`")) out.push(<code key={`${key}c${i}`}>{t.slice(1, -1)}</code>);
    else out.push(<em key={`${key}i${i}`}>{t.slice(1, -1)}</em>);
    last = m.index + t.length;
    i++;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const cells = (line: string) => line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
const isSep = (line: string) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line);
const isRow = (line: string) => line.includes("|") && line.trim().length > 1;

export default function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r/g, "").split("\n");
  const blocks: ReactNode[] = [];
  let i = 0, k = 0;

  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }

    // table: header row + separator row + body rows
    if (isRow(line) && i + 1 < lines.length && isSep(lines[i + 1])) {
      const head = cells(line);
      i += 2;
      const body: string[][] = [];
      while (i < lines.length && isRow(lines[i]) && lines[i].trim()) body.push(cells(lines[i++]));
      blocks.push(
        <div className="md-table" key={k++}>
          <table>
            <thead><tr>{head.map((c, j) => <th key={j} dir="auto">{inline(c, `h${j}`)}</th>)}</tr></thead>
            <tbody>{body.map((r, a) => <tr key={a}>{head.map((_, j) => <td key={j} dir="auto">{inline(r[j] ?? "", `r${a}${j}`)}</td>)}</tr>)}</tbody>
          </table>
        </div>,
      );
      continue;
    }

    // heading
    const h = /^\s*#{1,6}\s+(.*)$/.exec(line);
    if (h) { blocks.push(<p className="md-h" dir="auto" key={k++}>{inline(h[1])}</p>); i++; continue; }

    // list (bulleted or numbered)
    const li = /^\s*([-*•]|\d+[.)])\s+(.*)$/;
    if (li.test(line)) {
      const ordered = /^\s*\d/.test(line);
      const items: string[] = [];
      while (i < lines.length && li.test(lines[i])) items.push(li.exec(lines[i++])![2]);
      const kids = items.map((t, j) => <li key={j} dir="auto">{inline(t, `l${j}`)}</li>);
      blocks.push(ordered ? <ol key={k++}>{kids}</ol> : <ul key={k++}>{kids}</ul>);
      continue;
    }

    // paragraph: consecutive plain lines
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !li.test(lines[i]) && !/^\s*#{1,6}\s/.test(lines[i]) && !(isRow(lines[i]) && i + 1 < lines.length && isSep(lines[i + 1]))) para.push(lines[i++]);
    blocks.push(
      <p dir="auto" key={k++}>
        {para.map((l, j) => <Fragment key={j}>{j > 0 && <br />}{inline(l, `p${j}`)}</Fragment>)}
      </p>,
    );
  }
  return <>{blocks}</>;
}