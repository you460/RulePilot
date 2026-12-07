"""Replaceable extractor contract; only manual facts are implemented."""
from typing import Protocol
from app.rules.b001_facts import B001Facts

class FactExtractor(Protocol):
    def extract(self, supplied: dict) -> B001Facts: ...

class ManualFactExtractor:
    input_mode = "manual"

    def extract(self, supplied: dict) -> B001Facts:
        # Validation only: no file access, OCR, guessed values or coordinate synthesis.
        return B001Facts.model_validate(supplied)
