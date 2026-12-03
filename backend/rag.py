"""File-level BM25 retrieval over the Markdown knowledge corpus.

Chunks are only a ranking device here: they locate the query inside the corpus,
and their scores are aggregated per file so that retrieval selects *files*
rather than loose fragments. Every file that matches well enough then receives a
portion of the prompt budget proportional to its relevance, arriving whole when
it fits and as its matching sections when it does not. The number of files is an
outcome of relevance and budget rather than a fixed constant.

The visitor's current message is the primary query. Earlier messages of the
conversation are a secondary one: they resolve follow-ups such as "How do I
reach them?", but they must not outweigh a new topic, so they only add weight to
files rather than setting the ranking. A query term the corpus lacks falls back
to the corpus terms it starts with, so "hairdressers" still reaches "hair
stylist". Retrieval errs on the side of sending more: a relevant page the model
never sees cannot be recommended, while a surplus page is simply ignored.

The index lives in memory and is rebuilt when the corpus fingerprint changes, so
editing a file still applies to the next request without reindexing by hand.
"""

import re
from dataclasses import dataclass
from typing import List

import bm25s
import Stemmer
from llama_index.core import Document
from llama_index.core.node_parser import SentenceSplitter
from llama_index.core.node_parser.text.utils import split_by_regex
from llama_index.core.schema import TextNode
from llama_index.retrievers.bm25 import BM25Retriever

from backend.knowledge import corpus_fingerprint, list_documents

CHATBOT_ID_RE = re.compile(r"^bot_[a-zA-Z0-9-]+$")
CHUNK_SIZE = 350
CHUNK_OVERLAP = 60
# Sentences, else whole lines, else blank lines: every character lands in some
# split. A line without closing punctuation — a Markdown heading, a link, a list
# item — must still be indexed, or a directory page loses every business name.
SENTENCE_SPLIT_REGEX = r"[^.!?\n]+[.!?]+\s*|[^\n]+\n*|\n+"

# Chunks scored before their scores are aggregated into file rankings.
CANDIDATE_CHUNKS = 40
# Total characters the selected portions may occupy in the prompt.
PROMPT_CHAR_BUDGET = 32_000
# A file must score at least this fraction of the best-matching file to be worth
# a portion of the prompt. This, not a fixed file count, decides how many files
# are sent: a question answered by one page sends one, a question spread across
# several pages sends several.
RELEVANCE_RATIO = 0.3
# A file worth including is worth at least this much text, which also bounds how
# many files the budget can be divided between.
MIN_PORTION_CHARS = 800
# Chunks aggregated per file. Rewards concentrated relevance over a long file
# accumulating many weak matches.
SCORED_CHUNKS_PER_DOCUMENT = 3
EXCERPT_SEPARATOR = "\n\n[...]\n\n"
# Weight of the conversation-context ranking relative to the current message's.
# Below 1 so that a new topic outranks the one before it, above 0 so that a
# follow-up with no topic words of its own still reaches the pages it refers to.
CONTEXT_WEIGHT = 0.5
# Shortest corpus term an absent query term may fall back to. Shorter prefixes
# ("car" for "careers") match too much to add signal.
MIN_FALLBACK_PREFIX = 4

# BM25Retriever's own defaults, mirrored so _terms() agrees with the index.
BM25_TOKEN_PATTERN = r"(?u)\b\w\w+\b"
_STEMMER = Stemmer.Stemmer("english")
# bm25s' own English list has 33 words and keeps "my", "do", "how", "any" and
# "other", so a legal page that happens to repeat them outranks the business a
# question is about. This is NLTK's English list, plus the filler of a chat
# request. The retriever passes its ``language`` straight to bm25s as the
# stopword list, so the index and _terms() share it.
STOPWORDS = sorted({
    "i", "me", "my", "myself", "we", "our", "ours", "ourselves", "you", "your", "yours",
    "yourself", "yourselves", "he", "him", "his", "himself", "she", "her", "hers", "herself",
    "it", "its", "itself", "they", "them", "their", "theirs", "themselves", "what", "which",
    "who", "whom", "this", "that", "these", "those", "am", "is", "are", "was", "were", "be",
    "been", "being", "have", "has", "had", "having", "do", "does", "did", "doing", "a", "an",
    "the", "and", "but", "if", "or", "because", "as", "until", "while", "of", "at", "by",
    "for", "with", "about", "against", "between", "into", "through", "during", "before",
    "after", "above", "below", "to", "from", "up", "down", "in", "out", "on", "off", "over",
    "under", "again", "further", "then", "once", "here", "there", "when", "where", "why",
    "how", "all", "any", "both", "each", "few", "more", "most", "other", "some", "such", "no",
    "nor", "not", "only", "own", "same", "so", "than", "too", "very", "can", "will", "just",
    "don", "should", "now", "would", "could", "may", "might", "must", "shall", "also",
    "please", "hi", "hello", "hey", "thanks", "thank", "ok", "okay", "need", "want", "get",
    "got", "someone", "somebody", "anyone", "anybody", "something", "anything", "else",
})

