from unittest.mock import AsyncMock

import pytest
from pydantic import UUID4
from sqlalchemy.orm import Session

from mealie.lang.providers import get_locale_provider
from mealie.repos.repository_factory import AllRepositories
from mealie.schema.openai.recipe_ingredient import OpenAIIngredient, OpenAIIngredients
from mealie.schema.recipe.recipe_ingredient import IngredientUnitAliasCreate, IngredientUnitSave
from mealie.services.parser_services.ingredient_parser import NLPParser
from mealie.services.parser_services.openai.parser import OpenAIParser


@pytest.fixture
def parser(unique_db: AllRepositories, unique_local_group_id: UUID4, session: Session) -> NLPParser:
    unique_db.ingredient_units.create_many(
        [
            IngredientUnitSave(group_id=unique_local_group_id, name=name, abbreviation=abbr)
            for name, abbr in [
                ("cup", "C"),
                ("gram", "g"),
                ("pound", "lb"),
                ("ounce", "oz"),
                ("teaspoon", "tsp"),
                ("tablespoon", "tbsp"),
            ]
        ]
        + [
            IngredientUnitSave(
                group_id=unique_local_group_id, name="millilitre", aliases=[IngredientUnitAliasCreate(name="ml")]
            )
        ]
    )
    return NLPParser(unique_local_group_id, session, get_locale_provider())


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "source,additional,equivalents",
    [
        ("1 cup plus 1/2 tbsp sugar", [(0.5, "tablespoon")], []),
        ("1 cup plus 1 tbsp sugar", [(1, "tablespoon")], []),
        ("1 lb 2 oz butter", [(2, "ounce")], []),
        ("1 cup + 2 tbsp + 1 tsp flour", [(2, "tablespoon"), (1, "teaspoon")], []),
        ("120g (1 C) all-purpose flour", [], [[(1, "cup")]]),
        ("1 C (120g) all-purpose flour", [], [[(120, "gram")]]),
        ("1 cup/120g flour", [], [[(120, "gram")]]),
        ("1 cup flour (120 g)", [], [[(120, "gram")]]),
        ("1 cup (120g) (4 oz) flour", [], [[(120, "gram")], [(4, "ounce")]]),
        ("1 cup + 2 tbsp (134g) flour", [(2, "tablespoon")], [[(134, "gram")]]),
        ("153 grams 00 flour (1 cup plus 1 tablespoon)", [], [[(1, "cup"), (1, "tablespoon")]]),
        ("2 tablespoons (30ml) vegetable oil", [], [[(30, "millilitre")]]),
    ],
)
async def test_parse_measurements(
    parser: NLPParser, source: str, additional: list[tuple[float, str]], equivalents: list[list[tuple[float, str]]]
) -> None:
    result = await parser.parse_one(source)
    ing = result.ingredient
    assert result.input == ing.original_text == source
    assert not ing.note and not ing.substitutions
    assert [(a.quantity, a.unit.name) for a in ing.additional_amounts] == additional
    assert [[(a.quantity, a.unit.name) for a in group.amounts] for group in ing.equivalents] == equivalents
    assert ing.measurement_suffix() in ing.display
    assert result.confidence.average
    assert not result.has_unresolved_amounts


@pytest.mark.asyncio
async def test_preserve_notes_and_substitutions(parser: NLPParser) -> None:
    ing = (await parser.parse_one("1 cup + 2 tbsp (134 g) flour, sifted")).ingredient
    assert ing.note == "sifted"
    assert ing.additional_amounts[0].quantity == 2
    assert ing.equivalents[0].amounts[0].quantity == 134

    ing = (await parser.parse_one("1 cup (120g) flour or starch")).ingredient
    assert ing.substitutions[0].note == "starch"
    assert ing.equivalents[0].amounts[0].quantity == 120


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "source",
    [
        "2 (14 oz) cans tomatoes",
        "2 cans (14 oz) tomatoes",
        "1 cup minus 1 tbsp flour",
        "1 cup flour, plus 2 tbsp for dusting",
        "1 cup (120-140 g) flour",
        "1 cup (about 120 g) flour",
        "1 cup fresh basil or 2 tablespoons dried basil",
        "1 tablespoon fresh lemon juice, plus 2 teaspoons zest",
        "1 cup (2 kg) flour",
    ],
)
async def test_not_measurements(parser: NLPParser, source: str) -> None:
    ing = (await parser.parse_one(source)).ingredient
    assert not ing.additional_amounts and not ing.equivalents
    assert ing.original_text == source
    assert ing.note or ing.substitutions


@pytest.mark.asyncio
async def test_unresolved_sum_keeps_the_operator(parser: NLPParser) -> None:
    ing = (await parser.parse_one("1 cup plus 2 tablespoons (134kg) flour")).ingredient
    assert not ing.additional_amounts and not ing.equivalents
    assert ing.note and "+ 2 tablespoons" in ing.note and "134 kg" in ing.note


