"""Auto-generate knowledge-check questions from a structured script artifact.

This is the step the plan calls out as uniquely cheap for Simi: because the
video is built from a machine-readable concept map (each concept carries a
`key_claim` -- the "therefore" the video argues for), we can produce questions
that test the argument rather than surface recall, without transcribing video.

The generator here is deterministic and dependency-free so the demo runs
offline. The `generate_questions` function is the seam where an LLM call would
slot in for production-grade phrasing; it would consume the exact same
`concepts` structure and return the same shape.
"""

from __future__ import annotations

import random


def _distractors(correct: str, pool: list[str], n: int = 3) -> list[str]:
    """Pick plausible wrong answers from other concepts' claims."""
    candidates = [c for c in pool if c and c != correct]
    random.shuffle(candidates)
    chosen = candidates[:n]
    while len(chosen) < n:
        chosen.append("None of the above")
    return chosen


def generate_questions(concepts: list[dict], seed: int = 1234) -> list[dict]:
    """Return 3-5 questions, one per most important concept.

    Each question tests the concept's `key_claim` when present (the argument),
    otherwise falls back to its summary (recall). Output shape matches
    `QuizQuestion`: prompt, options, correct_index, concept_id, concept_name,
    tests_argument, position.
    """
    rng = random.Random(seed)
    usable = [c for c in concepts if c.get("name")]
    # Cap at 5, keep at least all concepts up to 5 (plan: 3-5 questions).
    selected = usable[:5]

    claim_pool = [c.get("key_claim", "") for c in usable]
    summary_pool = [c.get("summary", "") for c in usable]

    questions: list[dict] = []
    for position, concept in enumerate(selected):
        tests_argument = bool(concept.get("key_claim"))
        if tests_argument:
            prompt = (
                f"In the section on {concept['name']}, what is the main "
                f"conclusion the explanation builds toward?"
            )
            correct = concept["key_claim"]
            pool = claim_pool
        else:
            prompt = f"What best describes {concept['name']}?"
            correct = concept.get("summary") or concept["name"]
            pool = summary_pool

        options = [correct, *_distractors(correct, pool)]
        rng.shuffle(options)
        correct_index = options.index(correct)

        questions.append(
            {
                "concept_id": concept["id"],
                "concept_name": concept["name"],
                "position": position,
                "prompt": prompt,
                "options": options,
                "correct_index": correct_index,
                "tests_argument": tests_argument,
            }
        )
    return questions
