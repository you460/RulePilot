"""Schema validation and explicitly requested original semantic checks."""
from functools import lru_cache
from jsonschema import Draft202012Validator
from referencing import Registry
from .official import contracts, schema
from .errors import ProtocolError


@lru_cache(maxsize=5)
def _validator(name):
    document = schema(name)
    Draft202012Validator.check_schema(document)
    # No remote retrieval. The fixed official schemas have no external $ref.
    return Draft202012Validator(document, registry=Registry())


def validate_schema(name, row, *, line=None):
    errors = sorted(_validator(name).iter_errors(row), key=lambda e: str(list(e.absolute_path)))
    if errors:
        error = errors[0]
        raise ProtocolError("schema", error.message, line=line,
                            path="/" + "/".join(map(str, error.absolute_path)))


def validate_semantics(name, row, *, task=None, target=None,
                       expected_artifact_version=None, line=None):
    validate_schema(name, row, line=line)
    official = contracts()
    if name == "input":
        issues = official.input_errors(row)
    elif name in ("output", "annotation"):
        if task is None:
            raise ProtocolError("context", "Matching task is required", line=line)
        validate_semantics("input", task, line=line)
        if name == "output":
            issues = official.prediction_errors(row, task, expected_artifact_version)
        else:
            if target is None:
                raise ProtocolError("context", "Matching target is required", line=line)
            validate_schema("annotation_task", target, line=line)
            issues = official.annotation_errors(row, target, task)
    else:
        raise ProtocolError("context", "No official semantic function for this schema; use validate_schema", line=line)
    if issues:
        raise ProtocolError("semantic", ", ".join(issues), line=line)
    # Annotation value_type and exact target-page supplemental checks are PAUSED.
    # Success here means original official functions passed, not full rubric compliance.
