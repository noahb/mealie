import { describe, expect, test, vi } from "vitest";
import { makeIngredientUnit } from "~/tests/factories";
import type { RecipeIngredient } from "~/lib/api/types/recipe";
import { useIngredientTextParser } from "../use-recipe-ingredients";
import { canConvertIngredient } from "../use-unit-conversion";

vi.mock("~/composables/use-locales", () => ({
  useLocales: () => ({ locales: [], locale: { value: "en-US" } }),
}));

const { parseIngredientText, ingredientToParserString } = useIngredientTextParser();

const cup = makeIngredientUnit({ name: "cup", pluralName: "cups", standardUnit: "cup", standardQuantity: 1 });
const spoon = makeIngredientUnit({ name: "tablespoon", abbreviation: "tbsp", useAbbreviation: true });
const gram = makeIngredientUnit({ name: "g", fraction: false });
const flour: RecipeIngredient = {
  quantity: 1,
  unit: cup,
  food: { name: "flour" },
  additionalAmounts: [{ quantity: 2, unit: spoon }],
  equivalents: [{ amounts: [{ quantity: 134, unit: gram }] }],
  note: "sifted",
  originalText: "1 cup flour",
};

describe("multiple measurements", () => {
  test("scales every term, leaving authored amounts and notes intact", () => {
    expect(parseIngredientText(flour, 2, false)).toBe("2 cups + 4 tbsp (268 g) flour sifted");
    expect(parseIngredientText(flour, 0.5, false)).toBe("1/2 cup + 1 tbsp (67 g) flour sifted");
    expect(ingredientToParserString(flour)).toBe("1 cup + 2 tbsp (134 g) flour sifted");
    expect(canConvertIngredient(flour)).toBe(false);
  });

  test("keeps additions within their own equivalent and formats fractions", () => {
    const reversed: RecipeIngredient = {
      quantity: 134,
      unit: gram,
      equivalents: [
        { amounts: [{ quantity: 1, unit: cup }, { quantity: 2, unit: spoon }] },
        { amounts: [{ quantity: 0.134, unit: makeIngredientUnit({ name: "kg", fraction: false }) }] },
      ],
      food: flour.food,
    };
    expect(parseIngredientText(reversed, 2, false)).toBe("268 g (2 cups + 4 tbsp) (0.268 kg) flour");
    expect(parseIngredientText(reversed, 0.5)).toContain("(<sup>1</sup><span>&frasl;</span><sub>2</sub> cup + 1 tbsp)");
  });
});
