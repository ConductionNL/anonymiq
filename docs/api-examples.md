# Anonymiq – API voorbeelden (curl)

Snelle voorbeelden om de API buiten Swagger te testen.

## Base URLs
- Prod: https://api.openanonymiser.commonground.nu
- Staging: https://api.openanonymiser.accept.commonground.nu

Vervang BASE door één van bovenstaande.

## Health
```bash
curl -s BASE/api/v1/health
```

## Analyze Text
```bash
curl -s -X POST BASE/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Jan Jansen woont op Kerkstraat 10, 1234 AB Amsterdam. IBAN: NL91ABNA0417164300.",
    "language": "nl",
    "entities": ["PERSON","IBAN","ADDRESS"]
  }'
```

Met engine override:
```bash
curl -s -X POST BASE/api/v1/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Bel 0612345678 of mail jan@example.com",
    "nlp_engine": "spacy"
  }'
```

## Anonymize Text
```bash
curl -s -X POST BASE/api/v1/anonymize \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Mail Jan op jan.jansen@example.com of bel 0612345678.",
    "language": "nl",
    "anonymization_strategy": "replace"
  }'
```

## Documenten

Upload:
```bash
curl -s -X POST \
  -F "files=@test.pdf" \
  BASE/api/v1/documents/upload
```

Anonymize (met het teruggegeven id):
```bash
curl -s -X POST \
  -H "Content-Type: application/json" \
  -d '{"pii_entities_to_anonymize":["PERSON","EMAIL","PHONE_NUMBER","IBAN","ADDRESS"]}' \
  BASE/api/v1/documents/<FILE_ID>/anonymize
```

Download:
```bash
curl -L -o output.pdf BASE/api/v1/documents/<FILE_ID>/download
```

## Entity types

The entity types the service can report, for an NLP engine (read-only, loads no model):

```bash
curl -s -u USER:PASS "BASE/api/v1/entity-types?nlp_engine=spacy"
```

`requestable_entity_types` are the values the `entities` filter of /analyze and /anonymize accepts; `pattern_entity_types` come from the pattern recognizers, which run on every analysis; `entity_types` is both without duplicates. An unknown `nlp_engine` answers 400.
