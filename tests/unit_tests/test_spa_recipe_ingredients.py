import json

import pytest
from bs4 import BeautifulSoup

from mealie.routes import spa
from tests.utils.factories import build_recipe


@pytest.mark.parametrize(
    "ingredient, expected",
    [
        (
            {
                "quantity": 2.5,
                "unit": {"name": "Deziliter", "abbreviation": "dl", "useAbbreviation": True},
                "food": {"name": "Milch"},
            },
            "2.5 dl Milch",
        ),
        (
            {
                "quantity": 200,
                "unit": {"name": "Gramm", "abbreviation": "g", "useAbbreviation": True},
                "food": {"name": "Lauch"},
                "note": "in feinen Streifen",
            },
            "200 g Lauch, in feinen Streifen",
        ),
        ({"quantity": 2, "food": {"name": "Ei"}}, "2 Ei"),
        (
            {
                "quantity": 0.5,
                "quantityMax": 2,
                "unit": {"name": "cup", "pluralName": "cups", "fraction": True},
                "food": {"name": "milk"},
            },
            "0.5-2 cups milk",
        ),
        ({"quantity": 0.5, "unit": {"name": "cup", "fraction": True}, "food": {"name": "milk"}}, "0.5 cup milk"),
        ({"quantity": 2, "unit": {"name": "cup", "pluralName": "cups"}, "food": {"name": "milk"}}, "2 cups milk"),
        (
            {
                "quantity": 2,
                "unit": {
                    "name": "tablespoon",
                    "abbreviation": "tbsp",
                    "pluralAbbreviation": "tbsps",
                    "useAbbreviation": True,
                },
            },
            "2 tbsps",
        ),
        ({"quantity": 1, "unit": {"name": "cup", "useAbbreviation": True}, "food": {"name": "milk"}}, "1 cup milk"),
        ({"food": {"name": "Pfeffer"}}, "Pfeffer"),
        ({"note": "salt to taste"}, "salt to taste"),
        ({}, ""),
    ],
)
def test_recipe_ingredient_jsonld(ingredient: dict, expected: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(spa, "__contents", "<html><head></head><body></body></html>")
    recipe = build_recipe(name="Test recipe", recipe_ingredient=[ingredient])

    soup = BeautifulSoup(spa.content_with_meta("home", recipe), "html.parser")
    script = soup.find("script", type="application/ld+json")
    assert script is not None
    assert json.loads(script.text)["recipeIngredient"] == [expected]


def test_measurement_groups_in_jsonld(monkeypatch: pytest.MonkeyPatch) -> None:
    from uuid import uuid4

    monkeypatch.setattr(spa, "__contents", "<html><head></head><body></body></html>")
    recipe = build_recipe(
        name="Bread",
        recipe_ingredient=[
            {
                "quantity": 1,
                "unit": {"name": "cup"},
                "food": {"name": "flour"},
                "additionalAmounts": [{"quantity": 2, "unit": {"id": uuid4(), "name": "tbsp"}}],
                "equivalents": [{"amounts": [{"quantity": 134, "unit": {"id": uuid4(), "name": "g"}}]}],
                "note": "sifted",
            }
        ],
    )
    script = BeautifulSoup(spa.content_with_meta("home", recipe), "html.parser").find(
        "script", type="application/ld+json"
    )
    assert script is not None
    assert json.loads(script.text)["recipeIngredient"] == ["1 cup + 2 tbsp (134 g) flour, sifted"]


def test_machine_readable_extra_fraction(monkeypatch: pytest.MonkeyPatch) -> None:
    from uuid import uuid4

    monkeypatch.setattr(spa, "__contents", "<html><head></head><body></body></html>")
    line = {
        "quantity": 1,
        "unit": {"name": "cup"},
        "food": {"name": "sugar"},
        "additionalAmounts": [{"quantity": 0.5, "unit": {"id": uuid4(), "name": "tbsp", "fraction": True}}],
    }
    line["equivalents"] = [{"amounts": [{"quantity": 1.25, "unit": {"id": uuid4(), "name": "oz", "fraction": True}}]}]
    recipe = build_recipe(name="Cake", recipe_ingredient=[line])
    script = BeautifulSoup(spa.content_with_meta("home", recipe), "html.parser").find(
        "script", type="application/ld+json"
    )
    assert script is not None
    assert json.loads(script.text)["recipeIngredient"] == ["1 cup + 0.5 tbsp (1.25 oz) sugar"]
