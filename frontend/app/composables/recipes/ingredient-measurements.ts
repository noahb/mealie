import { DECIMAL_PRECISION, FRACTION_DENOMINATORS, MIN_DECIMAL_QUANTITY } from "./measurement-precision";
import { CUSTOMARY_SYSTEMS, STANDARDIZED_UNITS, type UnitSystem } from "./unit-systems";
import type { RecipeIngredient, RecipeIngredientAmount } from "~/lib/api/types/recipe";

type Amount = Pick<RecipeIngredient, "quantity" | "unit">;

// Only the primary amount can carry an upper bound. Moving it into an equivalent would lose that bound.
export function hasQuantityRange(ingredient: RecipeIngredient) {
  return "quantityMax" in ingredient && ingredient.quantityMax != null;
}

export function canSwitchPrimary(ingredient: RecipeIngredient): ingredient is RecipeIngredient & RecipeIngredientAmount {
  return !hasQuantityRange(ingredient) && !!ingredient.unit?.id && (ingredient.quantity ?? 0) > 0;
}

/** Exchange whole measurements. Keep the other equivalents in their original positions. */
export function switchPrimary(ingredient: RecipeIngredient, index: number): RecipeIngredient {
  const selected = ingredient.equivalents?.[index];
  if (!selected || !ingredient.equivalents || !canSwitchPrimary(ingredient)) return ingredient;

  const { unit, quantity, additionalAmounts = [] } = ingredient;
  const [first, ...rest] = selected.amounts;
  const groups = ingredient.equivalents.slice();
  groups[index] = { amounts: [{ quantity, unit }, ...additionalAmounts] };
  return { ...ingredient, ...first, additionalAmounts: rest, equivalents: groups, display: "" };
}

/** Each choice is a complete, unscaled shopping payload. Only the selected choice goes to the server. */
export function shoppingMeasurements(ingredient: RecipeIngredient): RecipeIngredient[] {
  const primary = { ...ingredient, equivalents: [], display: "" };
  const choices: RecipeIngredient[] = [primary];
  for (const { amounts: [first, ...rest] } of ingredient.equivalents ?? []) {
    const choice = { ...primary, ...first, additionalAmounts: rest };
    // The primary's upper bound does not apply to a fixed alternative.
    if ("quantityMax" in choice) {
      delete choice.quantityMax;
    }
    choices.push(choice);
  }
  return choices;
}

// standardUnit is free-form on the wire. Only known units with positive factors can contribute to a sum.
export function resolveConvertible({ unit, quantity }: Amount) {
  const key = unit?.standardUnit;
  const standardQuantity = unit?.standardQuantity;
  if (!key || !Object.hasOwn(STANDARDIZED_UNITS, key)
    || !standardQuantity || !Number.isFinite(standardQuantity) || standardQuantity < 0
    || !quantity || !Number.isFinite(quantity) || quantity < 0) {
    return null;
  }
  return { quantity, standardQuantity, standard: STANDARDIZED_UNITS[key]! };
}

export function matchesSystem(ingredient: RecipeIngredient, system: UnitSystem) {
  const customary = CUSTOMARY_SYSTEMS.includes(system);
  return [ingredient, ...(ingredient.additionalAmounts ?? [])]
    .every(amount => resolveConvertible(amount)?.standard.customary === customary);
}

export function preferredEquivalent(ingredient: RecipeIngredient, system: UnitSystem) {
  return ingredient.equivalents?.findIndex(({ amounts: [first, ...rest] }) =>
    matchesSystem({ ...first, additionalAmounts: rest }, system),
  ) ?? -1;
}

/** Sum only compatible amounts, in grams or millilitres. */
export function measurementTotal(first: Amount, rest: RecipeIngredientAmount[]) {
  const primary = resolveConvertible(first);
  if (!primary) return null;

  const dimension = primary.standard.dimension;
  const firstFactor = primary.standardQuantity * primary.standard.base;
  let magnitude = primary.quantity * firstFactor;
  for (const amount of rest) {
    const extra = resolveConvertible(amount);
    if (!extra || extra.standard.dimension !== dimension) return null;
    magnitude += extra.quantity * extra.standardQuantity * extra.standard.base;
  }

  return Number.isFinite(magnitude) ? { magnitude, dimension, firstFactor } : null;
}

/** Simplify in the author's first unit only if the scaled result fits the recipe formatter exactly. */
function simplifiedQuantity(first: Amount, rest: RecipeIngredientAmount[], scale: number) {
  const total = measurementTotal(first, rest);
  if (!total || !(scale > 0)) return null;

  const value = total.magnitude * scale / total.firstFactor;
  const close = (rounded: number) => rounded > 0 && Math.abs(rounded - value) <= value * 1e-10;
  if (first.unit?.fraction) {
    for (const denominator of FRACTION_DENOMINATORS) {
      const rounded = Math.round(value * denominator) / denominator;
      if (close(rounded)) return rounded / scale;
    }
  }
  else {
    const rounded = Number(value.toPrecision(DECIMAL_PRECISION));
    if (rounded >= MIN_DECIMAL_QUANTITY && close(rounded)) return rounded / scale;
  }
  return null;
}

export function hasCombinableAmounts(ingredient: RecipeIngredient): boolean {
  if (!hasQuantityRange(ingredient) && ingredient.additionalAmounts?.length
    && measurementTotal(ingredient, ingredient.additionalAmounts)) return true;
  return !!ingredient.equivalents?.some(({ amounts: [first, ...rest] }) =>
    rest.length > 0 && measurementTotal(first, rest) !== null,
  );
}

export function simplifyMeasurements(ingredient: RecipeIngredient, scale: number): RecipeIngredient {
  let result = ingredient;
  if (ingredient.additionalAmounts?.length && !hasQuantityRange(ingredient)) {
    const quantity = simplifiedQuantity(ingredient, ingredient.additionalAmounts, scale);
    if (quantity != null) result = { ...ingredient, quantity, additionalAmounts: [] };
  }

  if (ingredient.equivalents?.some(group => group.amounts.length > 1)) {
    result = {
      ...result,
      equivalents: ingredient.equivalents.map((group) => {
        const [first, ...rest] = group.amounts;
        const quantity = rest.length ? simplifiedQuantity(first, rest, scale) : null;
        return quantity == null ? group : { amounts: [{ ...first, quantity }] };
      }),
    };
  }
  if (result !== ingredient && result.equivalents?.length) {
    // A simplified sum can be identical to a single amount the author also supplied.
    const seen = new Set<string>();
    if (!result.additionalAmounts?.length && !hasQuantityRange(result)) {
      seen.add(`${result.unit?.id}:${result.quantity}`);
    }
    result.equivalents = result.equivalents.filter(({ amounts }) => {
      if (amounts.length !== 1) return true;
      const key = `${amounts[0].unit.id}:${amounts[0].quantity}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });
  }
  return result;
}