@pytest.mark.asyncio
async def test_ai_measurements(parser: NLPParser, monkeypatch: pytest.MonkeyPatch) -> None:
    ai = OpenAIParser(parser.group_id, parser.session, parser.translator)
    response = OpenAIIngredients.model_validate(
        {
            "ingredients": [
                {
                    "quantity": 1,
                    "unit": "cup",
                    "food": "flour",
                    "note": "sifted",
                    "additional_amounts": [{"quantity": 0.5, "unit": "tbsp"}],
                    "equivalents": [{"amounts": [{"quantity": 124, "unit": "g"}]}],
                },
                {
                    "quantity": 134,
                    "unit": "g",
                    "food": "flour",
                    "equivalents": [{"amounts": [{"quantity": 1, "unit": "cup"}, {"quantity": 2, "unit": "tbsp"}]}],
                },
            ]
        }
    )
    monkeypatch.setattr(ai, "_parse", AsyncMock(return_value=response))
    mixed, equivalent = await ai.parse(["1 cup + ½ tbsp (124g) flour, sifted", "134g (1 cup + 2 tbsp) flour"])
    assert mixed.ingredient.note == "sifted"
    assert mixed.ingredient.additional_amounts[0].quantity == 0.5
    assert mixed.ingredient.equivalents[0].amounts[0].unit.name == "gram"
    assert [a.unit.name for a in equivalent.ingredient.equivalents[0].amounts] == ["cup", "tablespoon"]


@pytest.mark.parametrize(
    "source,quantity,unit",
    [
        ("1 cup flour", 120, "g"),
        ("1 cup flour", 1, "cup"),
        ("1 cup (1/2 g) flour", 2, "g"),
        ("1 cup (100-120 g) flour", 120, "g"),
        ("1 cup (120 g) flour", 20, "g"),
        ("1 cup (120 kg) flour", 120, "kg"),
        ("1 cup (0 g) flour", 0, "g"),
    ],
)
def test_ai_unverified_measurements(parser: NLPParser, source: str, quantity: float, unit: str) -> None:
    ai = OpenAIParser(parser.group_id, parser.session, parser.translator)
    response = OpenAIIngredients.model_validate(
        {
            "ingredients": [
                {
                    "quantity": 1,
                    "unit": "cup",
                    "food": "flour",
                    "equivalents": [{"amounts": [{"quantity": quantity, "unit": unit}]}],
                }
            ]
        }
    )
    result = ai._convert_ingredient(source, response.ingredients[0])
    assert result.confidence.average == 0
    assert result.ingredient.note == source
    assert not result.ingredient.equivalents


@pytest.mark.parametrize(
    "source",
    [
        "2 packets (5 g) yeast",
        "2 bags (20 g) cocoa",
        "2 cartons (500 ml) stock",
        "2 bottles (750 ml) wine",
        "2 sticks (4 oz) butter",
        "2 bars (100 g) chocolate",
        "2 packs (100g) noodles",
    ],
)
@pytest.mark.asyncio
async def test_ambiguous_pack_size(parser: NLPParser, source: str) -> None:
    result = await parser.parse_one(source)
    assert not result.ingredient.equivalents
    assert result.ingredient.original_text == source
    assert result.ingredient.note and result.has_unresolved_amounts
    assert not result.ingredient.substitutions


@pytest.mark.parametrize(
    "source", ["1 cup (120 g) flour", "1 cup flour, plus 120 g sugar", "1 cup flour or 120 g starch"]
)
def test_ai_cannot_count_equivalent_twice(parser: NLPParser, source: str) -> None:
    ai = OpenAIParser(parser.group_id, parser.session, parser.translator)
    wrong = OpenAIIngredient.model_validate(
        {"quantity": 1, "unit": "cup", "food": "flour", "additional_amounts": [{"quantity": 120, "unit": "g"}]}
    )
    result = ai._convert_ingredient(source, wrong)
    assert not result.ingredient.additional_amounts
    assert result.confidence.average == 0
    assert result.ingredient.note == source


@pytest.mark.asyncio
async def test_range_with_authored_measurements(parser: NLPParser) -> None:
    result = await parser.parse_one("1-2 cups + 2 tbsp (250 g) flour")
    line = result.ingredient
    assert (line.quantity, line.quantity_max) == (1, 2)
    assert line.additional_amounts[0].quantity == 2
    assert line.equivalents[0].amounts[0].quantity == 250
    assert not result.has_unresolved_amounts

    secondary = await parser.parse_one("1 cup + 1-2 tbsp flour")
    assert secondary.has_unresolved_amounts
    assert secondary.ingredient.quantity_max is None
    assert secondary.ingredient.note and not secondary.ingredient.additional_amounts


def test_ai_range_with_equivalent(parser: NLPParser) -> None:
    ai = OpenAIParser(parser.group_id, parser.session, parser.translator)
    proposed = OpenAIIngredient.model_validate(
        {
            "quantity": 1,
            "quantity_max": 2,
            "unit": "cup",
            "food": "flour",
            "equivalents": [{"amounts": [{"quantity": 250, "unit": "g"}]}],
        }
    )
    result = ai._convert_ingredient("1-2 cups (250 g) flour", proposed)
    assert result.ingredient.quantity_max == 2
    assert result.ingredient.equivalents[0].amounts[0].quantity == 250
