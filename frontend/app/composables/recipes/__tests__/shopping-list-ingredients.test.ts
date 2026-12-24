import { describe, expect, test } from "vitest";
import { shoppingListRecipeSections } from "../shopping-list-ingredients";
import type { RecipeDraft, RecipeIngredient } from "~/lib/api/types/recipe";

const sauce = {
  id: "sauce",
  name: "Sauce",
  recipeIngredient: [
    { food: { name: "tomato" } },
    { food: { name: "basil" }, optional: true },
    { food: { name: "salt", householdsWithIngredientFood: ["home"] } },
  ],
};
function parent(id: string, optional: boolean, quantity: number, referencedRecipe: RecipeDraft = sauce) {
  return { id, name: id, recipeIngredient: [{ referencedRecipe, quantity, optional }] };
}

function buildIngredient(ingredient: RecipeIngredient, parentOptional: boolean) {
  return { ingredient, parentOptional };
}

describe("shopping list recipe sections", () => {
  test("uses the upper batch count of a linked recipe", () => {
    const recipe = { id: "pasta", recipeIngredient: [{ referencedRecipe: sauce, quantity: 1, quantityMax: 2 }] };
    const sections = shoppingListRecipeSections([{ recipe, scale: 2 }], buildIngredient);
    expect(sections.find(section => section.recipeId === sauce.id)?.recipeScale).toBe(4);
  });

  test.each([true, false])("keeps required and optional portions separate (optional first: %s)", (optionalFirst) => {
    const recipes = [
      { recipe: parent("pasta", false, 2), scale: 3 },
      { recipe: parent("soup", false, 1), scale: 1 },
      { recipe: parent("pizza", true, 1), scale: 2 },
    ];
    const sections = shoppingListRecipeSections(optionalFirst ? recipes.reverse() : recipes, buildIngredient)
      .filter(section => section.recipeId === sauce.id);
    expect(sections).toHaveLength(2);
    const required = sections.find(section => !section.optional);
    const optional = sections.find(section => section.optional);
    expect(required?.recipeScale).toBe(7);
    expect(required?.ingredients.map(row => row.parentOptional)).toEqual([false, false, false]);
    expect(optional?.recipeScale).toBe(2);
    expect(optional?.ingredients.map(row => row.parentOptional)).toEqual([true, true, true]);
  });

  test("propagates the optional flag and every ancestor scale through nested recipes", () => {
    const filling = parent("filling", false, 2);
    const wrap = parent("wrap", false, 3, filling);
    const platter = parent("platter", true, 4, wrap);
    const sections = shoppingListRecipeSections([{ recipe: platter, scale: 2 }], buildIngredient);
    const nested = sections.find(section => section.recipeId === sauce.id);
    expect(nested?.optional).toBe(true);
    expect(nested?.recipeScale).toBe(48);
    expect(nested?.ingredients.every(row => row.parentOptional)).toBe(true);
  });
});
