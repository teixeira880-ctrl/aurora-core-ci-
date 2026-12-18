"""Read-only retrieval over explicitly selected, content-addressed documents."""
import argparse
import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

MAX_DOCUMENT_BYTES = 128 * 1024
MAX_DOCUMENTS = 32
MAX_QUERY = 240
MAX_PASSAGE = 2000


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def tokens(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    folded = "".join(char for char in folded if not unicodedata.combining(char))
    return set(re.findall(r"[^\W_]{2,}", folded))


@dataclass(frozen=True)
class Citation:
    source: str
    document_sha256: str
    start: int
    end: int
    quote: str


@dataclass(frozen=True)
class Passage:
    citation: Citation
    keywords: frozenset


class Corpus:
    def __init__(self, documents):
        if not 1 <= len(documents) <= MAX_DOCUMENTS:
            raise ValueError("invalid number of local sources")
        self._documents = dict(documents)
        self._hashes = {}
        self._passages = []
        for source, text in self._documents.items():
            if not isinstance(source, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,63}", source):
                raise ValueError("invalid source identifier")
            if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_DOCUMENT_BYTES:
                raise ValueError("document exceeds corpus limit")
            checksum = self._hashes[source] = digest(text)
            for match in re.finditer(r"[^\r\n]+", text):
                if len(match[0]) > MAX_PASSAGE:
                    continue
                keywords = frozenset(tokens(match[0]))
                if keywords:
                    citation = Citation(source, checksum, match.start(), match.end(), match[0])
                    self._passages.append(Passage(citation, keywords))

    def search(self, query, *, limit=3):
        if not isinstance(query, str) or len(query) > MAX_QUERY or type(limit) is not int or not 1 <= limit <= 5:
            raise ValueError("invalid query or limit")
        keywords = tokens(query)
        if not keywords:
            return {"status": "abstained", "reason": "no search terms", "evidence": []}
        matches = [passage for passage in self._passages if keywords <= passage.keywords]
        matches.sort(key=lambda hit: (
            len(hit.keywords - keywords), hit.citation.source, hit.citation.start,
        ))
        evidence = [asdict(hit.citation) for hit in matches[:limit]]
        if not evidence:
            return {"status": "abstained", "reason": "no passage matches all terms", "evidence": []}
        return {"status": "evidence", "evidence": evidence}

    def verify(self, citation):
        source_text = self._documents.get(citation.source)
        return bool(
            source_text is not None
            and self._hashes[citation.source] == citation.document_sha256
            and 0 <= citation.start < citation.end <= len(source_text)
            and citation.end - citation.start <= MAX_PASSAGE
            and source_text[citation.start:citation.end] == citation.quote
        )


def load_corpus(paths):
    documents = {}
    for path in paths:
        with path.open("rb") as file:
            data = file.read(MAX_DOCUMENT_BYTES + 1)
        if len(data) > MAX_DOCUMENT_BYTES:
            raise ValueError("document exceeds corpus limit")
        if path.name.casefold() in documents:
            raise ValueError("duplicate source identifier")
        documents[path.name.casefold()] = data.decode("utf-8-sig")
    return Corpus(documents)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("query")
    parser.add_argument("sources", nargs="+", type=Path)
    args = parser.parse_args()
    result = load_corpus(args.sources).search(args.query)
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
