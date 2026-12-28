from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from mealie.schema.household.group_shopping_list import ShoppingListOut
from mealie.schema.recipe.recipe_ingredient import IngredientFoodSave, IngredientUnitSave, RecipeIngredient
from tests.utils import api_routes
from tests.utils.factories import random_string
from tests.utils.fixture_schemas import TestUser


def make_unit(user: TestUser, factor: float | None = None) -> dict:
    unit = user.repos.ingredient_units.create(
        IngredientUnitSave(
            name=random_string(10),
            group_id=user.group_id,
            standard_quantity=factor,
            standard_unit="gram" if factor else None,
            fraction=False,
        )
    )
    return unit.model_dump(mode="json", by_alias=True)


@pytest.fixture
def measured_recipe(api_client: TestClient, unique_user: TestUser) -> dict:
    food = unique_user.repos.ingredient_foods.create(
        IngredientFoodSave(name=random_string(10), group_id=unique_user.group_id)
    )
    kg, gram, cup, spoon = (make_unit(unique_user, factor) for factor in (1000, 1, None, None))
    ingredient = {
        "quantity": 1,
        "unit": kg,
        "food": food.model_dump(mode="json", by_alias=True),
        "additionalAmounts": [{"quantity": 250, "unit": gram}],
        "equivalents": [
            {"amounts": [{"quantity": 4, "unit": cup}, {"quantity": 2, "unit": spoon}]},
            {"amounts": [{"quantity": 1250, "unit": gram}]},
        ],
        "note": "sifted",
    }
    slug = api_client.post(api_routes.recipes, json={"name": random_string()}, headers=unique_user.token).json()
    response = api_client.patch(
        api_routes.recipes_slug(slug), json={"recipeIngredient": [ingredient]}, headers=unique_user.token
    )
    assert response.status_code == 200, response.text
    recipe = api_client.get(api_routes.recipes_slug(slug), headers=unique_user.token).json()
    line = recipe["recipeIngredient"][0]
    assert line["display"] == (
        f"1 {kg['name']} + 250 {gram['name']} (4 {cup['name']} + 2 {spoon['name']}) "
        f"(1250 {gram['name']}) {food.name} sifted"
    )
    return recipe


