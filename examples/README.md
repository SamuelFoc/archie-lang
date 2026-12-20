# Archie examples

One example per version, named after the version that introduced the
features it exercises. Each example is a regular project directory plus an
`expected.json` with entry arguments and expected results (checked by
`backend/tests/test_examples.py`).

| Example | Version | Exercises | Provider |
| --- | --- | --- | --- |
| [v0.0.1-hello-world](v0.0.1-hello-world) | Layer 1 | Creating, editing, saving and reopening a project | Demo |
| [v0.0.2-greeting](v0.0.2-greeting) | Layer 2 | Building and running; entry-method parameters | Demo |
| [v0.0.3-greeter](v0.0.3-greeter) | Layer 3 | Components with dependencies (Application → Greeter) | Demo |
| [v0.0.4-password-checker](v0.0.4-password-checker) | Layer 4 | LLM compilation of a three-component chain | OpenAI |
| [v0.0.5-money](v0.0.5-money) | Layer 5 | Dataclasses (fields, factory, methods) and `List[String]` | OpenAI |
| [v0.0.6-cart](v0.0.6-cart) | Layer 6 | Component state, `uses`, `Map[String, Cart]` | OpenAI |
| [v0.0.7-checkout](v0.0.7-checkout) | Layer 7 | Interface, settings, composition (`bind`, `instance`) | OpenAI |
| [v0.0.8-greetings](v0.0.8-greetings) | Layer 8 | Incremental builds: build twice → everything cached | Demo |
| [v0.0.9-word-counter](v0.0.9-word-counter) | Layer 9 | Declarative tests on methods (press Test) | OpenAI |
| [v0.0.10-text-analyzer](v0.0.10-text-analyzer) | Layer 10 | Structured data between components, `Optional[String]` | OpenAI |
| [v0.1.0-expense-report](v0.1.0-expense-report) | Layer 11 (MVP) | Everything together: Optional factory, Map totals, an interface with a testing composition, tests on every method | OpenAI |
| [v0.1.1-order-calculator](v0.1.1-order-calculator) | Layer 12 | Decimal money with half-up VAT, DateTime/Date/Duration due dates, an `OrderStatus` enum, bounded fields and a declared `InvalidOrder` error with tests that expect it | OpenAI |

## Open an example in the IDE

Copy it into the workspace:

```sh
cp -R examples/v0.0.5-money workspace/
```

Reload the IDE and choose it in the project selector. `expected.json` is
ignored by the IDE.

## Run the checks

```sh
cd backend
uv run pytest tests/test_examples.py                     # validation + Demo examples (Docker)
ARCHIE_LLM_SMOKE_TEST=1 uv run --env-file ../.env pytest tests/test_examples.py   # + LLM examples
```
