import { Box, Braces, FileCode2, FileMinus2, FilePen, FilePlus2, File as FileIcon, Hash, SquareFunction } from "lucide-react";
import type { ChangeType, FileSummary, Severity, SymbolChange, SymbolKind } from "@/api/types";
import { SEV, type Tone } from "@/lib/styles";

export const SEV_RANK: Record<Severity, number> = { critical: 4, high: 3, medium: 2, low: 1, info: 0 };

export function splitPath(path: string): { dir: string; name: string } {
  const i = path.lastIndexOf("/");
  return i < 0 ? { dir: "", name: path } : { dir: path.slice(0, i + 1), name: path.slice(i + 1) };
}

/** Files the reviewer should look at first: changed ones, most severe findings on top. */
export function pickDefaultFile(files: FileSummary[]): FileSummary | undefined {
  const changed = files.filter((f) => f.change_type !== "unchanged");
  const pool = changed.length ? changed : files;
  return [...pool].sort((a, b) => {
    const sa = a.max_severity ? SEV_RANK[a.max_severity] : -1;
    const sb = b.max_severity ? SEV_RANK[b.max_severity] : -1;
    if (sa !== sb) return sb - sa;
    return b.findings_introduced - a.findings_introduced;
  })[0];
}

export function changeIcon(type: ChangeType) {
  switch (type) {
    case "added": return FilePlus2;
    case "deleted": return FileMinus2;
    case "modified": return FilePen;
    default: return FileIcon;
  }
}

export const CHANGE_TEXT: Record<ChangeType, string> = {
  added: "text-ok",
  deleted: "text-critical",
  modified: "text-medium",
  unchanged: "text-fg-subtle",
};

export function kindIcon(kind: SymbolKind | string) {
  switch (kind) {
    case "class": return Box;
    case "variable": return Hash;
    case "module": return FileCode2;
    case "method": return Braces;
    default: return SquareFunction;
  }
}

/** Qualified name without the module prefix: `app.payments.Svc.charge` -> `Svc.charge`. */
export function qualName(change: Pick<SymbolChange, "id" | "name">, moduleName?: string): string {
  if (moduleName && change.id.startsWith(moduleName + ".")) return change.id.slice(moduleName.length + 1);
  return change.name;
}

/** Last two dotted segments — enough to recognise a symbol without the whole module path. */
export function shortId(id: string): string {
  const parts = id.split(".");
  return parts.length <= 2 ? id : parts.slice(-2).join(".");
}

export function severityTone(sev: Severity | null | undefined): Tone | null {
  return sev ? SEV[sev] : null;
}

export function defString(c: Pick<SymbolChange, "kind" | "name">, sig: string | null): string {
  if (sig === null) return "";
  if (c.kind === "function" || c.kind === "method") return `def ${c.name}${sig}`;
  if (c.kind === "variable") return `${c.name} = ${sig}`;
  return sig;
}
