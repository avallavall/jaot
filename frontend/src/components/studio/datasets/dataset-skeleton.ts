import type { DslInspectResult } from "@/lib/types";

/**
 * Build the JSON a dataset editor starts from: the model's REAL declarations,
 * with the values the model already carries.
 *
 * A dataset is "the same model with other numbers", so the useful start is the
 * numbers there are. A symbol declared without values is listed empty for the
 * user to fill in: sets `[]`, scalar params `0`, indexed params `{}`.
 *
 * A dataset replaces symbols WHOLE. An inline symbol whose values the server did
 * not send (too many, or a member with a comma in it) is therefore left out:
 * pre-filling it with `[]` would empty it on save. When that leaves nothing,
 * every declared symbol is listed empty, as an explicit override template.
 */
export function buildDatasetSkeleton(inspect: DslInspectResult): string | null {
  if (!inspect.ok) return null;
  const allSets = inspect.sets ?? [];
  const allParams = inspect.params ?? [];
  if (allSets.length === 0 && allParams.length === 0) return null;

  const known = {
    sets: inspect.inline_data?.sets ?? {},
    params: inspect.inline_data?.params ?? {},
  };
  let sets = allSets.filter((s) => !s.has_inline_values || Object.hasOwn(known.sets, s.name));
  let params = allParams.filter(
    (p) => !p.has_inline_values || Object.hasOwn(known.params, p.name),
  );
  if (sets.length === 0 && params.length === 0) {
    sets = allSets;
    params = allParams;
  }

  const skeleton = {
    sets: Object.fromEntries(sets.map((s) => [s.name, known.sets[s.name] ?? []])),
    params: Object.fromEntries(
      params.map((p) => [p.name, known.params[p.name] ?? (p.arity === 0 ? 0 : {})]),
    ),
  };
  return JSON.stringify(skeleton, null, 2);
}
