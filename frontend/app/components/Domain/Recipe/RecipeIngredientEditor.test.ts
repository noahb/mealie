import { enableAutoUnmount, flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { nextTick, reactive, ref } from "vue";
import { createVuetify } from "vuetify";
import { VAutocomplete, VBtn, VIcon, VNumberInput, VTextField } from "vuetify/components";
import RecipeIngredientEditor from "./RecipeIngredientEditor.vue";
import RecipeIngredientEditorLayout from "./RecipeIngredientEditorLayout.vue";
import BaseButton from "~/components/global/BaseButton.vue";
import type { RecipeIngredient } from "~/lib/api/types/recipe";
import { makeIngredientFood } from "~/tests/factories";

const vinegar = makeIngredientFood({ id: "vinegar", name: "vinegar" });
const foods = ref([vinegar]);
const createOne = vi.fn();

vi.mock("~/composables/api", () => ({ useUserApi: () => ({}) }));
vi.mock("~/composables/recipes/use-recipe-search", () => ({ useRecipeSearch: () => ({}) }));
vi.mock("~/composables/store", () => ({
  useFoodStore: () => ({ store: foods, actions: { createOne } }),
  useFoodData: () => ({ data: {} }),
  useUnitStore: () => ({ store: ref([]) }),
  useUnitData: () => ({}),
}));

function mountEditor(ingredient: RecipeIngredient) {
  return mount(RecipeIngredientEditor, {
    attachTo: document.body,
    props: { modelValue: ingredient, enableContextMenu: true },
    global: {
      mocks: { $globals: { icons: {} } },
      plugins: [createVuetify({ components: { VAutocomplete, VBtn, VIcon, VNumberInput, VTextField } })],
      components: { BaseButton, RecipeIngredientEditorLayout },
      stubs: {
        VTooltip: true,
        BaseButtonGroup: {
          props: ["buttons"],
          template: `<button class="menu" @click="$emit('toggle-substitutions')">
            {{ buttons.find(b => b.children).children.find(b => b.event === 'toggle-substitutions').text }}
          </button>`,
        },
      },
    },
  });
}

async function searchFood(wrapper: ReturnType<typeof mountEditor>, name: string, placeholder = "Choose Substitute Food") {
  const input = wrapper.get<HTMLInputElement>(`input[placeholder='${placeholder}']`);
  input.element.focus();
  await nextTick();
  await input.setValue(name);
  await flushPromises();
  return input;
}

describe("recipe ingredient substitutions", () => {
  beforeEach(() => {
    vi.stubGlobal("visualViewport", null);
    vi.stubGlobal("ResizeObserver", class {
      observe() {}
      unobserve() {}
      disconnect() {}
    });
    vi.stubGlobal("useRoute", () => ({ params: {} }));
    vi.stubGlobal("useMealieAuth", () => ({}));
    vi.stubGlobal("useLoggedInState", () => ({ isOwnGroup: ref(true) }));
    vi.stubGlobal("useNuxtApp", () => ({ $globals: { icons: {} } }));
    foods.value = [vinegar];
    createOne.mockReset().mockImplementation(async ({ name }) => {
      const created = makeIngredientFood({ id: "created", name });
      foods.value.push(created);
      return created;
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    document.body.replaceChildren();
  });

  enableAutoUnmount(afterEach);

  test("validates an empty maximum and rechecks the range when the minimum changes", async () => {
    const ingredient = reactive<RecipeIngredient>({ quantity: 2 });
    const wrapper = mountEditor(ingredient);
    await wrapper.get("button[aria-pressed]").trigger("click");
    const maximum = wrapper.findAllComponents(VNumberInput)[1]!;
    await maximum.vm.validate();
    expect(wrapper.text()).toContain("Enter a minimum above zero");
    ingredient.quantityMax = 3;
    await flushPromises();
    expect(wrapper.text()).not.toContain("Enter a minimum above zero");
    ingredient.quantity = 3;
    await flushPromises();
    expect(wrapper.text()).toContain("Enter a minimum above zero");
  });

  test("opens a stored range and keeps its minimum when the range is removed", async () => {
    const ingredient = reactive<RecipeIngredient>({ quantity: 2, quantityMax: 3 });
    const wrapper = mountEditor(ingredient);
    const toggle = wrapper.get("button[aria-pressed]");
    expect(toggle.text()).toBe("Remove Range");
    await toggle.trigger("click");
    expect(ingredient.quantityMax).toBeNull();
    expect(ingredient.quantity).toBe(2);
    expect(toggle.text()).toBe("Add Range");
    await toggle.trigger("click");
    expect(toggle.text()).toBe("Remove Range");
  });

  test("deletes the last row, resets the menu and lets the user add a new row", async () => {
    const ingredient = reactive<RecipeIngredient>({ substitutions: [{ note: "water" }] });
    const wrapper = mountEditor(ingredient);
    const menu = wrapper.get(".menu");
    expect(menu.text()).toBe("Clear Substitutions");
    await wrapper.get("button[title='Delete']").trigger("click");
    expect(menu.text()).toBe("Add Substitutions");
    expect(wrapper.find("button[title='Delete']").exists()).toBe(false);
    expect(wrapper.findComponent({ name: "RecipeIngredientSubstitutionEditor" }).exists()).toBe(false);
    await menu.trigger("click");
    expect(ingredient.substitutions).toEqual([{ substituteFoodId: null, note: "" }]);
    expect(menu.text()).toBe("Clear Substitutions");
    await menu.trigger("click");
    expect(ingredient.substitutions).toEqual([]);
  });

  test.each(["Enter", "Create"])("creates and selects a new substitute with %s", async (action) => {
    const ingredient = reactive<RecipeIngredient>({ food: vinegar, substitutions: [{ note: "to taste" }] });
    const wrapper = mountEditor(ingredient);
    const input = await searchFood(wrapper, "  lemon juice  ");
    expect(document.body.textContent).toContain("Press Enter to Create");
    if (action === "Enter") {
      await input.trigger("keydown", { key: "Enter" });
      await input.trigger("keyup", { key: "Enter" });
    }
    else {
      await wrapper.getComponent(BaseButton).trigger("click");
    }
    await flushPromises();
    expect(createOne).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ name: "lemon juice" }));
    expect(ingredient.food).toEqual(vinegar);
    expect(ingredient.substitutions?.[0]).toMatchObject({ substituteFoodId: "created", note: "to taste" });
    expect(input.element.value).toBe("lemon juice");
  });

  test("selects an existing food and keeps the note when the food is cleared", async () => {
    const ingredient = reactive<RecipeIngredient>({ substitutions: [{ note: "to taste" }] });
    const wrapper = mountEditor(ingredient);
    const input = await searchFood(wrapper, " VINEGAR ");
    expect(wrapper.findComponent(BaseButton).exists()).toBe(false);
    await input.trigger("keydown", { key: "Enter" });
    await input.trigger("keyup", { key: "Enter" });
    expect(ingredient.substitutions?.[0]?.substituteFoodId).toBe(vinegar.id);
    await input.setValue("");
    expect(ingredient.substitutions?.[0]).toMatchObject({ substituteFoodId: null, substituteFood: null, note: "to taste" });
    expect(wrapper.get(".menu").text()).toBe("Clear Substitutions");
    expect(createOne).not.toHaveBeenCalled();
  });

  test("ignores blank input and keeps a pending request on its own row", async () => {
    const ingredient = reactive<RecipeIngredient>({ substitutions: [{}, { note: "water" }] });
    const wrapper = mountEditor(ingredient);
    const input = await searchFood(wrapper, "  ");
    expect(wrapper.findComponent(BaseButton).exists()).toBe(false);
    await input.trigger("keyup", { key: "Enter" });
    expect(createOne).not.toHaveBeenCalled();

    const pending = Promise.withResolvers<typeof vinegar>();
    createOne.mockReturnValueOnce(pending.promise);
    await input.setValue("lemon juice");
    await input.trigger("keyup", { key: "Enter" });
    await input.trigger("keyup", { key: "Enter" });
    expect(createOne).toHaveBeenCalledTimes(1);
    await wrapper.get("button[title='Delete']").trigger("click");
    pending.resolve(makeIngredientFood({ id: "created", name: "lemon juice" }));
    await flushPromises();
    expect(ingredient.substitutions).toEqual([{ note: "water" }]);
  });

  test("creates a primary food without changing substitutions", async () => {
    const ingredient = reactive<RecipeIngredient>({ substitutions: [{ note: "water" }] });
    const wrapper = mountEditor(ingredient);
    const input = await searchFood(wrapper, "stock", "Choose Food");
    await input.trigger("keydown", { key: "Enter" });
    await input.trigger("keyup", { key: "Enter" });
    await flushPromises();
    expect(ingredient.food).toMatchObject({ id: "created", name: "stock" });
    expect(ingredient.substitutions).toEqual([{ note: "water" }]);
  });
});
