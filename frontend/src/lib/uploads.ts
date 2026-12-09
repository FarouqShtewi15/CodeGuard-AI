/** Reading files / folders from <input> and drag & drop into plain {path, text} entries. */

export interface UploadedFile {
  path: string;
  text: string;
}

export interface ReadResult {
  files: UploadedFile[];
  skipped: number;
}

const TEXT_EXT = new Set([
  "py", "pyi", "txt", "md", "rst", "toml", "cfg", "ini", "json", "yml", "yaml", "sh", "sql", "html", "css", "js", "ts", "tsx", "jsx", "csv", "env", "lock",
]);
const IGNORED_DIRS = new Set([".git", "__pycache__", "node_modules", ".venv", "venv", ".mypy_cache", ".pytest_cache", ".idea", ".vscode", "dist", "build", ".tox", ".eggs"]);

export const extensionOf = (name: string) => (name.includes(".") ? name.split(".").pop()!.toLowerCase() : "");

function ignoredPath(path: string): boolean {
  return path.split("/").some((seg) => IGNORED_DIRS.has(seg) || seg.endsWith(".egg-info"));
}

/** Drop the shared top-level folder name (e.g. "project_v1/") so before/after folders line up. */
export function stripCommonRoot(paths: string[]): string[] {
  if (paths.length === 0) return paths;
  const first = paths[0]!.split("/")[0]!;
  if (paths.every((p) => p.includes("/") && p.split("/")[0] === first)) return paths.map((p) => p.slice(first.length + 1));
  return paths;
}

async function readOne(file: File, path: string, maxBytes: number): Promise<UploadedFile | null> {
  if (ignoredPath(path) || !TEXT_EXT.has(extensionOf(file.name))) return null;
  if (file.size > maxBytes) return null;
  const text = await file.text();
  if (text.includes("\u0000")) return null;
  return { path, text };
}

export async function readFileList(list: FileList | File[], maxBytes: number): Promise<ReadResult> {
  const files = Array.from(list);
  const rel = files.map((f) => (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name);
  const hasFolder = rel.some((p) => p.includes("/"));
  const paths = hasFolder ? stripCommonRoot(rel) : rel;
  const out: UploadedFile[] = [];
  let skipped = 0;
  for (let i = 0; i < files.length; i++) {
    const r = await readOne(files[i]!, paths[i]!, maxBytes);
    if (r) out.push(r);
    else skipped++;
  }
  return { files: out, skipped };
}

// --- drag & drop with directory traversal (webkitGetAsEntry)
interface FsEntry {
  isFile: boolean;
  isDirectory: boolean;
  name: string;
  fullPath: string;
  file?: (cb: (f: File) => void, err?: (e: unknown) => void) => void;
  createReader?: () => { readEntries: (cb: (e: FsEntry[]) => void, err?: (e: unknown) => void) => void };
}

async function walk(entry: FsEntry, acc: { file: File; path: string }[]): Promise<void> {
  if (entry.isFile && entry.file) {
    const f = await new Promise<File>((res, rej) => entry.file!(res, rej));
    acc.push({ file: f, path: entry.fullPath.replace(/^\//, "") });
  } else if (entry.isDirectory && entry.createReader) {
    const reader = entry.createReader();
    // readEntries returns results in batches until it yields an empty array.
    for (;;) {
      const batch = await new Promise<FsEntry[]>((res, rej) => reader.readEntries(res, rej));
      if (batch.length === 0) break;
      for (const child of batch) {
        if (!IGNORED_DIRS.has(child.name)) await walk(child, acc);
      }
    }
  }
}

export async function readDataTransfer(dt: DataTransfer, maxBytes: number): Promise<ReadResult> {
  const entries: FsEntry[] = [];
  for (const item of Array.from(dt.items ?? [])) {
    const e = (item as DataTransferItem & { webkitGetAsEntry?: () => FsEntry | null }).webkitGetAsEntry?.();
    if (e) entries.push(e);
  }
  if (entries.length === 0) return readFileList(dt.files, maxBytes);
  const acc: { file: File; path: string }[] = [];
  for (const e of entries) await walk(e, acc);
  const hasFolder = entries.some((e) => e.isDirectory);
  const paths = hasFolder ? stripCommonRoot(acc.map((a) => a.path)) : acc.map((a) => a.path.split("/").pop()!);
  const out: UploadedFile[] = [];
  let skipped = 0;
  for (let i = 0; i < acc.length; i++) {
    const r = await readOne(acc[i]!.file, paths[i]!, maxBytes);
    if (r) out.push(r);
    else skipped++;
  }
  return { files: out, skipped };
}
