"""Synthetic question corpus and frozen evaluation sets (Mission 03).

Modules:
    contract  record kinds, allowed values, versions
    kb        read-only index over dataset v1 used to derive answer keys
    lexicon   hand-written phrasing resources (frames, symptom wording)
    needs     information needs with their answer keys
    build     variants, splits, demand sample, freeze manifest, file output
    validate  QC rules over the corpus files
    quality   measurements for the corpus quality report

Run ``uv run python -m medgraph.corpus --help`` from ``backend/``.
"""