def test_round_trip(api_client: TestClient, unique_user: TestUser, measured_recipe: dict) -> None:
    slug = measured_recipe["slug"]
    headers = unique_user.token
    line = measured_recipe["recipeIngredient"][0]
    duplicate = api_client.post(
        api_routes.recipes_slug_duplicate(slug), json={"name": random_string()}, headers=headers
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["recipeIngredient"][0]["display"] == line["display"]
    export = api_client.get(api_routes.recipes_slug_exports(slug), params={"template_name": "zip"}, headers=headers)
    imported = api_client.post(api_routes.recipes_create_zip, files={"archive": export.content}, headers=headers)
    assert imported.status_code == 201
    copy = api_client.get(api_routes.recipes_slug(imported.json()), headers=headers).json()
    assert copy["recipeIngredient"][0]["equivalents"] == line["equivalents"]
    assert copy["recipeIngredient"][0]["additionalAmounts"] == line["additionalAmounts"]


@pytest.mark.parametrize("method", ["put", "patch"])
def test_omitted_vs_empty(api_client: TestClient, unique_user: TestUser, measured_recipe: dict, method: str) -> None:
    line = measured_recipe["recipeIngredient"][0]
    extras = line.pop("additionalAmounts")
    equivalents = line.pop("equivalents")
    url = api_routes.recipes_slug(measured_recipe["slug"])
    for clear in [False, True]:
        if clear:
            line.update(additionalAmounts=[], equivalents=[])
        response = api_client.request(method, url, json=measured_recipe, headers=unique_user.token)
        assert response.status_code == 200
        saved = response.json()["recipeIngredient"][0]
        assert saved["additionalAmounts"] == ([] if clear else extras)
        assert saved["equivalents"] == ([] if clear else equivalents)


def test_other_group_unit(
    api_client: TestClient, unique_user: TestUser, g2_user: TestUser, measured_recipe: dict
) -> None:
    line = measured_recipe["recipeIngredient"][0]
    line["equivalents"][0]["amounts"][0]["unit"] = make_unit(g2_user)
    url = api_routes.recipes_slug(measured_recipe["slug"])
    response = api_client.put(url, json=measured_recipe, headers=unique_user.token)
    assert response.status_code == 404
    assert api_client.get(url, headers=unique_user.token).json()["recipeIngredient"][0]["display"] == line["display"]


@pytest.mark.parametrize("custom", [True, False])
def test_shopping_amounts(
    api_client: TestClient, unique_user: TestUser, measured_recipe: dict, shopping_list: ShoppingListOut, custom: bool
) -> None:
    recipe_id = measured_recipe["id"]
    payload = {"recipeId": recipe_id, "recipeIncrementQuantity": 2}
    if custom:
        lines = measured_recipe["recipeIngredient"]
        lines[0]["additionalAmounts"].append({"quantity": 3, "unit": make_unit(unique_user)})
        payload["recipeIngredients"] = lines

    headers = unique_user.token
    response = api_client.post(
        api_routes.households_shopping_lists_item_id_recipe(shopping_list.id), json=[payload], headers=headers
    )
    assert response.status_code == 200, response.text
    items = api_client.get(api_routes.households_shopping_lists_item_id(shopping_list.id), headers=headers).json()[
        "listItems"
    ]
    assert sorted(item["quantity"] for item in items) == ([2.5, 6] if custom else [2.5])
    for item in items:
        assert len(item["recipeReferences"]) == 1
        assert item["recipeReferences"][0]["recipeQuantity"] == item["quantity"] / 2
    url = api_routes.households_shopping_lists_item_id_recipe_recipe_id_delete(shopping_list.id, recipe_id)
    items = api_client.post(url, headers=headers).json()["listItems"]
    assert sorted(item["quantity"] for item in items) == ([1.25, 3] if custom else [1.25])
    assert api_client.post(url, headers=headers).json()["listItems"] == []


def test_invalid_measurements() -> None:
    unit = {"id": uuid4(), "name": "cup"}
    for value in (0, -1, float("inf")):
        with pytest.raises(ValidationError):
            RecipeIngredient.model_validate({"quantity": 1, "additionalAmounts": [{"quantity": value, "unit": unit}]})
    with pytest.raises(ValidationError):
        RecipeIngredient.model_validate({"quantity": 1, "equivalents": [{"amounts": []}]})


def test_merge_unit(api_client: TestClient, unique_user: TestUser, measured_recipe: dict) -> None:
    headers = unique_user.token
    source = measured_recipe["recipeIngredient"][0]["additionalAmounts"][0]["unit"]
    target = make_unit(unique_user, 1)
    assert api_client.delete(api_routes.units_item_id(source["id"]), headers=headers).status_code == 409
    merged = api_client.put(
        f"{api_routes.units}/merge", json={"fromUnit": source["id"], "toUnit": target["id"]}, headers=headers
    )
    assert merged.status_code == 200
    recipe = api_client.get(api_routes.recipes_slug(measured_recipe["slug"]), headers=headers).json()
    line = recipe["recipeIngredient"][0]
    assert line["additionalAmounts"][0]["unit"]["id"] == target["id"]
    assert line["equivalents"][1]["amounts"][0]["unit"]["id"] == target["id"]


def test_parse_and_save_measurements(api_client: TestClient, unique_user: TestUser) -> None:
    headers = unique_user.token
    units = {
        name: unique_user.repos.ingredient_units.create(IngredientUnitSave(group_id=unique_user.group_id, name=name))
        for name in ("cup", "tablespoon", "gram")
    }
    unique_user.repos.ingredient_foods.create(IngredientFoodSave(group_id=unique_user.group_id, name="flour"))
    source = "1 cup plus 2 tablespoons (134g) flour, sifted"
    response = api_client.post(
        api_routes.parser_ingredients, json={"parser": "nlp", "ingredients": [source]}, headers=headers
    )
    assert response.status_code == 200, response.text
    ingredient = response.json()[0]["ingredient"]
    slug = api_client.post(api_routes.recipes, json={"name": random_string()}, headers=headers).json()
    url = api_routes.recipes_slug(slug)
    response = api_client.patch(url, json={"recipeIngredient": [ingredient]}, headers=headers)
    assert response.status_code == 200, response.text
    saved = api_client.get(url, headers=headers).json()["recipeIngredient"][0]
    assert saved["originalText"] == source
    assert saved["note"] == "sifted"
    assert saved["unit"]["id"] == str(units["cup"].id)
    (extra,) = saved["additionalAmounts"]
    assert (extra["quantity"], extra["unit"]["id"]) == (2, str(units["tablespoon"].id))
    (equivalent,) = saved["equivalents"][0]["amounts"]
    assert (equivalent["quantity"], equivalent["unit"]["id"]) == (134, str(units["gram"].id))


def add_batch(
    client: TestClient, user: TestUser, shopping: ShoppingListOut, recipe: dict, line: dict, scale: float = 1
) -> None:
    payload = {"recipeId": recipe["id"], "recipeIncrementQuantity": scale, "recipeIngredients": [line]}
    result = client.post(
        api_routes.households_shopping_lists_item_id_recipe(shopping.id), json=[payload], headers=user.token
    )
    assert result.status_code == 200, result.text


@pytest.mark.parametrize("second_scale", [1, 2.5])
def test_remove_one_of_two_choices(
    api_client: TestClient,
    unique_user: TestUser,
    measured_recipe: dict,
    shopping_list: ShoppingListOut,
    second_scale: float,
) -> None:
    line = measured_recipe["recipeIngredient"][0]
    primary = {**line, "equivalents": []}
    first, *rest = line["equivalents"][0]["amounts"]
    alternative = {**primary, **first, "additionalAmounts": rest}
    add_batch(api_client, unique_user, shopping_list, measured_recipe, primary)
    add_batch(api_client, unique_user, shopping_list, measured_recipe, alternative, second_scale)
    url = api_routes.households_shopping_lists_item_id(shopping_list.id)
    before = api_client.get(url, headers=unique_user.token).json()
    assert before["recipeReferences"][0]["recipeQuantity"] == 1 + second_scale
    assert sorted(it["quantity"] for it in before["listItems"]) == [1.25, 2 * second_scale, 4 * second_scale]

    remove = api_routes.households_shopping_lists_item_id_recipe_recipe_id_delete(
        shopping_list.id, measured_recipe["id"]
    )
    if second_scale > 1:
        # A third batch reuses the first unit after a gap. Unwind across that boundary.
        add_batch(api_client, unique_user, shopping_list, measured_recipe, primary, 0.5)
        result = api_client.post(remove, headers=unique_user.token, json={"recipeDecrementQuantity": 2})
        assert result.status_code == 200
        assert sorted(it["quantity"] for it in result.json()["listItems"]) == [1.25, 2, 4]

    after = api_client.post(remove, headers=unique_user.token).json()
    assert [it["quantity"] for it in after["listItems"]] == [1.25]
    assert [ref["recipeQuantity"] for ref in after["recipeReferences"]] == [1]
    assert not api_client.post(remove, headers=unique_user.token).json()["listItems"]


def test_remove_rounded_equivalent_in_same_unit(
    api_client: TestClient, unique_user: TestUser, measured_recipe: dict, shopping_list: ShoppingListOut
) -> None:
    line = measured_recipe["recipeIngredient"][0]
    primary = {**line, "equivalents": []}
    grams = line["equivalents"][1]["amounts"][0]["unit"]
    alternative = {**primary, "unit": grams, "quantity": 1240, "additionalAmounts": []}
    add_batch(api_client, unique_user, shopping_list, measured_recipe, primary)
    add_batch(api_client, unique_user, shopping_list, measured_recipe, alternative)
    remove = api_routes.households_shopping_lists_item_id_recipe_recipe_id_delete(
        shopping_list.id, measured_recipe["id"]
    )
    after = api_client.post(remove, headers=unique_user.token).json()
    assert [it["quantity"] for it in after["listItems"]] == pytest.approx([1.25])
    assert not api_client.post(remove, headers=unique_user.token).json()["listItems"]


def test_keep_weight_ounce_separate(
    api_client: TestClient, unique_user: TestUser, measured_recipe: dict, shopping_list: ShoppingListOut
) -> None:
    def unit(name: str) -> dict:
        saved = unique_user.repos.ingredient_units.create(
            IngredientUnitSave(
                name=random_string(10), group_id=unique_user.group_id, standard_quantity=1, standard_unit=name
            )
        )
        return saved.model_dump(mode="json", by_alias=True)

    line = {
        **measured_recipe["recipeIngredient"][0],
        "unit": unit("cup"),
        "additionalAmounts": [{"quantity": 1, "unit": unit("ounce")}],
        "equivalents": [],
    }
    add_batch(api_client, unique_user, shopping_list, measured_recipe, line)
    data = api_client.get(
        api_routes.households_shopping_lists_item_id(shopping_list.id), headers=unique_user.token
    ).json()
    assert {it["unit"]["standardUnit"]: it["quantity"] for it in data["listItems"]} == {"cup": 1, "ounce": 1}


def test_shopping_adds_upper_bound_plus_extra_once(
    api_client: TestClient, unique_user: TestUser, measured_recipe: dict, shopping_list: ShoppingListOut
) -> None:
    line = {**measured_recipe["recipeIngredient"][0], "quantityMax": 2}
    add_batch(api_client, unique_user, shopping_list, measured_recipe, line, scale=2)
    url = api_routes.households_shopping_lists_item_id(shopping_list.id)
    data = api_client.get(url, headers=unique_user.token).json()
    assert [it["quantity"] for it in data["listItems"]] == [4.5]
    remove = api_routes.households_shopping_lists_item_id_recipe_recipe_id_delete(
        shopping_list.id, measured_recipe["id"]
    )
    after = api_client.post(remove, headers=unique_user.token).json()
    assert [it["quantity"] for it in after["listItems"]] == [2.25]
