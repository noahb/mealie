import { computed } from "vue";
import { useFoodName } from "./use-recipe-ingredients";
import type { IngredientFoodOut, IngredientFoodSubstitution, RecipeIngredient } from "~/lib/api/types/recipe";

// the food is typed as a read-or-create union because either shape is accepted on input;
// an ingredient that came back from the API always carries the read shape
function foodSubstitutionsOf(ingredient: RecipeIngredient): IngredientFoodSubstitution[] {
  const food = ingredient.food as IngredientFoodOut | null | undefined;
  return food?.substitutions || [];
}

/**
 * The name a substitute food shows under, inflected to match the line it stands in for: a
 * substitution for "2 onions" reads "shallots", not "shallot".
 */
export function substitutionFoodName(substitution: IngredientFoodSubstitution, usePluralFood = false): string {
  return useFoodName(substitution.substituteFood || undefined, usePluralFood);
}

/**
 * Splits an ingredient's substitutions into the two tiers the UI shows separately: the ones
 * this recipe declares for this line, and the ones the food carries everywhere it is used.
 *
 * Both tiers have the same {substituteFood, note} shape, so callers can render them alike.
 */
export function useIngredientSubstitutions(ingredient: () => RecipeIngredient) {
  const recipeSubstitutions = computed(() => ingredient().substitutions || []);
  const foodSubstitutions = computed(() => foodSubstitutionsOf(ingredient()));
  const hasSubstitutions = computed(() => !!recipeSubstitutions.value.length || !!foodSubstitutions.value.length);

  return { recipeSubstitutions, foodSubstitutions, hasSubstitutions };
}

/**
 * Formats one substitution entry as display text, matching how it appears in pickers and summaries.
 */
export function substitutionOptionLabel(substitution: IngredientFoodSubstitution, usePluralFood = false): string {
  const food = substitutionFoodName(substitution, usePluralFood);
  if (food && substitution.note) {
    return `${food} (${substitution.note})`;
  }
  return food || substitution.note || "";
}

/**
 * Flattens both tiers (recipe-level first, then food-level) and drops duplicate substitute foods
 * while preserving order.
 */
export function allIngredientSubstitutions(ingredient: RecipeIngredient): IngredientFoodSubstitution[] {
  const combined: IngredientFoodSubstitution[] = [];
  const seenFoodIds = new Set<string>();

  for (const substitution of [...(ingredient.substitutions || []), ...foodSubstitutionsOf(ingredient)]) {
    const foodId = substitution.substituteFood?.id || substitution.substituteFoodId;
    if (!foodId && !substitution.note) {
      continue;
    }
    if (foodId) {
      if (seenFoodIds.has(foodId)) {
        continue;
      }
      seenFoodIds.add(foodId);
    }
    combined.push(substitution);
  }

  return combined;
}

/**
 * Returns the first food-backed substitution that the household has on hand.
 * Checks recipe-level substitutions only by default so generic food-level fallbacks
 * do not auto-uncheck ingredients in unrelated recipes.
 */
export function findOnHandSubstituteFood(
  ingredient: RecipeIngredient,
  householdSlug: string,
  foodsById: ReadonlyMap<string, IngredientFoodOut>,
  includeFoodLevel = false,
): IngredientFoodOut | null {
  if (!householdSlug) {
    return null;
  }

  const candidates = includeFoodLevel
    ? allIngredientSubstitutions(ingredient)
    : (ingredient.substitutions || []);

  for (const substitution of candidates) {
    const foodId = substitution.substituteFood?.id || substitution.substituteFoodId;
    if (!foodId) {
      continue;
    }
    const food = foodsById.get(foodId);
    if (food?.householdsWithIngredientFood?.includes(householdSlug)) {
      return food;
    }
  }

  return null;
}

/**
 * Builds the RecipeIngredient payload sent to the shopping list when the user selects a substitution
 * instead of the primary ingredient.
 */
export function buildSubstitutedIngredient(
  ingredient: RecipeIngredient,
  substitution: IngredientFoodSubstitution,
  foodsById: ReadonlyMap<string, IngredientFoodOut>,
): RecipeIngredient {
  const foodId = substitution.substituteFood?.id || substitution.substituteFoodId;
  if (foodId) {
    const resolvedFood = foodsById.get(foodId) || (substitution.substituteFood
      ? { id: substitution.substituteFood.id, name: substitution.substituteFood.name, pluralName: substitution.substituteFood.pluralName }
      : null);
    const noteParts = [ingredient.note, substitution.note].map(part => part?.trim()).filter(Boolean);

    return {
      ...ingredient,
      food: resolvedFood,
      note: noteParts.join(", "),
      substitutions: [],
    };
  }

  return {
    ...ingredient,
    food: null,
    unit: null,
    quantity: 0,
    quantityMax: null,
    additionalAmounts: [],
    equivalents: [],
    note: substitution.note || "",
    substitutions: [],
  };
}

/**
 * Both tiers flattened into one line, recipe-level first, for surfaces that have no room for
 * the two-section treatment and nothing to click -- print, above all.
 *
 * Returns "" when there are none, which is also the "don't render a line" signal.
 */
export function ingredientSubstitutionSummary(ingredient: RecipeIngredient, usePluralFood = false): string {
  return [...(ingredient.substitutions || []), ...foodSubstitutionsOf(ingredient)]
    .map(substitution => substitutionOptionLabel(substitution, usePluralFood))
    .filter(Boolean)
    .join(", ");
}
