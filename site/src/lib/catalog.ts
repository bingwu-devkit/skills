import { loadCatalog } from '../../../scripts/site-catalog.mjs';
import { countSkillCategories } from '../../../scripts/skill-categories.mjs';

let catalogPromise: ReturnType<typeof loadCatalog> | null = null;

export function getCachedCatalog() {
  if (!catalogPromise) {
    catalogPromise = loadCatalog();
  }
  return catalogPromise;
}

export async function getFooterSummary() {
  const skills = await getCachedCatalog();
  return {
    totalSkills: skills.length,
    categories: countSkillCategories(skills),
  };
}
