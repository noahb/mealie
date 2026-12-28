<template>
  <div v-if="dialog">
    <BaseDialog
      v-if="shoppingListDialog && ready"
      v-model="dialog"
      bottom-sheet
      :title="$t('recipe.add-to-list')"
      :icon="$globals.icons.cartCheck"
    >
      <v-container v-if="!filteredShoppingLists.length && !newListForm.show">
        <BasePageTitle>
          <template #title>
            {{ $t('shopping-list.no-shopping-lists-found') }}
          </template>
        </BasePageTitle>
      </v-container>
      <v-card-text>
        <v-card
          v-for="list in filteredShoppingLists"
          :key="list.id"
          hover
          class="my-2 left-border"
          @click="openShoppingListIngredientDialog(list)"
        >
          <v-card-title class="py-2">
            {{ list.name }}
          </v-card-title>
        </v-card>

        <v-expand-transition>
          <div v-if="newListForm.show" class="mt-3">
            <v-text-field
              v-model="newListForm.name"
              :label="$t('shopping-list.new-list-name')"
              :loading="newListForm.loading"
              autofocus
              variant="outlined"
              density="compact"
              hide-details
              @keyup.enter="createAndOpenList"
            />
            <div class="d-flex justify-end mt-2 ga-2">
              <v-btn
                variant="text"
                color="grey"
                size="small"
                @click="resetNewListForm"
              >
                {{ $t("general.cancel") }}
              </v-btn>
              <v-btn
                variant="tonal"
                color="primary"
                size="small"
                :disabled="!newListForm.name.trim()"
                :loading="newListForm.loading"
                @click="createAndOpenList"
              >
                {{ $t("general.create") }}
              </v-btn>
            </div>
          </div>
        </v-expand-transition>
      </v-card-text>
      <template #card-actions>
        <v-btn
          variant="text"
          color="grey"
          @click="dialog = false"
        >
          {{ $t("general.cancel") }}
        </v-btn>
        <div
          class="d-flex justify-end align-center"
          style="width: 100%;"
        >
          <v-checkbox
            v-model="preferences.viewAllLists"
            hide-details
            :label="$t('general.show-all')"
            class="my-auto mr-4"
            @click="setShowAllToggled()"
          />
          <v-btn
            v-if="!newListForm.show"
            variant="tonal"
            color="primary"
            size="small"
            :prepend-icon="$globals.icons.create"
            @click="newListForm.show = true"
          >
            {{ $t("shopping-list.new-list") }}
          </v-btn>
        </div>
      </template>
    </BaseDialog>
    <BaseDialog
      v-if="shoppingListIngredientDialog"
      v-model="dialog"
      :title="selectedShoppingList?.name || $t('recipe.add-to-list')"
      :icon="$globals.icons.cartCheck"
      width="70%"
      :submit-text="$t('recipe.add-to-list')"
      can-submit
      @submit="addRecipesToList()"
    >
      <v-select
        v-if="measurementRows.length"
        v-model="preferences.measurement"
        class="mx-4 mt-3 mb-2"
        density="compact"
        variant="outlined"
        :label="$t('shopping-list.preferred-measurement')"
        :hint="$t('shopping-list.measurement-hint')"
        persistent-hint
        :items="[
          { title: $t('shopping-list.primary-measurement'), value: 'primary' },
          { title: $t('recipe.unit-system.metric-with-hint'), value: 'metric' },
          { title: $t('recipe.unit-system.imperial-with-hint'), value: 'us' },
        ]"
        @update:model-value="selectPreferredMeasurements"
      />
      <div style="max-height: 70vh;  overflow-y: auto">
        <v-card
          v-for="(recipeSection, recipeSectionIndex) in recipeIngredientSections"
          :key="recipeSection.recipeId + recipeSectionIndex"
          elevation="0"
          height="fit-content"
          width="100%"
        >
          <v-divider
            v-if="recipeSectionIndex > 0"
            class="mt-3"
          />
          <v-card-title
            v-if="recipeIngredientSections.length > 1"
            class="justify-center text-h5"
            width="100%"
          >
            <v-container style="width: 100%;">
              <v-row
                no-gutters
                class="ma-0 pa-0"
              >
                <v-col
                  cols="12"
                  align-self="center"
                  class="text-center"
                >
                  {{ recipeSection.recipeName }}
                  <span v-if="recipeSection.optional" class="ms-1">{{ $t("recipe.optional-marker") }}</span>
                  <v-tooltip v-if="recipeSection.parentRecipe?.name" location="top">
                    <template #activator="{ props: tooltipProps }">
                      <v-icon
                        v-bind="tooltipProps"
                        size="tiny"
                        class="mb-2 ml-2"
                        style="cursor: pointer"
                      >
                        {{ $globals.icons.potSteam }}
                      </v-icon>
                    </template>
                    <span>{{ $t("shopping-list.ingredient-of-recipe", { recipe: recipeSection.parentRecipe.name }) }}</span>
                  </v-tooltip>
                </v-col>
              </v-row>
              <v-row
                v-if="recipeSection.recipeScale > 1"
                no-gutters
                class="ma-0 pa-0"
              >
                <!-- TODO: make this editable in the dialog and visible on single-recipe lists -->
                <v-col
                  cols="12"
                  align-self="center"
                  class="text-center"
                >
                  ({{ $t("recipe.quantity") }}: {{ recipeSection.recipeScale }})
                </v-col>
              </v-row>
            </v-container>
          </v-card-title>
          <div>
            <div
              v-for="(ingredientSection, ingredientSectionIndex) in recipeSection.ingredientSections"
              :key="recipeSection.recipeId + recipeSectionIndex + ingredientSectionIndex"
            >
              <v-card-title
                v-if="ingredientSection.sectionName"
                class="ingredient-title mt-2 pb-0 text-h6"
              >
                {{ ingredientSection.sectionName }}
              </v-card-title>
              <div
                :class="$vuetify.display.smAndDown ? '' : 'ingredient-grid'"
                :style="$vuetify.display.smAndDown ? '' : { gridTemplateRows: `repeat(${Math.ceil(ingredientSection.ingredients.length / 2)}, min-content)` }"
              >
                <v-list-item
                  v-for="(ingredientData, i) in ingredientSection.ingredients"
                  :key="recipeSection.recipeId + recipeSectionIndex + ingredientSectionIndex + i"
                  density="compact"
                  @click="ingredientData.checked = !ingredientData.checked"
                >
                  <v-container class="pa-0 ma-0">
                    <v-row no-gutters class="align-start flex-nowrap">
                      <v-checkbox
                        hide-details
                        :model-value="ingredientData.checked"
                        :aria-label="parseIngredientText(shoppingListPreview(activeIngredient(ingredientData)), recipeSection.recipeScale, false)"
                        class="pt-0 my-auto py-auto mr-2 flex-shrink-0"
                        color="secondary"
                        density="compact"
                      />
                      <div :key="`${ingredientData.ingredient?.quantity || 'no-qty'}-${i}`" class="pa-auto my-auto flex-grow-1 ingredient-content">
                        <RecipeIngredientListItem
                          :ingredient="shoppingListPreview(activeIngredient(ingredientData))"
                          :scale="recipeSection.recipeScale"
                        />
                        <div
                          v-if="ingredientData.onHandSubstituteName && !ingredientData.selected"
                          class="text-caption text-medium-emphasis"
                        >
                          {{ $t("shopping-list.on-hand-substitute", { food: ingredientData.onHandSubstituteName }) }}
                        </div>
                        <div
                          v-if="ingredientData.options.length"
                          class="mt-1"
                          @click.stop
                        >
                          <v-menu location="bottom start" max-width="360">
                            <template #activator="{ props: menuProps }">
                              <v-chip
                                v-bind="menuProps"
                                size="x-small"
                                class="substitution-chip"
                                :variant="ingredientData.selected ? 'tonal' : 'outlined'"
                                :color="ingredientData.selected ? 'primary' : undefined"
                                :prepend-icon="$globals.icons.swapHorizontal"
                                :aria-label="$t('shopping-list.choose-ingredient-option')"
                              >
                                {{
                                  ingredientData.selected
                                    ? substitutionOptionLabel(
                                      ingredientData.selected,
                                      shouldPluralizeFood(ingredientData.ingredient, recipeSection.recipeScale),
                                    )
                                    : $t("shopping-list.use-substitute")
                                }}
                              </v-chip>
                            </template>
                            <v-list density="compact">
                              <v-list-item
                                :active="!ingredientData.selected"
                                @click="selectSubstitution(ingredientData)"
                              >
                                <template #prepend>
                                  <v-icon size="small">
                                    {{ !ingredientData.selected ? $globals.icons.check : "" }}
                                  </v-icon>
                                </template>
                                <v-list-item-title>
                                  {{ parseIngredientText(shoppingListPreview(ingredientData.ingredient), recipeSection.recipeScale, false) }}
                                </v-list-item-title>
                              </v-list-item>
                              <v-list-item
                                v-for="(sub, subIdx) in ingredientData.options"
                                :key="subIdx"
                                :active="ingredientData.selected === sub"
                                @click="selectSubstitution(ingredientData, sub)"
                              >
                                <template #prepend>
                                  <v-icon size="small">
                                    {{ ingredientData.selected === sub ? $globals.icons.check : "" }}
                                  </v-icon>
                                </template>
                                <v-list-item-title>
                                  {{ substitutionOptionLabel(sub, shouldPluralizeFood(ingredientData.ingredient, recipeSection.recipeScale)) }}
                                </v-list-item-title>
                                <v-list-item-subtitle v-if="isSubstitutionOnHand(sub)">
                                  {{ $t("shopping-list.on-hand") }}
                                </v-list-item-subtitle>
                              </v-list-item>
                            </v-list>
                          </v-menu>
                        </div>
                      </div>
                    </v-row>
                    <div
                      v-if="ingredientData.measurements && activeIngredient(ingredientData).quantity"
                      class="ms-10 mb-2 d-flex flex-wrap ga-1"
                      role="group"
                      :aria-label="$t('shopping-list.choose-measurement', { ingredient: ingredientData.ingredient.food?.name || ingredientData.ingredient.note })"
                      @click.stop
                      @keydown.stop
                    >
                      <v-btn
                        v-for="(choice, index) in ingredientData.measurements"
                        :key="index"
                        color="secondary"
                        size="small"
                        rounded="pill"
                        class="measurement-choice text-none"
                        :variant="ingredientData.ingredient === choice ? 'flat' : 'outlined'"
                        :aria-pressed="ingredientData.ingredient === choice"
                        @click="ingredientData.ingredient = choice"
                      >
                        {{ parseIngredientText({ ...choice, food: null, note: null }, recipeSection.recipeScale, false) }}
                      </v-btn>
                    </div>
                  </v-container>
                </v-list-item>
              </div>
            </div>
          </div>
        </v-card>
      </div>
      <div class="d-flex justify-end mb-4 mt-2">
        <BaseButtonGroup
          :buttons="[
            {
              icon: $globals.icons.checkboxMultipleBlankOutline,
              text: $t('shopping-list.uncheck-all-items'),
              event: 'uncheck',
            },
            {
              icon: $globals.icons.checkboxMultipleMarkedOutline,
              text: $t('shopping-list.check-all-items'),
              event: 'check',
            },
          ]"
          @uncheck="bulkCheckIngredients(false)"
          @check="bulkCheckIngredients(true)"
        />
      </div>
    </BaseDialog>
  </div>
