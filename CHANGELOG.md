# Changelog

Alle belangrijke wijzigingen in dit project worden in dit bestand gedocumenteerd.

De opmaak is gebaseerd op [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) en dit project maakt gebruik van [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- `GET /api/v1/entity-types` (HTTP Basic, laadt geen model): de entiteittypen die de service kan rapporteren voor een NLP-engine (`?nlp_engine=spacy|transformers`), als `requestable_entity_types` (wat het `entities`-filter van /analyze en /anonymize accepteert), `pattern_entity_types` (de patroonherkenners, die bij elke analyse draaien) en `entity_types` (beide, zonder dubbelen). Een onbekende engine geeft 400.

## [1.2.0] - 2025-01-30

### Added
- String-based endpoints: `/api/v1/analyze` en `/api/v1/anonymize`
- Consistente response format tussen document en string endpoints
- Pre-download van transformers models tijdens Docker build

### Fixed
- Gescheiden NLP engines voor custom analyse vs Presidio patterns
- Verbeterde architectuur met modulaire text analyzer
- Performance optimalisatie door model pre-loading

### Changed
- Docker build proces geoptimaliseerd voor snellere startup
- Deployment setup met staging/production branches
- ArgoCD configuratie voor geautomatiseerde deployments

### Technical
- Presidio framework geïntegreerd voor PII detectie
- Dual NLP engine support (SpaCy + Transformers)
- Kubernetes deployment met Helm charts

## [1.1.0] - 2025-01-29

### Added
- Multi-environment setup (staging/production)
- GitHub Actions workflows voor automated deployments
- Comprehensive deployment guides

### Fixed
- GitOps workflow vereenvoudigd
- Docker image tagging gestandaardiseerd

## [1.0.8] - 2025-01-28

### Added
- Externe toegankelijkheid via ingress
- SSL certificaten met Let's Encrypt
- Production-ready deployment

## [0.0.1] - 2025-05-09

### Added
- Herziening van de Presidio-Nl api v1
- Projectafspraken en opbouw Python
- Testsuite
- PII-detectie voor:
    * naam
    * e-mailadressen
    * telefoonnummers
    * beperkte lokatienamen
- IBAN recognizer generiek gemaakt en getest
- Testscript toegevoegd (`test_iban.py`)
- Voorbereiding voor nieuwe aanpak locatieherkenning 