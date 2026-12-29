import { beforeEach, describe, expect, test, vi } from "vitest";
import { makeIngredientUnit } from "~/tests/factories";
import { makeWrapper } from "~/tests/utils";
import type { RecipeIngredient } from "~/lib/api/types/recipe";
import { useShoppingListPreferences } from "~/composables/use-users/preferences";
import { canSwitchPrimary, matchesSystem, shoppingMeasurements, switchPrimary } from "../ingredient-measurements";
import { useIngredientTextParser } from "../use-recipe-ingredients";
import { canConvertIngredient, useUnitConversion } from "../use-unit-conversion";
import { useUnitSystem } from "../use-unit-system";

vi.mock("~/composables/use-locales", () => ({
  useLocales: () => ({ locales: [], locale: { value: "en-US" } }),
}));

const { convertIngredient } = makeWrapper(() => useUnitConversion());
const { parseIngredientText } = useIngredientTextParser();

function unit(name: string, standardUnit: string, standardQuantity = 1, fraction = true) {
  return makeIngredientUnit({ name, id: name, standardUnit, standardQuantity, fraction });
}
const cup = unit("cup", "cup");
const tbsp = unit("tbsp", "fluid_ounce", 0.5);
const tsp = unit("tsp", "fluid_ounce", 1 / 6);
const gram = unit("g", "gram", 1, false);
const oz = unit("oz", "ounce");
const pinch = makeIngredientUnit({ name: "pinch" });
const flour: RecipeIngredient = {
  quantity: 1,
  unit: cup,
  additionalAmounts: [{ quantity: 2, unit: tbsp }],
  equivalents: [
    { amounts: [{ quantity: 134, unit: gram }] },
    { amounts: [{ quantity: 4.75, unit: oz }] },
  ],
  referenceId: "flour",
  food: { name: "flour" },
  note: "sifted",
  substitutions: [{ note: "or starch" }],
  originalText: "1 cup + 2 tbsp (134 g) flour",
};
const mixed: RecipeIngredient = { quantity: 1, unit: tbsp, additionalAmounts: [{ quantity: 1, unit: tsp }] };

