"""Versioned cohort contracts for UET independent acceptance."""

COHORTS = {
    "independent40": (
        {4: 10},
        {"source_required": 32, "boundary": 4, "conversation": 4},
    ),
    "independent200": (
        {1: 80, 4: 30},
        {"source_required": 160, "boundary": 20, "conversation": 20},
    ),
}
