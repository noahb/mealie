<template>
  <div class="mb-1">
    <div v-if="ingredient.additionalAmounts?.length" class="d-flex flex-wrap align-center ga-1 mb-1">
      <template v-for="amount, index in ingredient.additionalAmounts" :key="index">
        <span>+</span>
        <v-chip
          closable
          close-label="general.delete"
          @click="edit('primary', index)"
          @click:close="ingredient.additionalAmounts.splice(index, 1)"
        >
          {{ amount.quantity }} {{ amount.unit.name }}
        </v-chip>
      </template>
    </div>
    <div
      v-for="group, groupIndex in ingredient.equivalents"
      :key="groupIndex"
      class="d-flex flex-wrap align-center ga-1 mb-1"
    >
      <span class="text-caption mr-1">{{ $t("recipe.equivalent-measurement") }}</span>
      <template v-for="amount, index in group.amounts" :key="index">
        <span v-if="index">+</span>
        <v-chip
          closable
          close-label="general.delete"
          @click="edit(group, index)"
          @click:close="removeEquivalentAmount(group, groupIndex, index)"
        >
          {{ amount.quantity }} {{ amount.unit.name }}
        </v-chip>
      </template>
      <v-btn
        v-if="canSwitchPrimary(ingredient)"
        size="small"
        variant="text"
        @click="ingredient = switchPrimary(ingredient, groupIndex)"
      >
        {{ $t("recipe.make-primary-measurement") }}
      </v-btn>
      <v-btn size="small" variant="text" color="primary" @click="edit(group)">
        + {{ $t("recipe.add-amount") }}
      </v-btn>
    </div>
    <v-menu>
      <template #activator="{ props }">
        <v-btn v-bind="props" size="small" color="primary" variant="text">
          + {{ $t("recipe.add-measurement") }}
        </v-btn>
      </template>
      <v-list density="compact">
        <v-list-item
          :title="$t('recipe.add-amount')"
          :subtitle="$t('recipe.add-amount-example')"
          @click="edit('primary')"
        />
        <v-list-item
          :title="$t('recipe.add-equivalent')"
          :subtitle="$t('recipe.add-equivalent-example')"
          @click="edit()"
        />
      </v-list>
    </v-menu>
    <v-dialog v-model="open" max-width="420">
      <v-card :title="$t(target ? 'recipe.measurement-amount' : 'recipe.equivalent-measurement')">
        <v-card-text class="d-flex flex-column ga-3">
          <v-number-input
            v-model="quantity"
            :label="$t('recipe.quantity')"
            :precision="null"
            :min="0"
            autofocus
            hide-details
          />
          <v-autocomplete
            v-model="unit"
            v-model:search="search"
            :label="$t('recipe.choose-unit')"
            :items="filtered"
            :custom-filter="() => true"
            item-title="name"
            item-value="id"
            auto-select-first
            return-object
            hide-details
          />
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn @click="open = false">
            {{ $t("general.cancel") }}
          </v-btn>
          <v-btn color="primary" :disabled="!valid" @click="save">
            {{ $t("general.save") }}
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </div>
</template>

<script setup lang="ts">
import { canSwitchPrimary, switchPrimary } from "~/composables/recipes/ingredient-measurements";
import { useUnitStore } from "~/composables/store";
import { useSearch } from "~/composables/use-search";
import type { IngredientUnitOut, RecipeIngredient, RecipeIngredientAmount, RecipeIngredientEquivalent } from "~/lib/api/types/recipe";

const ingredient = defineModel<RecipeIngredient>({ required: true });
const { search, filtered, reset } = useSearch(useUnitStore().store);

const open = ref(false);
const quantity = ref<number | null>(1);
const unit = ref<IngredientUnitOut | null>(null);
const valid = computed(() => quantity.value != null && Number.isFinite(quantity.value) && quantity.value > 0 && !!unit.value?.id);

// A null target starts a new equivalent. Keep the draft out of the recipe until it is complete.
type Target = "primary" | RecipeIngredientEquivalent | null;
const target = shallowRef<Target>(null);
let position = 0;
function edit(group: Target = null, index?: number) {
  target.value = group;
  const amounts = group === "primary" ? ingredient.value.additionalAmounts : group?.amounts;
  position = index ?? amounts?.length ?? 0;
  reset();
  quantity.value = amounts?.[position]?.quantity ?? 1;
  unit.value = amounts?.[position]?.unit ?? null;
  open.value = true;
}

function save() {
  if (!valid.value || !quantity.value || !unit.value) return;
  const amount: RecipeIngredientAmount = { quantity: quantity.value, unit: unit.value };
  if (target.value === "primary") {
    (ingredient.value.additionalAmounts ??= []).splice(position, 1, amount);
  }
  else if (target.value) {
    target.value.amounts.splice(position, 1, amount);
  }
  else {
    (ingredient.value.equivalents ??= []).push({ amounts: [amount] });
  }
  open.value = false;
}

function removeEquivalentAmount(group: RecipeIngredientEquivalent, groupIndex: number, index: number) {
  if (group.amounts.length === 1) {
    ingredient.value.equivalents?.splice(groupIndex, 1);
  }
  else {
    group.amounts.splice(index, 1);
  }
}
</script>
