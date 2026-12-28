import { afterEach, describe, expect, test, vi } from "vitest";
import { ref } from "vue";
import type { ShoppingListOut } from "~/lib/api/types/household";
import { useShoppingListRecipes } from "../use-shopping-list-recipes";
import { makeIngredientFood, makeIngredientUnit, makeShoppingListItem } from "~/tests/factories";
import { MOCK_SHOPPING_LIST } from "./mocks";

const addRecipes = vi.fn().mockResolvedValue({ data: true });
const removeRecipe = vi.fn().mockResolvedValue(({ data: true }));

vi.mock("~/composables/api", () => ({
  useUserApi: () => ({
    shopping: { lists: { addRecipes, removeRecipe } },
  }),
}));

describe("use-shopping-list-recipes", () => {
  const list = MOCK_SHOPPING_LIST;
  const shoppingList: Ref<ShoppingListOut | null> = ref(list);
  const loadingCounter = ref(0);
  const recipeReferenceLoading = ref(false);
  const refresh = vi.fn();
  const {
    addRecipeReferenceToList,
    removeRecipeReferenceToList,
  } = useShoppingListRecipes(
    shoppingList,
    loadingCounter,
    recipeReferenceLoading,
    refresh,
  );

  afterEach(() => {
    shoppingList.value = list;
    loadingCounter.value = 0;
    recipeReferenceLoading.value = false;
  });

  test("increments the selected food and note-only substitutions by their own recipe amounts", async () => {
    const food = makeIngredientFood({ name: "broth" });
    const unit = makeIngredientUnit({ name: "cup" });
    const source = { id: "ref", shoppingListItemId: "item", recipeId: "soup", recipeQuantity: 2, recipeScale: 3, recipeScaleStart: null, recipeNote: "warm" };
    const other = { ...source, recipeId: "other", recipeQuantity: 4, recipeNote: "cold" };
    shoppingList.value = {
      ...list,
      listItems: [
        makeShoppingListItem({ food, unit, quantity: 10, note: "warm | cold", recipeReferences: [other, source] }),
        makeShoppingListItem({ food: null, unit: null, recipeReferences: [{ ...source, recipeQuantity: 0, recipeNote: "water" }] }),
        makeShoppingListItem({ checked: true, recipeReferences: [source] }),
        makeShoppingListItem({ recipeReferences: [other] }),
      ],
    };
    await addRecipeReferenceToList("soup");
    expect(addRecipes).toHaveBeenLastCalledWith(list.id, [{
      recipeId: "soup",
      recipeIngredients: [
        { food, unit, quantity: 2, note: "warm" },
        { food: null, unit: null, quantity: 0, note: "water" },
      ],
    }]);
  });

  describe.for([
    ["adding recipes", addRecipeReferenceToList, addRecipes] as const,
    ["removing recipes", removeRecipeReferenceToList, removeRecipe] as const,
  ])("%s", async ([_, recipeUpdater, mock]) => {
    test("updates tracking values", async () => {
      expect(loadingCounter.value).toBe(0);
      expect(recipeReferenceLoading.value).toBe(false);
      const promise = recipeUpdater("recipe_id");
      expect(loadingCounter.value).toBe(1);
      expect(recipeReferenceLoading.value).toBe(true);
      await promise;
      expect(loadingCounter.value).toBe(0);
      expect(recipeReferenceLoading.value).toBe(false);
      expect(mock).toHaveBeenCalled();
    });
    test("refreshes only on success", async () => {
      refresh.mockClear();
      mock.mockResolvedValueOnce({ data: false });
      await recipeUpdater("recipe_id");
      expect(refresh).not.toHaveBeenCalled();
      await recipeUpdater("recipe_id");
      expect(refresh).toHaveBeenCalled();
    });
    test("only updates if shopping list exists", async () => {
      mock.mockClear();
      shoppingList.value = null;
      await recipeUpdater("recipe_id");
      expect(mock).not.toHaveBeenCalled();
    });
    test("doesn't update if something else is loading", async () => {
      mock.mockClear();
      recipeReferenceLoading.value = true;
      await recipeUpdater("recipe_id");
      expect(mock).not.toHaveBeenCalled();
    });
  });
});
