export type SearchEntry = {
  name: string;
  category: string;
  categoryLabel: string;
  description: string;
  updatedAt: string | null;
  source: string;
  filePaths: string[];
  text: string;
};

let cachedIndexPromise: Promise<SearchEntry[]> | null = null;

export function loadSearchIndex(base: string): Promise<SearchEntry[]> {
  const normalizedBase = base.endsWith('/') ? base : `${base}/`;
  cachedIndexPromise ??= fetch(`${normalizedBase}search-index.json`)
    .then(response => {
      if (!response.ok) {
        throw new Error('搜索索引加载失败');
      }
      return response.json() as Promise<SearchEntry[]>;
    })
    .catch(error => {
      cachedIndexPromise = null;
      throw error;
    });
  return cachedIndexPromise;
}

export function normalizeQuery(value: string): string {
  return value.toLocaleLowerCase('zh-CN');
}

export function parseSearchTerms(query: string): string[] {
  return normalizeQuery(query).trim().split(/\s+/).filter(Boolean);
}

export function scoreSearchEntry(entry: SearchEntry, terms: string[]): number {
  const name = normalizeQuery(entry.name);
  const category = normalizeQuery(entry.categoryLabel);
  const description = normalizeQuery(entry.description);
  const paths = normalizeQuery(entry.filePaths.join(' '));
  const text = normalizeQuery(entry.text);
  let total = 0;

  for (const term of terms) {
    if (
      !text.includes(term)
      && !paths.includes(term)
      && !description.includes(term)
      && !category.includes(term)
      && !name.includes(term)
    ) {
      return -1;
    }
    if (name === term) total += 100;
    else if (name.startsWith(term)) total += 60;
    else if (name.includes(term)) total += 40;
    if (category.includes(term)) total += 22;
    if (description.includes(term)) total += 18;
    if (paths.includes(term)) total += 10;
    if (text.includes(term)) total += 4;
  }

  return total;
}

export function extractExcerpt(entry: SearchEntry, terms: string[], maxBefore = 42, maxAfter = 110): string {
  const source = `${entry.description} · ${entry.filePaths.join(' · ')} · ${entry.text}`
    .replace(/\s+/g, ' ')
    .trim();
  const lower = normalizeQuery(source);
  const positions = terms
    .map(term => lower.indexOf(term))
    .filter(position => position >= 0);
  const hit = positions.length > 0 ? Math.min(...positions) : 0;
  const start = Math.max(0, hit - maxBefore);
  const end = Math.min(source.length, hit + maxAfter);
  return `${start > 0 ? '…' : ''}${source.slice(start, end)}${end < source.length ? '…' : ''}`;
}

export function renderHighlightedText(container: HTMLElement, text: string, terms: string[]): void {
  container.replaceChildren();
  if (!text) return;
  if (terms.length === 0) {
    container.textContent = text;
    return;
  }

  const lower = normalizeQuery(text);
  const ranges: Array<[number, number]> = [];
  for (const term of terms) {
    if (!term) continue;
    let cursor = 0;
    while (cursor < lower.length) {
      const idx = lower.indexOf(term, cursor);
      if (idx === -1) break;
      ranges.push([idx, idx + term.length]);
      cursor = idx + term.length;
    }
  }

  if (ranges.length === 0) {
    container.textContent = text;
    return;
  }

  ranges.sort((a, b) => a[0] - b[0] || b[1] - a[1]);
  const merged: Array<[number, number]> = [];
  for (const range of ranges) {
    const previous = merged.at(-1);
    if (!previous || range[0] > previous[1]) {
      merged.push([...range]);
    }
    else if (range[1] > previous[1]) {
      previous[1] = range[1];
    }
  }

  let offset = 0;
  for (const [start, end] of merged) {
    if (start > offset) {
      container.append(document.createTextNode(text.slice(offset, start)));
    }
    const mark = document.createElement('mark');
    mark.textContent = text.slice(start, end);
    container.append(mark);
    offset = end;
  }
  if (offset < text.length) {
    container.append(document.createTextNode(text.slice(offset)));
  }
}