</template>

<script setup lang="ts">
import { toRefs } from "@vueuse/core";
import { shoppingListPreview, shoppingListRecipeSections } from "~/composables/recipes/shopping-list-ingredients";
import { useUserApi } from "~/composables/api";
import {
  allIngredientSubstitutions,
  buildSubstitutedIngredient,
  findOnHandSubstituteFood,
  substitutionOptionLabel,
  useFoodPlurality,
  useIngredientTextParser,
} from "~/composables/recipes";
import { useNewShoppingListForm } from "~/composables/shopping-list-page/use-add-to-shopping-list-dialog";
import { alert } from "~/composables/use-toast";
import { matchesSystem, shoppingMeasurements } from "~/composables/recipes/ingredient-measurements";
import { useShoppingListPreferences } from "~/composables/use-users/preferences";
import type { RecipeIngredient, ShoppingListAddRecipeParamsBulk, ShoppingListSummary } from "~/lib/api/types/household";
import type { IngredientFoodOut, IngredientFoodSubstitution, RecipeDraft, RecipeOut, RecipeSummary } from "~/lib/api/types/recipe";
import RecipeIngredientListItem from "./RecipeIngredientListItem.vue";

/** Ingredients are fetched on demand when the caller only has a summary. */
export type RecipeWithScale = RecipeSummary & {
  recipeIngredient?: RecipeOut["recipeIngredient"];
  scale: number;
};

