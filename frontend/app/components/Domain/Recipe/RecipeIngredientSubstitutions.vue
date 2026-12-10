<template>
  <span
    v-if="inlineParts.length"
    class="recipe-substitutions-inline"
  >
    <template v-for="(part, i) in inlineParts" :key="i">
      <template v-if="part.type === 'literal'">
        {{ part.text }}
      </template>
      <template v-else-if="part.substitution.substituteFood">
        <span class="substitution-inline-food">{{ substitutionFoodName(part.substitution, pluralFood) }}</span>
        <span v-if="part.substitution.note" class="substitution-inline-caveat">
          (<SafeMarkdown class="substitution-inline-note" :source="part.substitution.note" />)
        </span>
      </template>
      <SafeMarkdown
        v-else-if="part.substitution.note"
        class="substitution-inline-note"
        :source="part.substitution.note"
      />
    </template>
  </span>
  <v-menu
    v-if="foodSubstitutions.length"
    location="bottom start"
    max-width="360"
  >
    <template #activator="{ props: menuProps }">
      <!-- click, not hover alone: this is read in a kitchen, on a phone, where nothing hovers -->
      <v-btn
        v-bind="menuProps"
        icon
        variant="plain"
        :aria-label="$t('recipe.substitutions')"
        @click.stop
      >
        <v-icon>
          {{ $globals.icons.swapHorizontal }}
        </v-icon>
      </v-btn>
    </template>
    <v-card class="ingredient-substitutions">
      <v-card-text class="py-2 px-3 text-body-2">
        <div class="food-substitutions">
          <div class="text-caption font-weight-medium substitution-header">
            {{ $t("recipe.commonly-substituted-with") }}
          </div>
          <div
            v-for="substitution, i in foodSubstitutions"
            :key="i"
            class="substitution"
          >
            <template v-if="substitution.substituteFood">
              <span class="substitution-primary">{{ substitutionFoodName(substitution, pluralFood) }}</span>
              <SafeMarkdown v-if="substitution.note" class="substitution-note" :source="substitution.note" />
            </template>
            <!-- with no food the note is the substitution itself, so it reads like one, the way
                 an ingredient with a note and no food renders bold rather than dimmed -->
            <SafeMarkdown v-else-if="substitution.note" class="substitution-primary" :source="substitution.note" />
          </div>
        </div>
      </v-card-text>
    </v-card>
  </v-menu>
</template>

<script setup lang="ts">
import { substitutionFoodName, useFoodPlurality, useIngredientSubstitutions } from "~/composables/recipes";
import { useLocales } from "~/composables/use-locales";
import type { IngredientFoodSubstitution, RecipeIngredient } from "~/lib/api/types/recipe";

interface Props {
  ingredient: RecipeIngredient;
  scale?: number;
}

const props = withDefaults(defineProps<Props>(), {
  scale: 1,
});

const { locale } = useLocales();
const { recipeSubstitutions, foodSubstitutions } = useIngredientSubstitutions(() => props.ingredient);

// a substitute stands in for the food at this line's quantity and unit, so it takes the same
// plural form the food itself does
const { shouldPluralizeFood } = useFoodPlurality();
const pluralFood = computed(() => shouldPluralizeFood(props.ingredient, props.scale));

type InlinePart
  = | { type: "literal"; text: string }
    | { type: "substitution"; substitution: IngredientFoodSubstitution };

const inlineParts = computed<InlinePart[]>(() => {
  const subs = recipeSubstitutions.value;
  if (!subs.length) {
    return [];
  }

  const formatter = new Intl.ListFormat(locale.value || "en-US", { type: "disjunction" });
  const tokens = ["0", ...subs.map((_, index) => String(index + 1))];
  // Drop the leading primary-ingredient sentinel so the remaining literals carry the active
  // locale's disjunction grammar (e.g. " or A", ", A, or B", " oder A").
  return formatter.formatToParts(tokens).slice(1).map((part) => {
    if (part.type === "element") {
      const substitution = subs[Number(part.value) - 1]!;
      return { type: "substitution", substitution };
    }
    return { type: "literal", text: part.value };
  });
});
</script>

<style lang="scss" scoped>
.recipe-substitutions-inline {
  opacity: 0.75;

  .substitution-inline-note {
    display: inline;

    :deep(p) {
      display: inline;
      margin: 0;
    }
  }
}

.ingredient-substitutions {
  .substitution-header {
    border-bottom: thin solid rgba(var(--v-theme-on-surface), 0.12);
    padding-bottom: 0.2rem;
    margin-bottom: 0.4rem;
  }

  .substitution {
    line-height: 1.35;

    & + .substitution {
      margin-top: 0.5rem;
    }
  }

  .substitution-primary {
    font-weight: bold;
  }

  // matches the dimming the ingredient note already uses
  .substitution-note {
    opacity: 0.7;
  }

  .substitution-primary,
  .substitution-note {
    :deep(p) {
      display: inline;
      margin: 0;
    }
  }

  .food-substitutions {
    opacity: 0.7;
  }
}
</style>
