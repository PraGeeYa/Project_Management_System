"""STEP 1 - MATCHING: compare a project with each lecturer's papers.

Every lecturer is a list of documents (paper title + abstract, and one
document for their research interests). TF-IDF turns each document into a
vector, and cosine similarity measures how close two vectors are.

From those similarities we build four features for each project-lecturer pair.
"""
from dataclasses import dataclass

import numpy as np
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

FEATURES = ["closest_paper", "several_papers", "topic_match", "recent_work"]
RECENCY_HALF_LIFE = 5  # a paper counts half as much after 5 years


@dataclass
class Document:
    owner: str          # lecturer id
    title: str
    text: str = ""      # abstract or interests
    year: int | None = None
    kind: str = "paper"  # "paper" or "interests"

    @property
    def full_text(self):
        # the title is repeated because it is the best summary of a paper
        return f"{self.title}. {self.title}. {self.text}"


class Matcher:
    def __init__(self, documents, owners=None, reference_year=None):
        self.documents = [d for d in documents if d.full_text.strip(". ")]
        if not self.documents:
            raise ValueError("No lecturer documents to match against.")
        self.owners = list(owners or dict.fromkeys(d.owner for d in self.documents))
        position = {owner: i for i, owner in enumerate(self.owners)}
        self.owner_index = np.array([position[d.owner] for d in self.documents])

        self.vectorizer = TfidfVectorizer(
            stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
        self.vectors = self.vectorizer.fit_transform(
            [d.full_text for d in self.documents])

        # SVD finds hidden topics, so different words can still match
        size = min(100, len(self.documents) - 1, self.vectors.shape[1] - 1)
        self.svd = TruncatedSVD(max(size, 1), random_state=42).fit(self.vectors)
        topics = normalize(self.svd.transform(self.vectors))
        self.topic_profiles = normalize(np.vstack([
            topics[self.owner_index == i].sum(axis=0) for i in range(len(self.owners))]))

        # words that no lecturer has ever used get the highest possible weight
        self.unknown_weight = float(np.log(1 + len(self.documents)) + 1)

        years = np.array([d.year or 0 for d in self.documents], dtype=float)
        newest = reference_year or years.max()
        age = np.clip(newest - years, 0, None)
        # interests are current; papers with no year are treated as old
        age[[d.kind == "interests" for d in self.documents]] = 0
        self.recency = 0.5 ** (np.minimum(age, 20) / RECENCY_HALF_LIFE)

    def known_share(self, title, text=""):
        """How much of the project is made of words some lecturer has used.

        TF-IDF silently ignores unknown words. Without this check, a topic that
        nobody knows could look like a good match because of one common word.
        Returns (share from 0 to 1, list of unknown words).
        """
        words = [w for w in self.vectorizer.build_analyzer()(
            Document("", title, text).full_text) if " " not in w]
        vocabulary, idf = self.vectorizer.vocabulary_, self.vectorizer.idf_
        known = unknown = 0.0
        missing = []
        for word in dict.fromkeys(words):
            tf = 1 + np.log(words.count(word))
            if word in vocabulary:
                known += (tf * idf[vocabulary[word]]) ** 2
            else:
                unknown += (tf * self.unknown_weight) ** 2
                missing.append(word)
        total = known + unknown
        return (float(np.sqrt(known / total)) if total else 0.0), missing

    def similarities(self, title, text=""):
        """Similarity of the project to every lecturer document (0 to 1)."""
        query = self.vectorizer.transform([Document("", title, text).full_text])
        share, _ = self.known_share(title, text)
        return query, (self.vectors @ query.T).toarray().ravel() * share

    def features(self, title, text=""):
        """Table with one row per lecturer and one column per feature."""
        query, sims = self.similarities(title, text)
        topic = normalize(self.svd.transform(query)).ravel() * self.known_share(title, text)[0]
        table = np.zeros((len(self.owners), len(FEATURES)))
        for i in range(len(self.owners)):
            mine = self.owner_index == i
            if not mine.any():
                continue
            best = np.sort(sims[mine])[::-1]
            table[i] = [
                best[0],
                best[:5].sum() / 5,  # fewer than 5 documents lowers this
                max(self.topic_profiles[i] @ topic, 0),
                (sims[mine] * self.recency[mine]).max(),
            ]
        return table

    def evidence(self, title, text, owner, limit=3):
        """The lecturer's documents that are closest to the project."""
        _, sims = self.similarities(title, text)
        mine = np.flatnonzero(self.owner_index == self.owners.index(owner))
        mine = mine[np.argsort(-sims[mine])][:limit]
        return [(self.documents[i], float(sims[i])) for i in mine if sims[i] > 0.02]

    def term_weights(self, title, text=""):
        """The most important words of a project and their TF-IDF weights."""
        row = self.vectorizer.transform([Document("", title, text).full_text]).tocoo()
        names = self.vectorizer.get_feature_names_out()
        return sorted(((names[c], float(v)) for c, v in zip(row.col, row.data)),
                      key=lambda x: -x[1])

    def owner_terms(self, owner):
        """All words used in one lecturer's documents."""
        mine = self.owner_index == self.owners.index(owner)
        used = np.flatnonzero(np.asarray(self.vectors[mine].sum(axis=0)).ravel())
        return set(self.vectorizer.get_feature_names_out()[used])