export interface ShoppingListIngredient {
  measurements?: RecipeIngredient[];
  checked: boolean;
  ingredient: RecipeIngredient;
  options: IngredientFoodSubstitution[];
  selected?: IngredientFoodSubstitution;
  primaryChecked?: boolean;
  onHandSubstituteName?: string;
}

export interface ShoppingListIngredientSection {
  sectionName: string;
  ingredients: ShoppingListIngredient[];
}

export interface ShoppingListRecipeIngredientSection {
  recipeId: string;
  recipeName: string;
  recipeScale: number;
  optional: boolean;
  ingredientSections: ShoppingListIngredientSection[];
  parentRecipe?: Pick<RecipeDraft, "name">;
}

interface Props {
  recipes?: RecipeWithScale[];
  shoppingLists?: ShoppingListSummary[];
}
const props = withDefaults(defineProps<Props>(), {
  recipes: undefined,
  shoppingLists: () => [],
});

const emit = defineEmits<{
  "list-created": [list: ShoppingListSummary];
}>();

const dialog = defineModel<boolean>({ default: false });

const i18n = useI18n();
const auth = useMealieAuth();
const api = useUserApi();
const preferences = useShoppingListPreferences();
const { parseIngredientText } = useIngredientTextParser();
const { shouldPluralizeFood } = useFoodPlurality();
const router = useRouter();
const { form: newListForm, reset: resetNewListForm, create: createShoppingList } = useNewShoppingListForm();
const ready = ref(false);

