import path from 'node:path';

import { marked, Renderer, type Token } from 'marked';
import sanitizeHtml from 'sanitize-html';
import { bundledLanguages, codeToHtml } from 'shiki';

import { fileHref, rawFileHref } from './paths';

type RenderOptions = {
  skillName: string;
  currentPath: string;
  filePaths: Set<string>;
};

export type TocItem = {
  depth: number;
  id: string;
  text: string;
};

const SHIKI_THEMES = {
  light: 'github-light-default',
  dark: 'github-dark-default',
} as const;

const EXTENSION_LANGUAGE_MAP: Record<string, string> = {
  '.cjs': 'javascript',
  '.css': 'css',
  '.csv': 'csv',
  '.html': 'html',
  '.ini': 'ini',
  '.js': 'javascript',
  '.json': 'json',
  '.jsx': 'jsx',
  '.md': 'markdown',
  '.mjs': 'javascript',
  '.ps1': 'powershell',
  '.py': 'python',
  '.sh': 'bash',
  '.sql': 'sql',
  '.toml': 'toml',
  '.ts': 'typescript',
  '.tsx': 'tsx',
  '.xml': 'xml',
  '.yaml': 'yaml',
  '.yml': 'yaml',
};

const HEX_COLOR_PATTERN = /^#[\da-f]{3,8}$/i;

function slugify(value: string, seen: Map<string, number>): string {
  const base = value
    .toLowerCase()
    .trim()
    .replace(/<[^>]+>/g, '')
    .replace(/[^\p{L}\p{N}\s-]/gu, '')
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-') || 'section';
  const count = seen.get(base) ?? 0;
  seen.set(base, count + 1);
  return count === 0 ? base : `${base}-${count}`;
}

function isExternal(href: string): boolean {
  return /^(?:[a-z]+:|\/\/)/i.test(href);
}

function normalizeLanguage(rawLang: string | undefined): string {
  return rawLang?.trim().split(/\s+/, 1)[0].toLowerCase() ?? '';
}

function escapeAttribute(value: string): string {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('"', '&quot;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;');
}

