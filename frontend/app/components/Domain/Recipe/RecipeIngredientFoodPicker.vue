<template>
  <v-autocomplete
    ref="autocomplete"
    v-model="food"
    v-model:search="search"
    auto-select-first
    hide-details
    density="compact"
    variant="filled"
    return-object
    :items="filtered"
    :custom-filter="() => true"
    item-title="name"
    :placeholder="placeholder"
    clearable
    :menu-props="{ attach: menuAttachTarget, maxHeight: '250px' }"
    :loading="creating"
    :readonly="creating"
    @keyup.enter="onEnter"
  >
    <template v-if="$slots['prepend-inner']" #prepend-inner>
      <slot name="prepend-inner" />
    </template>
    <template #no-data>
      <div v-if="canCreate" class="caption text-center pb-2">
        {{ $t("recipe.press-enter-to-create") }}
      </div>
    </template>
    <template #append-item>
      <div v-if="canCreate" class="px-2">
        <BaseButton
          block
          size="small"
          @click="createFood"
        />
      </div>
    </template>
  </v-autocomplete>
</template>

<script setup lang="ts">
import { useFoodData, useFoodStore } from "~/composables/store";
import { isExactMatch, useSearch } from "~/composables/use-search";
import type { RecipeIngredient } from "~/lib/api/types/recipe";

defineProps<{ placeholder: string; menuAttachTarget?: string }>();
const food = defineModel<RecipeIngredient["food"]>();
const autocomplete = ref<HTMLInputElement>();
const foodStore = useFoodStore();
const { search, filtered } = useSearch(foodStore.store);
const creating = ref(false);
const name = computed(() => search.value.trim());
const canCreate = computed(() => !creating.value && !!name.value
  && !filtered.value.some(item => isExactMatch(item, name.value)));

function onEnter(event: KeyboardEvent) {
  // Vuetify selects the highlighted result on Enter when the list has matches.
  if (!event.isComposing && !filtered.value.length) {
    createFood();
  }
}

async function createFood() {
  if (!canCreate.value) return;

  creating.value = true;
  try {
    const { data } = useFoodData();
    data.name = name.value;
    const created = await foodStore.actions.createOne(data);
    if (created) {
      food.value = created;
      autocomplete.value?.blur();
    }
  }
  finally {
    creating.value = false;
  }
}
</script>