const foodsById = ref<Map<string, IngredientFoodOut>>(new Map());

// Capture values at initialization to avoid reactive updates
const currentHouseholdSlug = ref("");
const filteredShoppingLists = ref<ShoppingListSummary[]>([]);

const state = reactive({
  shoppingListDialog: false,
  shoppingListIngredientDialog: false,
  shoppingListShowAllToggled: false,
});

const { shoppingListDialog, shoppingListIngredientDialog, shoppingListShowAllToggled: _shoppingListShowAllToggled } = toRefs(state);

const recipeIngredientSections = ref<ShoppingListRecipeIngredientSection[]>([]);
const selectedShoppingList = ref<ShoppingListSummary | null>(null);

watch([dialog, () => preferences.value.viewAllLists], () => {
  if (dialog.value) {
    currentHouseholdSlug.value = auth.user.value?.householdSlug || "";
    filteredShoppingLists.value = props.shoppingLists.filter(
      list => preferences.value.viewAllLists || list.userId === auth.user.value?.id,
    );

    const [firstList] = filteredShoppingLists.value;
    if (firstList && filteredShoppingLists.value.length === 1 && !state.shoppingListShowAllToggled) {
      openShoppingListIngredientDialog(firstList);
    }
    else {
      state.shoppingListDialog = true;
      ready.value = true;
    }
  }
  else if (!dialog.value) {
    initState();
  }
});