_SOURCE_COMMENT_RE = re.compile(r"^\s*<!--\s*source:\s*(\S+)\s*-->\s*$")
_INDEX_CACHE_SIZE = 8


@dataclass(frozen=True)
class _IndexedDocument:
    id: str
    title: str
    url: str | None
    body: str


@dataclass(frozen=True)
class _CorpusIndex:
    fingerprint: str
    retriever: BM25Retriever | None
    documents: dict[str, _IndexedDocument]
    document_frequency: dict[str, int]


_index_cache: dict[str, _CorpusIndex] = {}


def clear_index_cache() -> None:
    _index_cache.clear()


def _source_url_and_body(content: str) -> tuple[str | None, str]:
    """Split the crawler's ``<!-- source: URL -->`` header off the body.

    The crawler records each page's real URL on the first line. Returning it
    separately keeps the marker out of the prompt text and lets the grounded
    prompt name the page the knowledge came from.
    """
    head, separator, rest = content.partition("\n")
    match = _SOURCE_COMMENT_RE.match(head)
    if not match:
        return None, content
    return match.group(1), rest.lstrip("\n") if separator else ""


def _display_title(name: str) -> str:
    """Turn a corpus-relative file name into a readable page name."""
    trimmed = name[: -len(".md")] if name.lower().endswith(".md") else name
    trimmed = trimmed.rstrip("/")
    if trimmed.endswith("/index"):
        trimmed = trimmed[: -len("/index")]
    return trimmed or name


def _terms(text: str) -> set[str]:
    """Tokenise the way the BM25 index does, so term lookups line up with it."""
    tokenized = bm25s.tokenize(
        text, stopwords=STOPWORDS, stemmer=_STEMMER, return_ids=False,
        token_pattern=BM25_TOKEN_PATTERN, show_progress=False,
    )
    if not tokenized:
        return set()
    return set(tokenized[0])


