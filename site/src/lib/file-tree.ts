export type SkillFileEntry = {
  path: string;
  kind: string;
  previewable: boolean;
  size: number;
};

export type FileTreeFolder = {
  type: 'folder';
  name: string;
  path: string;
  fileCount: number;
  children: FileTreeNode[];
};

export type FileTreeFile = {
  type: 'file';
  name: string;
  path: string;
  kind: string;
  previewable: boolean;
  size: number;
};

export type FileTreeNode = FileTreeFolder | FileTreeFile;

function sortNodes(nodes: FileTreeNode[]): FileTreeNode[] {
  return nodes
    .map(node => (
      node.type === 'folder'
        ? { ...node, children: sortNodes(node.children) }
        : node
    ))
    .sort((a, b) => {
      if (a.type !== b.type) {
        return a.type === 'folder' ? -1 : 1;
      }
      if (a.type === 'file' && b.type === 'file') {
        if (a.name === 'SKILL.md') return -1;
        if (b.name === 'SKILL.md') return 1;
      }
      return a.name.localeCompare(b.name);
    });
}

function countFolderFiles(node: FileTreeNode): number {
  if (node.type === 'file') {
    return 1;
  }
  const total = node.children.reduce((sum, child) => sum + countFolderFiles(child), 0);
  node.fileCount = total;
  return total;
}

export function buildFileTree(files: SkillFileEntry[]): FileTreeNode[] {
  const root: FileTreeNode[] = [];
  const folderMap = new Map<string, FileTreeFolder>();

  for (const file of files) {
    const segments = file.path.split('/').filter(Boolean);
    let currentChildren = root;
    let currentPath = '';

    for (let index = 0; index < segments.length; index += 1) {
      const segment = segments[index];
      const isLast = index === segments.length - 1;
      currentPath = currentPath ? `${currentPath}/${segment}` : segment;

      if (isLast) {
        currentChildren.push({
          type: 'file',
          name: segment,
          path: file.path,
          kind: file.kind,
          previewable: file.previewable,
          size: file.size,
        });
      }
      else {
        let folder = folderMap.get(currentPath);
        if (!folder) {
          folder = {
            type: 'folder',
            name: segment,
            path: currentPath,
            fileCount: 0,
            children: [],
          };
          folderMap.set(currentPath, folder);
          currentChildren.push(folder);
        }
        currentChildren = folder.children;
      }
    }
  }

  const sorted = sortNodes(root);
  for (const node of sorted) {
    countFolderFiles(node);
  }
  return sorted;
}

export function countFolders(nodes: FileTreeNode[]): number {
  let total = 0;
  for (const node of nodes) {
    if (node.type === 'folder') {
      total += 1 + countFolders(node.children);
    }
  }
  return total;
}