function buildIngredientSections(ingredients: ShoppingListIngredient[]): ShoppingListIngredientSection[] {
  const sections: ShoppingListIngredientSection[] = [];
  for (const row of ingredients) {
    let section = sections.at(-1);
    const title = row.ingredient.title;
    if (!section || (title && title !== section.sectionName)) {
      section = { sectionName: title || "", ingredients: [] };
      sections.push(section);
    }
    section.ingredients.push(row);
  }
  return sections;
}

function buildShoppingListIngredient(ingredient: RecipeIngredient, parentOptional = false): ShoppingListIngredient {
  return {
    ingredient,
    checked: !parentOptional && !ingredient.optional,
    options: allIngredientSubstitutions(ingredient),
  };
}

async function prepareSubstitutions() {
  const sections = recipeIngredientSections.value.flatMap(recipe => recipe.ingredientSections);
  const rows = sections.flatMap(section => section.ingredients);
  const ids = new Set<string>();
  for (const row of rows) {
    for (const option of row.options) {
      const id = option.substituteFood?.id || option.substituteFoodId;
      if (id) {
        ids.add(id);
      }
    }
  }

  // Bound the query string for meal plans with many distinct alternatives.
  const foodIds = [...ids];
  const foods = new Map<string, IngredientFoodOut>();
  const batchSize = 50;
  for (let i = 0; i < foodIds.length; i += batchSize) {
    const queryFilter = `id IN ${JSON.stringify(foodIds.slice(i, i + batchSize))}`;
    const { data } = await api.foods.getAll(1, -1, { queryFilter });
    for (const food of data?.items ?? []) {
      foods.set(food.id, food);
    }
  }
  foodsById.value = foods;

  const household = currentHouseholdSlug.value;
  for (const section of sections) {
    const needed: ShoppingListIngredient[] = [];
    const onHand: ShoppingListIngredient[] = [];
    for (const row of section.ingredients) {
      const primaryOnHand = row.ingredient.food?.householdsWithIngredientFood?.includes(household);
      if (!primaryOnHand) {
        row.onHandSubstituteName = findOnHandSubstituteFood(row.ingredient, household, foods)?.name;
      }
      if (primaryOnHand || row.onHandSubstituteName) {
        row.checked = false;
        onHand.push(row);
      }
      else {
        needed.push(row);
      }
    }
    section.ingredients = [...needed, ...onHand];
  }
}

function activeIngredient(item: ShoppingListIngredient): RecipeIngredient {
  return item.selected
    ? buildSubstitutedIngredient(item.ingredient, item.selected, foodsById.value)
    : item.ingredient;
}

function isSubstitutionOnHand(substitution: IngredientFoodSubstitution): boolean {
  const id = substitution.substituteFood?.id || substitution.substituteFoodId;
  return !!id && !!foodsById.value.get(id)?.householdsWithIngredientFood?.includes(currentHouseholdSlug.value);
}

function selectSubstitution(item: ShoppingListIngredient, option?: IngredientFoodSubstitution) {
  if (item.selected === option) {
    return;
  }
  if (!item.selected) {
    item.primaryChecked = item.checked;
  }
  item.selected = option;
  item.checked = option ? !isSubstitutionOnHand(option) : !!item.primaryChecked;
}

async function consolidateRecipesIntoSections(recipes: RecipeWithScale[]) {
  const loaded = new Map<string, { recipe: RecipeWithScale | RecipeOut; scale: number }>();
  for (const recipe of recipes) {
    if (!recipe.slug) {
      continue;
    }

    const existing = loaded.get(recipe.slug);
    if (existing) {
      existing.scale += recipe.scale;
      continue;
    }

    const fullRecipe = recipe.id && recipe.name && recipe.recipeIngredient
      ? recipe
      : (await api.recipes.getOne(recipe.slug)).data;
    if (fullRecipe) {
      loaded.set(recipe.slug, { recipe: fullRecipe, scale: recipe.scale });
    }
  }

  recipeIngredientSections.value = shoppingListRecipeSections([...loaded.values()], buildShoppingListIngredient)
    .map(({ ingredients, ...section }) => ({ ...section, ingredientSections: buildIngredientSections(ingredients) }));
}

