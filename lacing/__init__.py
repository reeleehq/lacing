"""lacing — interval annotation system.

Standoff, interval-keyed annotations with rational time, ELAN tier
stereotypes, Allen's interval algebra, and a ``MutableMapping`` facade.

Quick start:

    >>> from lacing import RationalTime, TimeInterval, Annotation, MemoryStore
    >>> # Load a TextGrid, query overlaps, save as WebVTT — see misc/docs/.

Read ``CLAUDE.md`` and ``misc/docs/Lacing Development Roadmap.md`` for the
full story. ``.claude/skills/`` contains the rules.
"""

from lacing.allen import AllenRelation
from lacing.otel import (
    get_tracer,
    instrument_app as instrument_otel,
    is_otel_active,
    maybe_span,
    traced,
)
from lacing.processors import (
    ProcessorError,
    register_processor,
    registered_processors,
    run_async as run_processor_async,
    run_sync as run_processor_sync,
)
from lacing.oplog import (
    InMemoryOpLog,
    OpLog,
    OpLogEntry,
    SqliteOpLog,
    replay as replay_oplog,
)
from lacing.quality import (
    boundary_iou,
    cohen_kappa,
    interval_iou,
    krippendorff_alpha,
)
from lacing.derived import Derived, derived_paths, derived_prefills
from lacing.locations import Location, LocationKind, location_fields
from lacing.schema import (
    BodySchemaError,
    EmptySchemaRegistryError,
    MigrationError,
    UnknownBodySchemaError,
    body_locations,
    default_version,
    export_json_schemas,
    json_schema,
    migrate,
    migrate_to_default,
    on_register,
    register_body_schema,
    register_migration,
    validate as validate_body,
)
from lacing.registry import RegistryConflictError, RegistryConflictWarning
from lacing.model import (
    UNKNOWN_GENERATED_AT,
    Annotation,
    AnnotationRef,
    MediaRef,
    NodeRef,
    PROVENANCE_ACTIVITIES,
    Provenance,
    Reference,
)
from lacing.id_slug import (
    ID_SLUG_JSON_PATTERN,
    ID_SLUG_PATTERN,
    IdSlugError,
    MAX_ID_SLUG_LENGTH,
    check_id_slug,
    distinct_id_slug,
    is_id_slug,
    slugify_id,
)
from lacing.generator_id import (
    GENERATOR_ID_SHAPE,
    GENERATOR_PREFIXES,
    VERSIONED_PREFIXES,
    GeneratorId,
    GeneratorIdWarning,
    MODEL_PREFIXES,
    NON_MODEL_PREFIXES,
    generated_by_model,
    generator_id_findings,
    owes_ai_disclosure,
    parse_generator_id,
    warn_if_malformed,
)
from lacing.artifact import (
    Artifact,
    ArtifactKind,
    NO_STANDALONE_REDISTRIBUTION,
    REVENUE_CAP,
    Restriction,
    Rights,
    TERRITORY_EXCLUDED,
    hash_bytes,
    hash_file,
)
from lacing.artifact_ref import ARTIFACT_REF_PREFIX, ArtifactRef
from lacing.restrictions import (
    RESTRICTION_CHECKS,
    RestrictionCheck,
    Use,
    restriction_breach,
)
from lacing.territory import (
    REGIONS,
    WORLDWIDE,
    normalize_territory,
    territory_excluded,
    unplaceable_codes,
)
from lacing.artifact_store import (
    ArtifactStore,
    ResolvedArtifact,
    content_hash_of,
    keep_rights,
    resolve_in_mall,
)
from lacing.digest import (
    NonStringBodyKeyError,
    annotation_body_digest,
    annotation_value_digest,
    value_digest_matches,
    accepted_value_digests,
    registered_prefills,
)
from lacing.store import (
    IntervalAnnotationStore,
    MappingStore,
    MemoryStore,
    SchemaMismatchError,
    SqliteStore,
    StoreMigrationError,
    migrate_annot_file,
    register_store_migration,
)
from lacing.exhibit import render_artifact_exhibit
from lacing.tier import Tier, TierStereotype
from lacing.time import (
    DEFAULT_RATE,
    LossyTimeConversionError,
    RationalTime,
    TimeInterval,
)

