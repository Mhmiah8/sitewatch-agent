// The vector-search popup classifier from sitewatch/classifier.py. Same TF-IDF
// weights and k-nearest-neighbour vote; tests/test_extension.py compares the two.

const count = (terms) => {
  const tf = new Map();
  for (const t of terms) tf.set(t, (tf.get(t) || 0) + 1);
  return tf;
};

const normalise = (vector) => {
  let sum = 0;
  for (const v of vector.values()) sum += v * v;
  const norm = Math.sqrt(sum) || 1;
  return new Map([...vector].map(([t, v]) => [t, v / norm]));
};

function wordTerms(text, stopWords) {
  const words = (text.toLowerCase().match(/[\p{L}\p{N}_]{2,}/gu) || []).filter((w) => !stopWords.has(w));
  return [...words, ...words.slice(1).map((w, i) => `${words[i]} ${w}`)];
}

function charTerms(text) {
  const terms = [];
  for (const word of text.toLowerCase().split(/\s+/).filter(Boolean)) {
    const chars = [...` ${word} `];
    for (let n = 3; n <= 5; n++) {
      terms.push(chars.slice(0, n).join(""));
      for (let i = 1; i + n <= chars.length; i++) terms.push(chars.slice(i, i + n).join(""));
      if (chars.length <= n) break; // a short word counts once
    }
  }
  return terms;
}

class Tfidf {
  constructor(texts, terms) {
    this.terms = terms;
    const df = new Map();
    for (const text of texts) for (const t of new Set(terms(text))) df.set(t, (df.get(t) || 0) + 1);
    this.idf = new Map([...df].map(([t, n]) => [t, Math.log((1 + texts.length) / (1 + n)) + 1]));
  }

  embed(text) {
    const known = [...count(this.terms(text))].filter(([t]) => this.idf.has(t));
    return normalise(new Map(known.map(([t, n]) => [t, (1 + Math.log(n)) * this.idf.get(t)])));
  }
}

export class PopupIndex {
  constructor({ examples, stopWords }, k = 3) {
    const texts = examples.map(([text]) => text);
    const stop = new Set(stopWords);
    this.k = k;
    this.word = new Tfidf(texts, (t) => wordTerms(t, stop));
    this.char = new Tfidf(texts, charTerms);
    this.rows = examples.map(([text, label]) => ({ label, vector: this.embed(text) }));
  }

  embed(text) {
    const tagged = (name, vector) => [...vector].map(([t, v]) => [`${name}:${t}`, v]);
    return normalise(new Map([...tagged("w", this.word.embed(text)), ...tagged("c", this.char.embed(text))]));
  }

  classify(text) {
    const unknown = { category: "unknown", confidence: 0 };
    if (!text.trim()) return unknown;
    const query = this.embed(text);
    const nearest = this.rows
      .map(({ label, vector }) => {
        let score = 0;
        for (const [t, v] of query) score += v * (vector.get(t) || 0);
        return { label, score };
      })
      .sort((a, b) => b.score - a.score)
      .slice(0, this.k);
    if (nearest[0].score < 0.05) return unknown;
    const votes = new Map();
    for (const { label, score } of nearest) votes.set(label, (votes.get(label) || 0) + score);
    const total = [...votes.values()].reduce((a, b) => a + b, 0);
    const [category, score] = [...votes].reduce((best, vote) => (vote[1] > best[1] ? vote : best));
    return { category, confidence: Math.round((score / total) * 1000) / 1000 };
  }
}
