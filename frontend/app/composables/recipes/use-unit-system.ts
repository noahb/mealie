import { useLocalStorage } from "@vueuse/core";
import type { UnitSystem } from "./unit-systems";

/**
 * The unit system for recipe display. Simplification is a separate opt-in setting.
 *
 * Null is the default and stays the default: a recipe reads as its author typed it until the
 * reader opts in. Nothing is inferred from their locale, because guessing wrong silently
 * rewrites every quantity on the page.
 *
 * Stored per browser rather than on the account — there's no household or user setting for
 * this, so it doesn't sync across devices.
 */
export function useUnitSystem() {
  const preference = useLocalStorage<{ unitSystem: UnitSystem | null; simplify: boolean }>(
    "recipe-unit-system-preferences",
    { unitSystem: null, simplify: false },
    { mergeDefaults: true },
  );

  const unitSystem = computed<UnitSystem | null>({
    get: () => preference.value.unitSystem,
    set: (value) => {
      preference.value.unitSystem = value;
    },
  });

  const simplify = computed({
    get: () => preference.value.simplify,
    set: (value: boolean) => {
      preference.value.simplify = value;
    },
  });

  /** Whether quantities are being rewritten at all, as opposed to shown as authored. */
  const isConverting = computed(() => unitSystem.value !== null || simplify.value);

  function showAsWritten() {
    preference.value.unitSystem = null;
    simplify.value = false;
  }

  return { unitSystem, simplify, isConverting, showAsWritten };
}
