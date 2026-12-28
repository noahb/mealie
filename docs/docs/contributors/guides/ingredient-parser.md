# Improving the Ingredient Parser

Mealie has three ingredient parsers. The user selects one in the ingredient parser dialog.

| Parser | Value | Code |
|--------|-------|------|
| Natural Language Processor | `nlp` | `NLPParser` in `mealie/services/parser_services/ingredient_parser.py` |
| Brute Parser | `brute` | `BruteForceParser` in the same file, and `mealie/services/parser_services/brute/` |
| AI Parser | `openai` | `mealie/services/parser_services/openai/`. The UI shows it only when the group has an [AI provider](../../documentation/getting-started/installation/ai-providers.md). |

The UI selects the Natural Language Processor by default for English, and the Brute Parser for other languages.

All parsers extend `ABCIngredientParser` in `mealie/services/parser_services/_base.py`. After a parser reads an ingredient, it calls `find_ingredient_match` from the base class. This method matches the food and the unit to the foods and units of the group.

## Quantity ranges

For a range such as `2–3 eggs`, set `RecipeIngredient.quantity` to 2 and `quantity_max` to 3. For a single value, leave `quantity_max` null. Keep the original sentence in `original_text`. Do not repeat the range in the note.

The recipe API uses `quantity` and `quantityMax`. Clients must retain both fields when they replace the ingredient list. An older client that sends only `quantity` removes the maximum. A PATCH that omits the ingredient list preserves both values.

## The Natural Language Processor

The Natural Language Processor uses the [ingredient-parser](https://github.com/strangetom/ingredient-parser) Python package (`ingredient-parser-nlp` in `pyproject.toml`). The package contains the trained model, so Mealie does not train or download a model. The model is trained on English recipes.

`NLPParser` does these steps:

1. It gives the names and abbreviations of the group's units to the package as custom units.
2. It uses the first amount as the quantity and the unit.
3. It puts the size, preparation, comment, and purpose into the note. It keeps unrecognized extra amounts in the note.
4. It changes alternative ingredients (for example "stock or broth") into substitutions.

If the package reads an ingredient sentence incorrectly, report the problem to the [ingredient-parser project](https://github.com/strangetom/ingredient-parser/issues). If Mealie changes a correct result into an incorrect one, change `NLPParser` in Mealie.

## Multiple measurements in the recipe API

The recipe editor accepts multiple measurements for one ingredient. The NLP and AI parsers recognize sums and equivalent totals. They resolve extra units against the group's names, abbreviations and aliases. They never calculate an equivalent from a conversion factor.

The NLP parser uses the package's composite amounts for sums such as `1 lb 2 oz`. For separate amounts, it checks the connecting tokens before assigning an amount to an alternative food. A package size such as `2 (14 oz) cans` stays in the note. When the NLP parser leaves extra amounts in the note, it sets `hasUnresolvedAmounts` so that the editor requests review even when the parser recognized the words with high confidence.

The AI parser checks the proposed quantities, units and grouping against the NLP parser's reading of the source. For example, `1 cup (120 g) flour` cannot become `1 cup + 120 g flour`. If the two readings disagree, the original line goes to review. The Brute Parser does not extract structured measurements.

For `1 cup + 2 tbsp (134 g) flour`, set the primary quantity to 1 and the unit to cup.

- Put the 2 tbsp amount in `additionalAmounts`. The shopping list adds these amounts to the primary quantity.
- Put the 134 g amount in `equivalents[0].amounts`. Each equivalent describes the full measurement. The shopping list counts only the measurement the user selects. It uses the primary by default.

Each amount contains a positive `quantity` and a `unit` object from the group's units. Each equivalent needs at least one amount.

Shopping list item references use `recipeScaleStart` to record the recipe scale already on the list when the item was added. For example, if a user adds one batch in cups and then two batches in grams, the cups start at 0 and the grams start at 1. Removing one batch leaves the cups and one batch in grams. Preserve the references when updating an item.

Keep the ingredient's `referenceId` when you edit a recipe. Mealie uses this ID to retain each collection that a client omits. Send an empty array to clear a collection.

## Testing

The parser tests are in `tests/unit_tests/services_tests/ingredient_parser/`. Each parser has a test file. These tests run in CI with the other tests.

Add a test case for each problem that you fix. To run only the parser tests:

```bash
mise run py:test -- tests/unit_tests/services_tests/ingredient_parser
```

In your PR, give the ingredient sentences, the result before your change, and the result after your change.

## Alternative Parsers

To add a parser:

1. Make a class that extends `ABCIngredientParser` and implements `parse_one` and `parse`.
2. Add a value to the `RegisteredParser` enum in `mealie/schema/recipe/recipe_ingredient.py`.
3. Add the class to `__registrar` in `mealie/services/parser_services/ingredient_parser.py`. `get_parser` uses this dictionary.
4. Run `mise run dev:generate` to update the TypeScript types.
5. Add the parser to `availableParsers` in `frontend/app/composables/recipes/use-parse-ingredients-dialog.ts`. Add its label to `frontend/app/lang/messages/en-US.json`.

## Links

- [ingredient-parser on GitHub](https://github.com/strangetom/ingredient-parser)
- [ingredient-parser documentation](https://ingredient-parser.readthedocs.io/en/latest/)