__all__ = [
    # time
    "RationalTime",
    "TimeInterval",
    "DEFAULT_RATE",
    "LossyTimeConversionError",
    # tier
    "Tier",
    "TierStereotype",
    # model
    "Annotation",
    "Reference",
    "MediaRef",
    "NodeRef",
    "AnnotationRef",
    "Provenance",
    "PROVENANCE_ACTIVITIES",
    "UNKNOWN_GENERATED_AT",
    # generator id (was_generated_by grammar)
    "GENERATOR_ID_SHAPE",
    "GENERATOR_PREFIXES",
    "VERSIONED_PREFIXES",
    "GeneratorId",
    "GeneratorIdWarning",
    "MODEL_PREFIXES",
    "NON_MODEL_PREFIXES",
    "generated_by_model",
    "generator_id_findings",
    "owes_ai_disclosure",
    # id slugs — the one traversal-safe path-segment rule (lacing#165)
    "ID_SLUG_JSON_PATTERN",
    "ID_SLUG_PATTERN",
    "IdSlugError",
    "MAX_ID_SLUG_LENGTH",
    "check_id_slug",
    "distinct_id_slug",
    "is_id_slug",
    "slugify_id",
    "parse_generator_id",
    "warn_if_malformed",
    # artifact
    "Artifact",
    "ArtifactKind",
    "Rights",
    "Restriction",
    "RESTRICTION_CHECKS",
    "RestrictionCheck",
    "Use",
    "restriction_breach",
    "REGIONS",
    "WORLDWIDE",
    "normalize_territory",
    "territory_excluded",
    "unplaceable_codes",
    "NO_STANDALONE_REDISTRIBUTION",
    "REVENUE_CAP",
    "TERRITORY_EXCLUDED",
    "ArtifactStore",
    "keep_rights",
    "ResolvedArtifact",
    "ArtifactRef",
    "ARTIFACT_REF_PREFIX",
    "resolve_in_mall",
    "content_hash_of",
    "hash_bytes",
    "hash_file",
    # digest — three digests, three jobs; see lacing/digest.py's docstring.
    # (hash_bytes/hash_file address artifact BYTES; annotation_etag, under
    # lacing.server, is the If-Match concurrency digest over the WHOLE
    # annotation; these two address an annotation's VALUE, for freshness.)
    "annotation_value_digest",
    "annotation_body_digest",
    "value_digest_matches",
    "accepted_value_digests",
    "registered_prefills",
    "NonStringBodyKeyError",
    # allen
    "AllenRelation",
    # store
    "IntervalAnnotationStore",
    "MemoryStore",
    "MappingStore",
    "SqliteStore",
    "SchemaMismatchError",
    # store migrations (the on-disk ladder; body ladder is under "schema")
    "register_store_migration",
    "migrate_annot_file",
    "StoreMigrationError",
    # oplog
    "OpLog",
    "OpLogEntry",
    "InMemoryOpLog",
    "SqliteOpLog",
    "replay_oplog",
    # processors
    "ProcessorError",
    "register_processor",
    "registered_processors",
    "run_processor_async",
    "run_processor_sync",
    # otel (no-op fallback when otel is not installed)
    "get_tracer",
    "maybe_span",
    "traced",
    "instrument_otel",
    "is_otel_active",
    # quality
    "cohen_kappa",
    "krippendorff_alpha",
    "interval_iou",
    "boundary_iou",
    # schema
    "register_body_schema",
    "on_register",
    "body_locations",
    "Location",
    "Derived",
    "derived_paths",
    "derived_prefills",
    "LocationKind",
    "location_fields",
    "register_migration",
    "default_version",
    "migrate_to_default",
    "RegistryConflictError",
    "RegistryConflictWarning",
    "json_schema",
    "export_json_schemas",
    "render_artifact_exhibit",
    "migrate",
    "validate_body",
    "BodySchemaError",
    "EmptySchemaRegistryError",
    "UnknownBodySchemaError",
    "MigrationError",
]
