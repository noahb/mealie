import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, test, vi } from "vitest";
import RecipeIngredientSubstitutions from "./RecipeIngredientSubstitutions.vue";
import { makeIngredientFood } from "~/tests/factories";
import { useLocales } from "~/composables/use-locales";
import type { RecipeIngredient } from "~/lib/api/types/recipe";

vi.mock("~/composables/use-locales");

function mountSubstitutions(ingredient: RecipeIngredient, scale = 1) {
  return mount(RecipeIngredientSubstitutions, {
    props: { ingredient, scale },
    global: {
      mocks: {
        $globals: { icons: { swapHorizontal: "mdi-swap-horizontal" } },
      },
      stubs: {
        SafeMarkdown: {
          props: ["source"],
          template: "<span>{{ source }}</span>",
        },
        VMenu: {
          template: "<div class=\"food-sub-menu\"><slot name=\"activator\" :props=\"{}\" /><slot /></div>",
        },
        VBtn: {
          template: "<button class=\"sub-menu-btn\"><slot /></button>",
        },
        VIcon: {
          template: "<i><slot /></i>",
        },
        VCard: {
          template: "<div><slot /></div>",
        },
        VCardText: {
          template: "<div><slot /></div>",
        },
      },
    },
  });
}

describe("RecipeIngredientSubstitutions", () => {
  beforeEach(() => {
    vi.mocked(useLocales).mockReturnValue({
      locales: [{ value: "en-US", pluralFoodHandling: "without-unit" }],
      locale: { value: "en-US" },
    } as any);
  });

  test("formats multiple recipe-level substitutions with Intl.ListFormat disjunction without showing food popover", () => {
    const wrapper = mountSubstitutions({
      quantity: 2,
      food: { id: "onion-id", name: "onion", pluralName: "onions" },
      substitutions: [
        { substituteFoodId: "shallot-id", substituteFood: { id: "shallot-id", name: "shallot", pluralName: "shallots" } },
        { note: "leek whites" },
      ],
    });

    expect(wrapper.find(".recipe-substitutions-inline").exists()).toBe(true);
    expect(wrapper.find(".recipe-substitutions-inline").element.textContent?.replace(/\s+/g, " ")).toBe(", shallots, or leek whites");
    expect(wrapper.find(".food-sub-menu").exists()).toBe(false);
  });

  test("formats inline substitutions using the active locale", () => {
    vi.mocked(useLocales).mockReturnValue({
      locales: [{ value: "de-DE", pluralFoodHandling: "without-unit" }],
      locale: { value: "de-DE" },
    } as any);

    const wrapper = mountSubstitutions({
      quantity: 1,
      food: { id: "stock-id", name: "Brühe" },
      substitutions: [{ note: "Wasser" }],
    });

    expect(wrapper.find(".recipe-substitutions-inline").element.textContent?.replace(/\s+/g, " ")).toBe(" oder Wasser");
  });

  test("keeps food-level substitutions in the popover and renders both tiers separately", () => {
    const food = makeIngredientFood({
      id: "stock-id",
      name: "chicken stock",
      substitutions: [
        { substituteFoodId: "broth-id", substituteFood: { id: "broth-id", name: "chicken broth", pluralName: null } },
      ],
    });

    const foodOnly = mountSubstitutions({ quantity: 1, food });
    expect(foodOnly.find(".recipe-substitutions-inline").exists()).toBe(false);
    expect(foodOnly.find(".food-sub-menu").exists()).toBe(true);
    expect(foodOnly.find(".food-sub-menu").text()).toContain("chicken broth");

    const bothTiers = mountSubstitutions({
      quantity: 1,
      food,
      substitutions: [{ note: "water and a bouillon cube" }],
    });
    expect(bothTiers.find(".recipe-substitutions-inline").element.textContent?.replace(/\s+/g, " ")).toBe(" or water and a bouillon cube");
    expect(bothTiers.find(".food-sub-menu").exists()).toBe(true);
    expect(bothTiers.find(".food-sub-menu").text()).toContain("chicken broth");
  });
});
