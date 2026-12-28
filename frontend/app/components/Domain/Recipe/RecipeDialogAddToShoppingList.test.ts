import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, test, vi } from "vitest";
import { ref } from "vue";
import RecipeDialogAddToShoppingList from "./RecipeDialogAddToShoppingList.vue";
import type { RecipeIngredient } from "~/lib/api/types/recipe";
import { makeIngredientFood, makeRecipe, makeShoppingList } from "~/tests/factories";

const getAll = vi.fn();
const addRecipes = vi.fn();
vi.mock("~/composables/api", () => ({
  useUserApi: () => ({ foods: { getAll }, shopping: { lists: { addRecipes } } }),
}));
vi.mock("~/composables/use-users/preferences", () => ({
  useShoppingListPreferences: () => ref({ viewAllLists: true }),
}));
vi.mock("~/composables/use-locales", () => ({
  useLocales: () => ({ locales: [], locale: ref("en-US") }),
}));
vi.mock("~/composables/use-toast", () => ({ alert: { success: vi.fn(), error: vi.fn() } }));

const stock = makeIngredientFood({ id: "stock", name: "stock", householdsWithIngredientFood: ["home"] });
const broth = makeIngredientFood({ id: "broth", name: "broth" });
const list = makeShoppingList();

async function open(ingredients: RecipeIngredient[]) {
  const container = { template: "<div><slot /></div>" };
  const wrapper = mount(RecipeDialogAddToShoppingList, {
    props: {
      modelValue: false,
      recipes: [{ ...makeRecipe({ recipeIngredient: ingredients }), scale: 1 }],
      shoppingLists: [list],
    },
    global: {
      mocks: { $globals: { icons: {} }, $vuetify: { display: { smAndDown: true } } },
      stubs: {
        BaseDialog: { template: "<div><slot /><button class=\"submit\" @click=\"$emit('submit')\" /></div>" },
        BaseButtonGroup: true,
        RecipeIngredientListItem: true,
        VCard: container,
        VContainer: container,
        VRow: container,
        VList: container,
        VListItem: container,
        VListItemTitle: { template: "<span class=\"option\"><slot /></span>" },
        VListItemSubtitle: container,
        VMenu: container,
        VCheckbox: { props: ["modelValue"], template: "<input type=\"checkbox\" :checked=\"modelValue\" />" },
      },
    },
  });
  await wrapper.setProps({ modelValue: true });
  await flushPromises();
  return wrapper;
}

describe("shopping list substitutions", () => {
  beforeEach(() => {
    vi.stubGlobal("useMealieAuth", () => ({ user: ref({ householdSlug: "home" }) }));
    vi.stubGlobal("useRouter", () => ({}));
    vi.clearAllMocks();
    getAll.mockResolvedValue({ data: { items: [stock, broth] } });
    addRecipes.mockResolvedValue({});
  });

  test("previews the maximum and submits both unscaled bounds", async () => {
    const ingredient = { food: broth, quantity: 2, quantityMax: 3 };
    const wrapper = await open([ingredient]);
    expect(wrapper.get("input").attributes("aria-label")).toBe("3 broth");
    await wrapper.get(".submit").trigger("click");
    expect(addRecipes).toHaveBeenCalledWith(list.id, [expect.objectContaining({
      recipeIngredients: [expect.objectContaining({ quantity: 2, quantityMax: 3 })],
    })]);
  });

  test("skips food requests when there are no food-backed alternatives", async () => {
    await open([{ food: stock }, { food: broth, substitutions: [{ note: "water" }] }]);
    expect(getAll).not.toHaveBeenCalled();
  });

  test("loads referenced foods once, restores the primary selection and submits the chosen food", async () => {
    const wrapper = await open([{
      food: stock,
      quantity: 2,
      substitutions: [{ substituteFood: broth }, { note: "water" }],
    }]);
    expect(getAll).toHaveBeenCalledExactlyOnceWith(1, -1, { queryFilter: "id IN [\"broth\"]" });
    const checkbox = wrapper.get("input").element;
    const [primary, substitute] = wrapper.findAll(".option");
    expect(checkbox.checked).toBe(false);
    await substitute!.trigger("click");
    expect(checkbox.checked).toBe(true);
    await primary!.trigger("click");
    expect(checkbox.checked).toBe(false);
    await substitute!.trigger("click");
    await wrapper.get(".submit").trigger("click");
    expect(addRecipes).toHaveBeenCalledWith(list.id, [expect.objectContaining({
      recipeIngredients: [expect.objectContaining({ food: broth, quantity: 2 })],
    })]);
  });

  test("keeps an on-hand substitute unchecked when switching from a missing alternative", async () => {
    const wrapper = await open([{
      food: broth,
      substitutions: [{ note: "water" }, { substituteFood: stock }],
    }]);
    const checkbox = wrapper.get("input").element;
    expect(checkbox.checked).toBe(false);
    expect(wrapper.text()).toContain("On hand: stock");
    const [, water, onHand] = wrapper.findAll(".option");
    await water!.trigger("click");
    expect(checkbox.checked).toBe(true);
    await onHand!.trigger("click");
    expect(checkbox.checked).toBe(false);
  });
});