function escapeHtml(value: string): string {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

function sanitizeRenderedHtml(rawHtml: string): string {
  return sanitizeHtml(rawHtml, {
    allowedTags: [
      ...sanitizeHtml.defaults.allowedTags,
      'details', 'summary', 'img', 'kbd', 'table', 'thead', 'tbody', 'tfoot',
      'tr', 'th', 'td', 'del', 'input', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    ],
    allowedAttributes: {
      ...sanitizeHtml.defaults.allowedAttributes,
      '*': ['id', 'class'],
      a: ['href', 'name', 'target', 'rel', 'title', 'aria-label'],
      ol: ['start'],
      li: ['value'],
      img: ['src', 'alt', 'title', 'width', 'height', 'loading'],
      input: ['type', 'checked', 'disabled'],
      code: ['class'],
      pre: ['class', 'style', 'tabindex', 'data-code-lang'],
      span: ['class', 'style'],
    },
    allowedStyles: {
      pre: {
        color: [HEX_COLOR_PATTERN],
        'background-color': [HEX_COLOR_PATTERN],
        '--shiki-light': [HEX_COLOR_PATTERN],
        '--shiki-dark': [HEX_COLOR_PATTERN],
        '--shiki-light-bg': [HEX_COLOR_PATTERN],
        '--shiki-dark-bg': [HEX_COLOR_PATTERN],
      },
      span: {
        color: [HEX_COLOR_PATTERN],
        '--shiki-light': [HEX_COLOR_PATTERN],
        '--shiki-dark': [HEX_COLOR_PATTERN],
        'font-style': [/^italic$/],
        'font-weight': [/^bold$/],
        'text-decoration': [/^underline$/],
        '--shiki-light-font-style': [/^italic$/],
        '--shiki-dark-font-style': [/^italic$/],
        '--shiki-light-font-weight': [/^bold$/],
        '--shiki-dark-font-weight': [/^bold$/],
        '--shiki-light-text-decoration': [/^underline$/],
        '--shiki-dark-text-decoration': [/^underline$/],
      },
    },
    allowedSchemes: ['http', 'https', 'mailto'],
    allowedSchemesByTag: {
      img: ['http', 'https'],
    },
    transformTags: {
      a: (_tagName, attribs) => {
        const external = isExternal(attribs.href ?? '');
        return {
          tagName: 'a',
          attribs: external
            ? { ...attribs, target: '_blank', rel: 'noreferrer' }
            : attribs,
        };
      },
      img: (_tagName, attribs) => ({
        tagName: 'img',
        attribs: { ...attribs, loading: 'lazy' },
      }),
    },
  });
}

export function languageFromPath(filePath: string): string {
  const extension = path.posix.extname(filePath).toLowerCase();
  return EXTENSION_LANGUAGE_MAP[extension] ?? '';
}

export async function highlightCode(source: string, rawLanguage: string): Promise<string | null> {
  const language = normalizeLanguage(rawLanguage);
  if (!language || !Object.hasOwn(bundledLanguages, language)) {
    return null;
  }

  const rawHtml = await codeToHtml(source, {
    lang: language,
    themes: SHIKI_THEMES,
    defaultColor: false,
  });

  const tagged = rawHtml.replace('<pre ', `<pre data-code-lang="${escapeAttribute(language)}" `);
  return sanitizeRenderedHtml(tagged);
}

export async function highlightSourceFile(source: string, filePath: string): Promise<{ html: string; language: string; lineCount: number }> {
  const language = languageFromPath(filePath);
  const normalized = source.replace(/\r\n/g, '\n');
  const lines = normalized.split('\n');
  const lineCount = lines.length;

  const highlighted = await highlightCode(normalized, language);
  if (highlighted) {
    return { html: highlighted, language, lineCount };
  }

  const plainLines = lines
    .map(line => `<span class="line">${escapeHtml(line)}</span>`)
    .join('\n');
  const langAttr = language ? ` data-code-lang="${escapeAttribute(language)}"` : '';
  return {
    html: `<pre class="source-plain"${langAttr} tabindex="0"><code>${plainLines}</code></pre>`,
    language: language || 'text',
    lineCount,
  };
}

export async function renderMarkdown(markdown: string, options: RenderOptions): Promise<{ html: string; toc: TocItem[] }> {
  const toc: TocItem[] = [];
  const seenSlugs = new Map<string, number>();
  const currentDirectory = path.posix.dirname(options.currentPath);
  const tokens = marked.lexer(markdown, { gfm: true });
  const highlightedCode = new Map<Token, string>();

  await Promise.all(marked.walkTokens(tokens, token => {
    if (token.type === 'code') {
      const language = normalizeLanguage(token.lang);
      if (Object.hasOwn(bundledLanguages, language)) {
        return codeToHtml(token.text, {
          lang: language,
          themes: SHIKI_THEMES,
          defaultColor: false,
        }).then(html => {
          highlightedCode.set(
            token,
            html.replace('<pre ', `<pre data-code-lang="${escapeAttribute(language)}" `),
          );
        });
      }
      return;
    }

    if ((token.type !== 'link' && token.type !== 'image') || !('href' in token)) {
      return;
    }

    const href = String(token.href);
    if (!href || href.startsWith('#') || isExternal(href)) {
      return;
    }

    const [pathname, fragment] = href.split('#', 2);
    const resolvedPath = path.posix.normalize(path.posix.join(currentDirectory, pathname));
    if (resolvedPath === '..' || resolvedPath.startsWith('../') || !options.filePaths.has(resolvedPath)) {
      return;
    }

    token.href = token.type === 'image'
      ? rawFileHref(options.skillName, resolvedPath)
      : fileHref(options.skillName, `${resolvedPath}${fragment ? `#${fragment}` : ''}`);
  }));

  const renderer = new Renderer();
  const renderPlainCode = renderer.code.bind(renderer);
  renderer.code = token => {
    const highlighted = highlightedCode.get(token);
    if (highlighted) {
      return highlighted;
    }
    const language = normalizeLanguage(token.lang);
    const plain = renderPlainCode(token);
    if (language && /^[\w.+-]+$/.test(language)) {
      return plain.replace('<pre>', `<pre data-code-lang="${escapeAttribute(language)}">`);
    }
    return plain;
  };
  renderer.heading = function ({ tokens: headingTokens, depth }) {
    const text = this.parser.parseInline(headingTokens);
    const plainText = text.replace(/<[^>]+>/g, '');
    const id = slugify(plainText, seenSlugs);
    toc.push({ depth, id, text: plainText });
    return `<h${depth} id="${id}">${text}<a class="heading-anchor" href="#${id}" aria-label="链接到 ${escapeAttribute(plainText)}">#</a></h${depth}>`;
  };

  const rendered = marked.parser(tokens, { renderer, gfm: true });
  const html = sanitizeRenderedHtml(String(rendered));

  return { html, toc };
}
