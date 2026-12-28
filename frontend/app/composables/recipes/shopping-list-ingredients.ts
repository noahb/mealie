import type { RecipeDraft, RecipeIngredient } from "~/lib/api/types/recipe";

type Recipe = Pick<RecipeDraft, "id" | "name" | "recipeIngredient">;

export function shoppingListPreview(ingredient: RecipeIngredient): RecipeIngredient {
  return ingredient.quantityMax == null
    ? ingredient
    : { ...ingredient, quantity: ingredient.quantityMax, quantityMax: null };
}

interface RecipeSection<T> {
  recipeId: string;
  recipeName: string;
  recipeScale: number;
  optional: boolean;
  parentRecipe?: Pick<RecipeDraft, "name">;
  ingredients: T[];
}

/** Keep optional portions separate so the user can select them without changing the required quantity. */
export function shoppingListRecipeSections<T>(
  recipes: { recipe: Recipe; scale: number }[],
  buildIngredient: (ingredient: RecipeIngredient, parentOptional: boolean) => T,
) {
  const sections = new Map<string, RecipeSection<T>>();

  function addRecipe(
    recipe: Recipe,
    scale: number,
    optional = false,
    parentRecipe?: Pick<RecipeDraft, "name">,
  ) {
    if (!recipe.id || !recipe.recipeIngredient?.length) {
      return;
    }

    const key = `${recipe.id}:${optional}`;
    const existing = sections.get(key);
    if (existing) {
      existing.recipeScale += scale;
      if (existing.parentRecipe?.name !== parentRecipe?.name) {
        existing.parentRecipe = undefined;
      }
    }
    else {
      const ingredients = recipe.recipeIngredient
        .filter(ing => !ing.referencedRecipe)
        .map(ing => buildIngredient(ing, optional));
      sections.set(key, {
        recipeId: recipe.id,
        recipeName: recipe.name || "",
        recipeScale: scale,
        optional,
        parentRecipe,
        ingredients,
      });
    }

    // Each occurrence also contributes its scale to all descendants.
    for (const ingredient of recipe.recipeIngredient) {
      if (ingredient.referencedRecipe) {
        addRecipe(ingredient.referencedRecipe, scale * (ingredient.quantityMax ?? (ingredient.quantity || 1)), optional || !!ingredient.optional, recipe);
      }
    }
  }

  for (const { recipe, scale } of recipes) {
    addRecipe(recipe, scale);
  }
  return [...sections.values()];
}