def _with_fallback_terms(index: _CorpusIndex, query: str) -> str:
    """Add, for each query term the corpus lacks, the longest corpus term it starts with.

    Compound and derived words are the commonest wording mismatch in a business
    directory: "hairdressers" against "hair stylist", "roofers" against
    "roofing". The fallback must cover at least half of the term, so a long word
    does not collapse onto an unrelated short one.
    """
    fallbacks = []
    for term in _terms(query):
        if term in index.document_frequency:
            continue
        for end in range(len(term) - 1, max(MIN_FALLBACK_PREFIX, len(term) // 2) - 1, -1):
            if term[:end] in index.document_frequency:
                fallbacks.append(term[:end])
                break
    return f"{query}\n{' '.join(fallbacks)}" if fallbacks else query


def _build_index(chatbot_id: str, fingerprint: str) -> _CorpusIndex:
    splitter = SentenceSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        tokenizer=lambda value: value.split(),
        chunking_tokenizer_fn=split_by_regex(SENTENCE_SPLIT_REGEX),
    )

    documents: dict[str, _IndexedDocument] = {}
    document_frequency: dict[str, int] = {}
    nodes: List[TextNode] = []
    for knowledge_file in list_documents(chatbot_id):
        url, body = _source_url_and_body(knowledge_file.content)
        body = body.strip()
        if not body:
            continue
        title = _display_title(knowledge_file.name)
        documents[knowledge_file.id] = _IndexedDocument(
            id=knowledge_file.id, title=title, url=url, body=body,
        )
        for term in _terms(f"{title}\n{body}"):
            document_frequency[term] = document_frequency.get(term, 0) + 1
        chunks = splitter.get_nodes_from_documents([Document(text=body)])
        for index, chunk in enumerate(chunks):
            text = chunk.get_content().strip()
            if not text:
                continue
            nodes.append(TextNode(
                id_=f"{knowledge_file.id}_{index}",
                text=text,
                metadata={
                    "documentId": knowledge_file.id,
                    "chunkIndex": index,
                    "title": title,
                    "filename": knowledge_file.name,
                    "sourceId": knowledge_file.source_id,
                },
                # Titles and file names are real signal for BM25; ids are noise.
                excluded_embed_metadata_keys=["documentId", "chunkIndex", "sourceId"],
            ))

    retriever = None
    if nodes:
        retriever = BM25Retriever.from_defaults(
            nodes=nodes, similarity_top_k=min(CANDIDATE_CHUNKS, len(nodes)),
            stemmer=_STEMMER, language=STOPWORDS,
        )
    return _CorpusIndex(
        fingerprint=fingerprint,
        retriever=retriever,
        documents=documents,
        document_frequency=document_frequency,
    )


def _get_index(chatbot_id: str) -> _CorpusIndex:
    fingerprint = corpus_fingerprint(chatbot_id)
    cached = _index_cache.get(chatbot_id)
    if cached and cached.fingerprint == fingerprint:
        _index_cache[chatbot_id] = _index_cache.pop(chatbot_id)  # keep as most recent
        return cached

    # The fingerprint is deliberately taken before the files are read: if one
    # changes mid-build, the stored fingerprint is the older one and the next
    # request rebuilds, rather than labelling stale content as current.
    index = _build_index(chatbot_id, fingerprint)
    _index_cache.pop(chatbot_id, None)
    _index_cache[chatbot_id] = index
    while len(_index_cache) > _INDEX_CACHE_SIZE:
        _index_cache.pop(next(iter(_index_cache)))
    return index


def _match_chunks(index: _CorpusIndex, query: str) -> dict[str, list[tuple[int, float, str]]]:
    """Score chunks for ``query`` and group the positive ones by file."""
    matches: dict[str, list[tuple[int, float, str]]] = {}
    for result in index.retriever.retrieve(_with_fallback_terms(index, query)):
        score = result.score or 0
        if score <= 0:
            continue
        meta = result.node.metadata or {}
        document_id = meta.get("documentId")
        if document_id not in index.documents:
            continue
        matches.setdefault(document_id, []).append(
            (int(meta.get("chunkIndex", 0)), score, result.node.get_content()),
        )
    return matches


def _merge_matches(*groups: dict[str, list[tuple[int, float, str]]]) -> dict[str, list[tuple[int, float, str]]]:
    """Union the chunks several queries matched, keeping each chunk's best score."""
    best: dict[str, dict[int, tuple[int, float, str]]] = {}
    for group in groups:
        for document_id, chunks in group.items():
            by_index = best.setdefault(document_id, {})
            for chunk in chunks:
                if chunk[0] not in by_index or chunk[1] > by_index[chunk[0]][1]:
                    by_index[chunk[0]] = chunk
    return {document_id: list(chunks.values()) for document_id, chunks in best.items()}


def _combine_rankings(weighted: list[tuple[float, list[tuple[str, float]]]]) -> list[tuple[str, float]]:
    """Blend rankings from several queries, each scaled to its own best file.

    BM25 scores grow with query length, so the long conversation-context query
    would dominate raw sums; scaling each ranking to 1 first lets the weights,
    not the query lengths, decide.
    """
    combined: dict[str, float] = {}
    for weight, ranked in weighted:
        if not ranked or ranked[0][1] <= 0:
            continue
        top = ranked[0][1]
        for document_id, score in ranked:
            combined[document_id] = combined.get(document_id, 0) + weight * score / top
    return sorted(combined.items(), key=lambda item: item[1], reverse=True)


def _rank_documents(matches: dict[str, list[tuple[int, float, str]]]) -> list[tuple[str, float]]:
    ranked = []
    for document_id, chunks in matches.items():
        top = sorted((score for _, score, _ in chunks), reverse=True)[:SCORED_CHUNKS_PER_DOCUMENT]
        ranked.append((document_id, sum(top)))
    ranked.sort(key=lambda item: item[1], reverse=True)
    return ranked


def _candidates(ranked: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """Keep the files that are relevant enough to earn prompt space."""
    if not ranked:
        return []
    threshold = ranked[0][1] * RELEVANCE_RATIO
    return [(document_id, score) for document_id, score in ranked if score >= threshold]


def _excerpt(chunks: list[tuple[int, float, str]], budget: int) -> str:
    """Join the best-scoring chunks of one file, kept in document order.

    The best-scoring chunk is always represented, truncated if it alone exceeds
    the budget; otherwise a long match could be dropped in favour of a shorter,
    far less relevant one that happens to fit.
    """
    if budget <= 0:
        return ""
    by_score = sorted(chunks, key=lambda item: item[1], reverse=True)
    best_index, _best_score, best_text = by_score[0]
    selected: list[tuple[int, str]] = [(best_index, best_text[:budget])]
    used = len(selected[0][1])
    for chunk_index, _score, text in by_score[1:]:
        extra = len(text) + len(EXCERPT_SEPARATOR)
        if used + extra > budget:
            continue
        selected.append((chunk_index, text))
        used += extra
    return EXCERPT_SEPARATOR.join(text for _, text in sorted(selected))


def retrieve_documents(
    chatbot_id: str,
    query: str,
    limit: int | None = None,
    char_budget: int = PROMPT_CHAR_BUDGET,
    context: str = "",
) -> List[dict]:
    """Return the portions of the Markdown corpus that best answer ``query``.

    ``query`` is the visitor's current message and sets the ranking; ``context``
    is the earlier conversation and only adds weight, at ``CONTEXT_WEIGHT``.
    How many files contribute is decided by relevance and by ``char_budget`` —
    not by a fixed count. Each selected file arrives whole when it fits its
    portion and as its matching sections when it does not. ``limit`` is an
    optional hard cap for callers that need one.
    """
    if not CHATBOT_ID_RE.match(chatbot_id):
        raise ValueError("Invalid chatbot ID")

    index = _get_index(chatbot_id)
    if index.retriever is None:
        return []

    primary = _match_chunks(index, query)
    secondary = _match_chunks(index, f"{context}\n{query}") if context.strip() else {}
    matches = _merge_matches(primary, secondary)
    if not matches:
        return []

    primary_ranked = _rank_documents(primary)
    secondary_ranked = _rank_documents(secondary)
    # Each query picks its own relevant files and the prompt gets their union:
    # a follow-up with no topic words of its own ("No, there is information")
    # would otherwise lose the pages its context points to under a relevance
    # cut set by whatever its filler words happened to match.
    selected = {document_id for document_id, _ in _candidates(primary_ranked)}
    selected |= {document_id for document_id, _ in _candidates(secondary_ranked)}
    candidates = [
        (document_id, score)
        for document_id, score in _combine_rankings([(1.0, primary_ranked), (CONTEXT_WEIGHT, secondary_ranked)])
        if document_id in selected
    ]
    if limit is not None:
        candidates = candidates[:max(1, limit)]

    retrieved = []
    remaining = char_budget
    score_left = sum(score for _, score in candidates)
    for document_id, score in candidates:
        # The best-ranked file always gets through, even under a budget smaller
        # than one portion; only the fan-out stops when the budget runs low.
        if retrieved and remaining < MIN_PORTION_CHARS:
            break
        if remaining <= 0:
            break
        # Each file's portion is proportional to how well it matched. A file
        # that needs less than its portion hands the surplus to the next one,
        # because both figures are recomputed from what is actually left.
        share = int(remaining * score / score_left) if score_left > 0 else remaining
        share = min(remaining, max(share, MIN_PORTION_CHARS))
        share = max(share, 1)
        document = index.documents[document_id]
        truncated = False
        if len(document.body) <= share:
            text = document.body
        else:
            text = _excerpt(matches[document_id], share)
            truncated = True
            if not text:
                break
        retrieved.append({
            "text": text,
            "title": document.title,
            "url": document.url,
            "score": score,
            "truncated": truncated,
        })
        remaining -= len(text)
        score_left -= score
    return retrieved


def build_grounded_prompt(chunks: List[dict]) -> str:
    parts = []
    for index, chunk in enumerate(chunks):
        source = " - ".join([s for s in [chunk.get("title"), chunk.get("url")] if s])
        excerpt = " (excerpt)" if chunk.get("truncated") else ""
        header = f"[Source {index + 1}{': ' + source if source else ''}{excerpt}]"
        parts.append(f"{header}\n{chunk.get('text', '')}")
    return "\n\n".join(parts)
