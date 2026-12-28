import { DECIMAL_PRECISION, MIN_DECIMAL_QUANTITY } from "./measurement-precision";
import { useFraction } from "./use-fraction";
import { useLocales } from "../use-locales";
import type { IngredientFoodCreate, IngredientUnitCreate, IngredientFoodOut, IngredientFoodSummary, IngredientUnitOut, RecipeDraft, RecipeIngredient } from "~/lib/api/types/recipe";

const { frac } = useFraction();

const FRAC_MIN_DENOM = 10;

export function useFoodName(food: IngredientFoodCreate | IngredientFoodOut | IngredientFoodSummary | undefined, usePlural: boolean) {
  if (!food) {
    return "";
  }

  return (usePlural ? food.pluralName || food.name : food.name) || "";
}

function useUnitName(unit: IngredientUnitCreate | IngredientUnitOut | undefined, usePlural: boolean) {
  if (!unit) {
    return "";
  }

  let returnVal = "";
  if (unit.useAbbreviation) {
    returnVal = (usePlural ? unit.pluralAbbreviation || unit.abbreviation : unit.abbreviation) || "";
  }

  if (!returnVal) {
    returnVal = (usePlural ? unit.pluralName || unit.name : unit.name) || "";
  }

  return returnVal;
}

function useRecipeLink(recipe: RecipeDraft | undefined, groupSlug: string | undefined): string | undefined {
  if (!(recipe && recipe.slug && recipe.name && groupSlug)) {
    return undefined;
  }

  return `<a href="/g/${encodeURIComponent(groupSlug)}/r/${encodeURIComponent(recipe.slug)}">${recipe.name}</a>`;
}

type ParsedIngredientText = {
  quantity?: string;
  unit?: string;
  measurements?: string;
  name?: string;
  note?: string;

  /**
   * If the ingredient is a linked recipe, an HTML link to the referenced recipe, otherwise undefined.
   */
  recipeLink?: string;
};

function shouldUsePluralFood(quantity: number, hasUnit: boolean, pluralFoodHandling: string): boolean {
  if (quantity && quantity <= 1) {
    return false;
  }

  switch (pluralFoodHandling) {
    case "always":
      return true;
    case "without-unit":
      return !(quantity && hasUnit);
    case "never":
      return false;

    default:
      // same as without-unit
      return !(quantity && hasUnit);
  }
}

/**
 * The current locale's food pluralization rule, applied to one ingredient line. Anything that
 * renders a food in place of that line's food -- a substitution, above all -- inflects with it,
 * so the rule lives here rather than inside the text parser alone.
 */
export function useFoodPlurality() {
  const { locales, locale } = useLocales();

  function shouldPluralizeFood(ingredient: RecipeIngredient, scale = 1): boolean {
    const pluralFoodHandling = locales.find(lc => lc.value === locale.value)?.pluralFoodHandling || "without-unit";
    return shouldUsePluralFood((ingredient.quantityMax ?? ingredient.quantity ?? 0) * scale, !!ingredient.unit, pluralFoodHandling);
  }

  return { shouldPluralizeFood };
}

export function useIngredientTextParser() {
  const { shouldPluralizeFood } = useFoodPlurality();

  function useParsedIngredientText(ingredient: RecipeIngredient, scale = 1, includeFormating = true, groupSlug?: string): ParsedIngredientText {
    const { quantity, quantityMax, food, unit, note, referencedRecipe } = ingredient;
    const upper = (quantityMax ?? quantity ?? 0) * scale;
    const usePluralUnit = quantity !== undefined && (upper > 1 || upper === 0);
    const usePluralFood = shouldPluralizeFood(ingredient, scale);

    function formatQuantity(scaledQuantity: number): string {
      let returnQty = "";

      if (unit && !unit.fraction) {
        const minVal = MIN_DECIMAL_QUANTITY;
        returnQty = scaledQuantity >= minVal
          ? Number(scaledQuantity.toPrecision(DECIMAL_PRECISION)).toString()
          : `< ${minVal}`;
      }
      else {
        const minVal = 1 / FRAC_MIN_DENOM;
        const isUnderMinVal = !(scaledQuantity >= minVal);

        const fraction = !isUnderMinVal ? frac(scaledQuantity, FRAC_MIN_DENOM, true) : [0, 1, FRAC_MIN_DENOM];
        if (fraction[0] !== undefined && fraction[0] > 0) {
          returnQty += fraction[0];
        }

        if (fraction[1] !== undefined && fraction[1] > 0) {
          returnQty += includeFormating
            ? `<sup>${fraction[1]}</sup><span>&frasl;</span><sub>${fraction[2]}</sub>`
            : ` ${fraction[1]}/${fraction[2]}`;
        }

        if (isUnderMinVal) {
          returnQty = `< ${returnQty}`;
        }
      }
      return returnQty;
    }

    let returnQty = "";
    if (quantity && Number(quantity) !== 0) {
      const lower = quantity * scale;
      returnQty = formatQuantity(lower);
      if (quantityMax != null) {
        const maximum = formatQuantity(upper);
        returnQty = returnQty === maximum || returnQty.startsWith("< ")
          ? `${Number(lower.toPrecision(12))}–${Number(upper.toPrecision(12))}`
          : `${returnQty.trim()}–${maximum.trim()}`;
      }
    }

    const unitName = useUnitName(unit || undefined, usePluralUnit);
    const ingName = referencedRecipe ? referencedRecipe.name || "" : useFoodName(food || undefined, usePluralFood);

    const formatAmount = (amount: RecipeIngredient) => parseIngredientText(amount, scale, includeFormating);
    const measurements = [
      ...(ingredient.additionalAmounts ?? []).map(amount => `+ ${formatAmount(amount)}`),
      ...(ingredient.equivalents ?? []).map(group => `(${group.amounts.map(formatAmount).join(" + ")})`),
    ].join(" ");

    return {
      measurements: measurements || undefined,
      quantity: returnQty || undefined,
      unit: unitName && quantity ? unitName : undefined,
      name: ingName || undefined,
      note: note || undefined,
      recipeLink: useRecipeLink(referencedRecipe || undefined, groupSlug),
    };
  };

  function parseIngredientText(ingredient: RecipeIngredient, scale = 1, includeFormating = true): string {
    const { quantity, unit, measurements, name, note } = useParsedIngredientText(ingredient, scale, includeFormating);

    return `${quantity || ""} ${unit || ""} ${measurements || ""} ${name || ""} ${note || ""}`.replace(/ {2,}/g, " ").trim();
  };

  function ingredientToParserString(ingredient: RecipeIngredient): string {
    if (ingredient.quantityMax != null) {
      return parseIngredientText(ingredient, 1, false);
    }
    if (ingredient.originalText) {
      return ingredient.additionalAmounts?.length || ingredient.equivalents?.length
        ? parseIngredientText(ingredient, 1, false)
        : ingredient.originalText;
    }

    // If the ingredient has no unit and no food, it's unparsed — the note
    // contains the full ingredient text. Using parseIngredientText would
    // incorrectly prepend the quantity (e.g. "1 1/2 cup apples").
    if (!ingredient.unit && !ingredient.food) {
      return ingredient.note || "";
    }

    return parseIngredientText(ingredient, 1, false) ?? "";
  }

  return {
    useParsedIngredientText,
    parseIngredientText,
    ingredientToParserString,
  };
}
