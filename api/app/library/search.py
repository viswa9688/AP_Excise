"""Find the passages that answer a question. One SQL query, no model calls.

Candidates come from the GIN full-text index (any question word). They are
ranked with BM25 inside PostgreSQL: rare words count more than common ones like
"liquor", and a word in the section heading counts three times. Then:
- a direct hit on a section or rule number the question names ("section 8-B", "rule 29");
- trigram similarity between the question and the heading, for spelling slips;
- a small lift for a document the question names ("G.O. 210", "NDPS", "bar rules").
"""

import re
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.library.chunk import normalise_section

LIMIT = 6
K1 = 1.2
B = 0.75
_WORD = re.compile(r"[a-z0-9]+")
_SECTION_REF = re.compile(
    r"\b(?:section|sec|s|u/s|rule|r)\.?\s*(\d{1,3}\s?-?\s?[a-z]{0,2})\b", re.IGNORECASE
)
_BARE_REF = re.compile(r"\b(\d{1,3}-[a-z]{1,2})\b", re.IGNORECASE)
_STOP = {
    "the",
    "and",
    "for",
    "what",
    "which",
    "who",
    "whom",
    "when",
    "where",
    "how",
    "does",
    "are",
    "was",
    "were",
    "under",
    "with",
    "that",
    "this",
    "from",
    "into",
    "about",
    "any",
    "can",
    "could",
    "should",
    "would",
    "will",
    "shall",
    "may",
    "per",
    "act",
    "law",
    "tell",
    "explain",
    "give",
    "list",
    "there",
    "their",
    "them",
    "his",
    "her",
    "its",
    "has",
    "have",
    "been",
    "being",
    "not",
    "but",
    "all",
    "also",
    "than",
    "then",
    "such",
    "other",
    "please",
    "rules",
    "rule",
    "section",
    "sections",
    "according",
    "say",
    "says",
    "mean",
    "means",
    "andhra",
    "pradesh",
    "state",
    "government",
}
# Officers' shorthand mapped to the words the statutes use.
_SYNONYMS = {
    "id": ["illicitly", "distilled"],
    "idl": ["illicitly", "distilled"],
    "bootlegging": ["boot", "legging"],
    "ganja": ["cannabis"],
    "fine": ["fine", "penalty"],
    "punishment": ["punishment", "punished", "imprisonment"],
    "jail": ["imprisonment"],
    "bail": ["bail"],
    "timings": ["hours", "business"],
    "timing": ["hours", "business"],
    "fee": ["fee", "licence"],
    "imfl": ["indian", "made", "foreign", "liquor"],
    "seize": ["seizure", "seized", "confiscation"],
    "confiscate": ["confiscation"],
    "vehicle": ["vehicle", "conveyance"],
    "drydays": ["dry", "days"],
}


@dataclass
class Hit:
    passage_id: str
    document_slug: str
    document_title: str
    short_name: str
    reference: str
    file: str
    kind: str
    label: str
    heading: str
    page: int
    body: str
    ordinal: int
    score: float


def search_terms(question: str) -> list[str]:
    words = [word for word in _WORD.findall(question.lower()) if len(word) >= 2]
    terms: list[str] = []
    for word in words:
        expanded = _SYNONYMS.get(word, [word])
        for term in expanded:
            if (len(term) >= 3 or term.isdigit()) and term not in _STOP and term not in terms:
                terms.append(term)
    return terms


def section_refs(question: str) -> list[str]:
    found = [*_SECTION_REF.findall(question), *_BARE_REF.findall(question)]
    keys = []
    for item in found:
        key = normalise_section(item)
        if key and key not in keys:
            keys.append(key)
    return keys


def search(db: Session, question: str, *, limit: int = LIMIT) -> list[Hit]:
    terms = search_terms(question)
    refs = section_refs(question)
    if not terms and not refs:
        return []
    or_query = " | ".join(terms) if terms else "zzznomatch"
    rows = db.execute(
        text(
            """
            WITH q AS (SELECT to_tsquery('english', :or_query) AS words),
            terms AS (
                SELECT DISTINCT lexeme FROM unnest(to_tsvector('english', :term_text))
            ),
            corpus AS (
                SELECT count(*)::float AS n, avg(length(tsv))::float AS avgdl
                FROM library_passages
            ),
            idf AS (
                SELECT s.word,
                       ln(1 + (c.n - s.ndoc + 0.5) / (s.ndoc + 0.5)) AS weight
                FROM ts_stat('SELECT tsv FROM library_passages') s, corpus c
                WHERE s.word IN (SELECT lexeme FROM terms)
            ),
            candidates AS (
                SELECT p.id, p.tsv, p.document_id, p.section_key, p.heading
                FROM library_passages p, q
                WHERE p.tsv @@ q.words OR p.section_key = ANY(:refs)
            ),
            bm25 AS (
                SELECT c.id,
                       sum(
                         i.weight
                         * (u.tf * (:k1 + 1))
                         / (u.tf + :k1 * (1 - :b + :b * length(c.tsv) / corpus.avgdl))
                       ) AS score
                FROM candidates c
                CROSS JOIN corpus
                CROSS JOIN LATERAL (
                    SELECT x.lexeme,
                           array_length(x.positions, 1)
                           + 2 * cardinality(array_positions(x.weights, 'A')) AS tf
                    FROM unnest(c.tsv) AS x
                ) u
                JOIN idf i ON i.word = u.lexeme
                GROUP BY c.id
            ),
            named AS (
                SELECT id FROM library_documents d
                WHERE EXISTS (
                    SELECT 1 FROM jsonb_array_elements_text(d.keywords) AS k(word)
                    WHERE position(k.word IN :lowered) > 0
                )
            )
            SELECT p.id, d.slug, d.title, d.short_name, d.reference, d.file, d.kind,
                   p.label, p.heading, p.page, p.body, p.ordinal,
                   ( coalesce(b.score, 0)
                   + similarity(p.heading, :question) * 1.5
                   + CASE WHEN p.section_key = ANY(:refs) THEN 8.0 ELSE 0 END
                   + CASE WHEN p.document_id IN (SELECT id FROM named) THEN 1.5 ELSE 0 END
                   ) AS score
            FROM candidates c
            JOIN library_passages p ON p.id = c.id
            JOIN library_documents d ON d.id = p.document_id
            LEFT JOIN bm25 b ON b.id = c.id
            ORDER BY score DESC, p.ordinal
            LIMIT :limit
            """
        ),
        {
            "or_query": or_query,
            "term_text": " ".join(terms),
            "question": question[:300],
            "lowered": question.lower(),
            "refs": refs or ["-"],
            "limit": limit,
            "k1": K1,
            "b": B,
        },
    ).all()
    return [
        Hit(
            passage_id=str(row[0]),
            document_slug=row[1],
            document_title=row[2],
            short_name=row[3],
            reference=row[4],
            file=row[5],
            kind=row[6],
            label=row[7],
            heading=row[8],
            page=row[9],
            body=row[10],
            ordinal=row[11],
            score=float(row[12]),
        )
        for row in rows
    ]