describe("measurement preferences", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  test("switches full groups, retaining the other equivalents and the ingredient metadata", () => {
    const original = structuredClone(flour);
    const result = switchPrimary(flour, 1);
    expect(result.unit).toBe(oz);
    expect(result.additionalAmounts).toEqual([]);
    expect(result.equivalents?.[0]).toBe(flour.equivalents?.[0]);
    expect(result.equivalents?.[1]?.amounts.map(a => a.quantity)).toEqual([1, 2]);
    expect(switchPrimary(result, 1)).toMatchObject(original);
    expect(flour).toEqual(original);
  });

  test("only a saved unit and a positive primary quantity can move into an equivalent", () => {
    for (const input of [{ ...flour, quantity: 0 }, { ...flour, unit: { name: "cup" } }, { ...flour, unit: null }]) {
      expect(canSwitchPrimary(input)).toBe(false);
      expect(switchPrimary(input, 0)).toBe(input);
    }
    expect(switchPrimary(flour, 5)).toBe(flour);
  });

  test("prefers an authored total, even across dimensions, without calculating a density", () => {
    expect(canConvertIngredient(flour)).toBe(true);
    expect(convertIngredient(flour, "us")).toBe(flour);
    const metric = convertIngredient(flour, "metric", 2);
    expect(parseIngredientText(metric, 2, false)).toBe("268 g (2 cup + 4 tbsp) (9 1/2 oz) flour sifted");
    expect(metric.referenceId).toBe(flour.referenceId);
    expect(parseIngredientText(convertIngredient(metric, "us"), 1, false)).toBe("1 cup + 2 tbsp (134 g) (4 3/4 oz) flour sifted");
  });

  test("converts a complete mixed measurement with the same rounding as a single total", () => {
    const input = { ...flour, equivalents: [flour.equivalents![1]!] };
    const converted = convertIngredient(input, "metric", 4);
    const total = convertIngredient({ quantity: 1.125, unit: cup }, "metric", 4);
    expect(converted.quantity).toBe(total.quantity);
    expect(converted.unit).toEqual(total.unit);
    expect(converted.additionalAmounts).toEqual([]);
    expect(converted.equivalents).toEqual(input.equivalents);
  });

  test("never adds unknown or incompatible amounts or converts just the first term", () => {
    for (const other of [pinch, gram, unit("bad", "constructor"), unit("invalid", "cup", -1)]) {
      const input = { ...mixed, additionalAmounts: [{ quantity: 2, unit: other }] };
      expect(canConvertIngredient(input)).toBe(false);
      expect(convertIngredient(input, "metric", 2, true)).toBe(input);
    }
  });

  test("simplifies at display scale only when the result fits the original unit", () => {
    expect(convertIngredient(mixed, null, 3)).toBe(mixed);
    const simplified = convertIngredient(mixed, null, 3, true);
    expect(parseIngredientText(simplified, 3, false)).toBe("4 tbsp");
    expect(parseIngredientText(mixed, 3, false)).toBe("3 tbsp + 3 tsp");
    const uneven = { ...mixed, unit: cup };
    expect(convertIngredient(uneven, null, 1, true)).toBe(uneven);
    const reversed = switchPrimary(flour, 0);
    const simple = convertIngredient(reversed, "metric", 2, true);
    expect(parseIngredientText(simple, 2, false)).toBe("268 g (2 1/4 cup) (9 1/2 oz) flour sifted");
  });

  test("hides a duplicate created by simplification without removing the authored group", () => {
    const input: RecipeIngredient = {
      ...mixed,
      additionalAmounts: [{ quantity: 3, unit: tsp }],
      equivalents: [{ amounts: [{ quantity: 2, unit: tbsp }] }],
    };
    const result = convertIngredient(input, null, 1, true);
    expect(parseIngredientText(result, 1, false)).toBe("2 tbsp");
    expect(input.equivalents).toHaveLength(1);
  });

  test("builds single unscaled shopping choices and matches the entire group", () => {
    const input = switchPrimary(flour, 0);
    const choices = shoppingMeasurements(input);
    expect(choices).toHaveLength(3);
    expect(choices.every(choice => !choice.equivalents?.length)).toBe(true);
    expect(choices.find(choice => matchesSystem(choice, "metric"))?.quantity).toBe(134);
    const customary = choices.find(choice => matchesSystem(choice, "us"))!;
    expect(customary.quantity).toBe(1);
    expect(customary.additionalAmounts?.[0]?.quantity).toBe(2);
    expect(parseIngredientText(customary, 2, false)).toBe("2 cup + 4 tbsp flour sifted");
    expect(matchesSystem({ ...customary, unit: gram }, "us")).toBe(false);
    expect(matchesSystem({ ...customary, unit: gram }, "metric")).toBe(false);
    expect(input.equivalents).toHaveLength(2);
  });

  test("loads old preferences and persists independent shopping and display choices", async () => {
    localStorage.setItem("recipe-unit-system-preferences", JSON.stringify({ unitSystem: "us" }));
    localStorage.setItem("shopping-list-preferences", JSON.stringify({ viewAllLists: true }));
    const display = useUnitSystem();
    const shopping = useShoppingListPreferences();
    expect(display.simplify.value).toBe(false);
    expect(shopping.value).toEqual({ viewAllLists: true, measurement: "primary" });
    display.simplify.value = true;
    shopping.value.measurement = "metric";
    await nextTick();
    expect(useUnitSystem().simplify.value).toBe(true);
    expect(useShoppingListPreferences().value.measurement).toBe("metric");
    display.showAsWritten();
    expect(display.simplify.value).toBe(false);
    expect(display.isConverting.value).toBe(false);
    expect(shopping.value.measurement).toBe("metric");
  });
});

test("preserves primary ranges and optional state, keeping fixed alternatives independent", () => {
  const ranged: RecipeIngredient = { ...flour, quantityMax: 2, optional: true };
  expect(switchPrimary(ranged, 0)).toBe(ranged);
  expect(convertIngredient(ranged, "metric", 2, true)).toBe(ranged);
  expect(parseIngredientText(ranged, 2, false)).toContain("2–4 cup + 4 tbsp (268 g)");
  const choices = shoppingMeasurements(ranged);
  expect(choices[0]?.quantityMax).toBe(2);
  expect(choices[1]?.quantityMax).toBeUndefined();
  expect(choices[1]?.quantity).toBe(134);
  expect(choices[1]?.optional).toBe(true);
});
