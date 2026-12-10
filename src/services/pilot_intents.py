"""Fit a TF-IDF nearest-example classifier to the local labeled questions."""
import json
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path


VEHICLES = {
    "car": r"\bcars?\b",
    "motorcycle": r"\b(?:motorcycles?|motorbikes?|bikes?|two[- ]wheelers?)\b",
    "autorickshaw": r"\b(?:auto[- ]?rickshaws?|autos?|rickshaws?|three[- ]wheelers?)\b",
}
STOP = set("a an and at by did do does for from how in is it many much of on or the to was were what which".split())


def terms(text):
    text = text.lower()
    for pattern in VEHICLES.values():
        text = re.sub(pattern, " ", text)
    words = [w for w in re.findall(r"[a-z]+", text) if w not in STOP]
    return Counter(words + [" ".join(pair) for pair in zip(words, words[1:])])


def vector(counts, weights):
    values = {term: count * weights[term] for term, count in counts.items() if term in weights}
    length = math.sqrt(sum(v*v for v in values.values()))
    return {term: value / length for term, value in values.items()}


@lru_cache(maxsize=1)
def fit():
    corpus = json.loads(Path(__file__).with_name("pilot_questions.json").read_text(encoding="utf-8"))
    examples = [(label, terms(text)) for label, texts in corpus.items() for text in texts]
    documents = Counter(term for _, counts in examples for term in counts)
    weights = {term: 1 + math.log((1 + len(examples)) / (1 + n)) for term, n in documents.items()}
    return weights, [(label, vector(counts, weights)) for label, counts in examples]


def classify(question):
    weights, examples = fit()
    query = vector(terms(question), weights)
    scores = Counter()
    for label, example in examples:
        score = sum(value * example.get(term, 0) for term, value in query.items())
        scores[label] = max(scores[label], score)
    (best, score), (_, runner_up) = scores.most_common(2)
    return best if score >= 0.43 and score - runner_up >= 0.07 else None
