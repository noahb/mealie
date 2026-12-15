import type { ShoppingListOut } from "~/lib/api/types/household";
import { useUserApi } from "~/composables/api";

/**
 * Composable for managing shopping list recipe references
 */
export function useShoppingListRecipes(
  shoppingList: Ref<ShoppingListOut | null>,
  loadingCounter: Ref<number>,
  recipeReferenceLoading: Ref<boolean>,
  refresh: () => void,
) {
  const userApi = useUserApi();

  async function addRecipeReferenceToList(recipeId: string) {
    if (!shoppingList.value || recipeReferenceLoading.value) {
      return;
    }

    loadingCounter.value += 1;
    recipeReferenceLoading.value = true;
    // Repeat the choices on the list. A merged row can include amounts and notes from other recipes.
    const recipeIngredients = shoppingList.value.listItems.flatMap((item) => {
      const source = item.recipeReferences.find(ref => ref.recipeId === recipeId);
      if (!source || item.checked) {
        return [];
      }
      return [{
        food: item.food,
        unit: item.unit,
        quantity: source.recipeQuantity,
        note: source.recipeNote,
      }];
    });
    const { data } = await userApi.shopping.lists.addRecipes(shoppingList.value.id, [{
      recipeId,
      recipeIngredients: recipeIngredients.length ? recipeIngredients : undefined,
    }]);
    recipeReferenceLoading.value = false;
    loadingCounter.value -= 1;

    if (data) {
      refresh();
    }
  }

  async function removeRecipeReferenceToList(recipeId: string) {
    if (!shoppingList.value || recipeReferenceLoading.value) {
      return;
    }

    loadingCounter.value += 1;
    recipeReferenceLoading.value = true;
    const { data } = await userApi.shopping.lists.removeRecipe(shoppingList.value.id, recipeId);
    recipeReferenceLoading.value = false;
    loadingCounter.value -= 1;

    if (data) {
      refresh();
    }
  }

  return {
    addRecipeReferenceToList,
    removeRecipeReferenceToList,
  };
}
