import { enableAutoUnmount, mount } from "@vue/test-utils";
import { afterEach, describe, expect, test, vi } from "vitest";
import { nextTick, reactive, ref } from "vue";
import { createVuetify } from "vuetify";
import { VAutocomplete, VBtn, VCard, VCardActions, VCardText, VChip, VList, VListItem, VNumberInput, VSpacer } from "vuetify/components";
import RecipeIngredientMeasurements from "./RecipeIngredientMeasurements.vue";
import type { RecipeIngredient } from "~/lib/api/types/recipe";
import { makeIngredientUnit } from "~/tests/factories";

const grams = makeIngredientUnit({ name: "gram" });
const spoon = makeIngredientUnit({ id: "tbsp", name: "tablespoon" });
vi.mock("~/composables/store", () => ({
  useUnitStore: () => ({ store: ref([grams, spoon]) }),
}));

enableAutoUnmount(afterEach);
afterEach(() => { vi.unstubAllGlobals(); });

describe("ingredient measurements", () => {
  test("keeps an equivalent's amounts together through edits and removal", async () => {
    vi.stubGlobal("ResizeObserver", class {
      observe() {}
      unobserve() {}
      disconnect() {}
    });
    const ingredient = reactive<RecipeIngredient>({ quantity: 1 });
    const wrapper = mount(RecipeIngredientMeasurements, {
      props: { modelValue: ingredient },
      global: {
        plugins: [createVuetify({
          components: { VAutocomplete, VBtn, VCard, VCardActions, VCardText, VChip, VList, VListItem, VNumberInput, VSpacer },
        })],
        stubs: {
          VMenu: { template: "<div><slot /></div>" },
          VDialog: { props: ["modelValue"], template: "<div v-if='modelValue'><slot /></div>" },
        },
      },
    });
    async function setAmount(quantity: number, unit: typeof grams) {
      wrapper.getComponent(VNumberInput).vm.$emit("update:modelValue", quantity);
      wrapper.getComponent(VAutocomplete).vm.$emit("update:modelValue", unit);
      await nextTick();
      await wrapper.findAllComponents(VBtn).find(button => button.text() === "Save")!.trigger("click");
    }

    await wrapper.findAllComponents(VListItem)[1]!.trigger("click");
    expect(ingredient.equivalents).toBeUndefined();
    await setAmount(120, grams);
    await wrapper.findAllComponents(VBtn).find(button => button.text().includes("Add Amount"))!.trigger("click");
    await setAmount(1, spoon);
    await wrapper.getComponent(VChip).trigger("click");
    await setAmount(115, grams);
    expect(ingredient.additionalAmounts).toBeUndefined();
    expect(ingredient.equivalents?.[0]?.amounts.map(amount => amount.quantity)).toEqual([115, 1]);

    wrapper.getComponent(VChip).vm.$emit("click:close");
    await nextTick();
    expect(wrapper.getComponent(VChip).text()).toContain("tablespoon");
    wrapper.getComponent(VChip).vm.$emit("click:close");
    expect(ingredient.equivalents).toEqual([]);

    await wrapper.findAllComponents(VListItem)[0]!.trigger("click");
    await setAmount(2, spoon);
    expect(ingredient.additionalAmounts).toEqual([{ quantity: 2, unit: spoon }]);
    expect(ingredient.quantity).toBe(1);
  });
});
