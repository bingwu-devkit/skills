import { describe, expect, it } from 'vitest';

import { buildFileTree, countFolders } from '../../site/src/lib/file-tree.ts';

describe('buildFileTree', () => {
  it('groups nested paths into sorted folders and prioritizes SKILL.md at root', () => {
    const tree = buildFileTree([
      { path: 'scripts/run.mjs', kind: 'text', previewable: true, size: 120 },
      { path: 'README.md', kind: 'markdown', previewable: true, size: 200 },
      { path: 'SKILL.md', kind: 'markdown', previewable: true, size: 500 },
      { path: 'references/guide.md', kind: 'markdown', previewable: true, size: 300 },
      { path: 'references/deep/note.md', kind: 'markdown', previewable: true, size: 80 },
    ]);

    expect(tree.map(node => node.name)).toEqual(['references', 'scripts', 'SKILL.md', 'README.md']);
    expect(countFolders(tree)).toBe(3);

    const references = tree[0];
    expect(references.type).toBe('folder');
    expect(references.fileCount).toBe(2);
    expect(references.children.map(node => node.name)).toEqual(['deep', 'guide.md']);
  });
});
