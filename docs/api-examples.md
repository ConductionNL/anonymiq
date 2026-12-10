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

## Image regions

Objects (signatures, faces, number plates) in one page image, in OpenRegister's region shape. A class is offered only when its model is loaded and its measured recall reaches the floor. Today that is SIGNATURE only: read `detector.classes` in the answer, and do not take an absent face or plate as a clean page. With no class offered the route answers 503, never an empty 200.

```bash
curl -s -u USER:PASS -X POST BASE/api/v1/image/regions \
  -H 'Content-Type: application/json' \
  -d "{\"image\": \"$(base64 -w0 page.png)\", \"page\": 2}"
curl -s -u USER:PASS BASE/api/v1/image/regions/about
```

An undecodable image answers 422, an image over 40 megapixels or 25 MB 413, a model timeout 503. The about answer lists the models (licence, sha256) and the per-class `evaluation`.

Example answer:

```json
{"regions": [{"page": 2, "box": {"x": 0.40, "y": 0.71, "w": 0.31, "h": 0.07}, "entityType": "SIGNATURE", "confidence": 0.89}],
 "detector": {"name": "anonymiq-image-regions", "version": "0.1.0", "classes": ["SIGNATURE"]}}
```