async function createAndOpenList() {
  const list = await createShoppingList();
  if (!list) {
    return;
  }

  filteredShoppingLists.value.push(list);
  // the parent owns `shoppingLists`, which this dialog re-filters from every time it's opened
  emit("list-created", list);

  await openShoppingListIngredientDialog(list);
}

function initState() {
  state.shoppingListDialog = false;
  state.shoppingListIngredientDialog = false;
  state.shoppingListShowAllToggled = false;
  recipeIngredientSections.value = [];
  selectedShoppingList.value = null;
  foodsById.value = new Map();
  resetNewListForm();
}

initState();

async function openShoppingListIngredientDialog(list: ShoppingListSummary) {
  if (!props.recipes?.length) {
    return;
  }

  selectedShoppingList.value = list;
  await consolidateRecipesIntoSections(props.recipes);
  await prepareSubstitutions();
  state.shoppingListDialog = false;
  selectPreferredMeasurements(preferences.value.measurement);
  state.shoppingListIngredientDialog = true;
}

const measurementRows = computed(() => recipeIngredientSections.value
  .flatMap(recipe => recipe.ingredientSections)
  .flatMap(section => section.ingredients)
  .filter(row => row.measurements || row.ingredient.equivalents?.length));

function selectPreferredMeasurements(preference: typeof preferences.value.measurement) {
  for (const row of measurementRows.value) {
    row.measurements ??= shoppingMeasurements(row.ingredient);
    const primary = row.measurements[0]!;
    row.ingredient = preference === "primary"
      ? primary
      : row.measurements.find(choice => matchesSystem(choice, preference)) ?? primary;
  }
}

function setShowAllToggled() {
  state.shoppingListShowAllToggled = true;
}

function bulkCheckIngredients(value = true) {
  recipeIngredientSections.value.forEach((recipeSection) => {
    recipeSection.ingredientSections.forEach((ingSection) => {
      ingSection.ingredients.forEach((ing) => {
        ing.checked = value;
      });
    });
  });
}

async function addRecipesToList() {
  if (!selectedShoppingList.value) {
    return;
  }

  const recipeData: ShoppingListAddRecipeParamsBulk[] = [];
  recipeIngredientSections.value.forEach((section) => {
    const ingredients: RecipeIngredient[] = [];
    section.ingredientSections.forEach((ingSection) => {
      ingSection.ingredients.forEach((ing) => {
        if (ing.checked) {
          ingredients.push(activeIngredient(ing));
        }
      });
    });

    if (!ingredients.length) {
      return;
    }

    recipeData.push(
      {
        recipeId: section.recipeId,
        recipeIncrementQuantity: section.recipeScale,
        recipeIngredients: ingredients,
      },
    );
  });
  const listId = selectedShoppingList.value.id;
  const { error } = await api.shopping.lists.addRecipes(listId, recipeData);
  // eslint-disable-next-line @typescript-eslint/no-unused-expressions
  error
    ? alert.error(i18n.t("recipe.failed-to-add-recipes-to-list"))
    : alert.success(i18n.t("recipe.successfully-added-to-list"), null, {
        action: {
          message: i18n.t("general.view"),
          onClick: () => router.push(`/shopping-lists/${listId ?? ""}`),
        },
      });

  state.shoppingListDialog = false;
  state.shoppingListIngredientDialog = false;
  dialog.value = false;
}
</script>

<style scoped lang="css">
.measurement-choice {
  max-width: 100%;
  height: auto;
  min-height: 32px;
  white-space: normal;
  overflow-wrap: anywhere;
}

.ingredient-grid {
  display: grid;
  grid-auto-flow: column;
  grid-template-columns: 1fr 1fr;
  grid-gap: 0.5rem;
}

.ingredient-content {
  min-width: 0;
}

.substitution-chip {
  max-width: 100%;
}

.substitution-chip :deep(.v-chip__content) {
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
