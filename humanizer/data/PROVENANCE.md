# Data dir provenance

Every file in this directory holds derived values, aggregate numbers, or
third-party licensed word lists. No corpus, pool, or post text ships here.
Build source: the phase-5 build (`build_plugin_data.py`, dev-side; one-time
build cost). Provenance also rides in-file (the `_provenance` keys and the
mattr line's comment).

| File | What it holds | Source and license |
|---|---|---|
| politeness-lexicon.json | 80 hedge words, 19 hedge phrases, Liu positive (2,006) and negative (4,783) term lists | released Stanford Politeness API cue lexicon, github.com/sudhof/politeness, Apache-2.0; the license text ships beside this file (politeness-lexicon-LICENSE.txt); repacked to JSON verbatim (parse semantics = the released-lexicon scan) |
| politeness-lexicon-LICENSE.txt | the Apache-2.0 license text of the politeness lexicon | same source |
| concreteness-derived.json | 6,510 single-word lemmas with concreteness ratings (parallel arrays) | Brysbaert, Warriner, Kuperman 2014, Behavior Research Methods 46:904-911 (doi 10.3758/s13428-013-0403-5); rows = the union of table keys hit by the default-voice corpus under the closed-form morphology pass; free-to-read source with no explicit reuse grant located - reuse approved as a derived table by owner ruling 2026-12-10 (REFERENCE-CORPUS.md) |
| mattr-pool-mean.txt | one aggregate number: the MATTR-50 pool mean over the 37 default-voice docs | computed once from the default-voice corpus (aggregate only; provenance comment in-file) |
| style-centroids.npz | 4 x 768 reference centroid vectors (one default-voice doc mean + three LinkedIn year buckets) | StyleDistance/styledistance embeddings aggregated offline (HF cardData license: MIT; attribution in style-reference-meta.json); derived means only - the 682 reference vectors stay dev-side, no text ships |
| style-reference-meta.json | the centroid build provenance (HF id, quant cosine 0.9174 n=3, build date, corpora note, license attribution, signal caveat) | same build; the signal caveat is recorded, not settled (adoption gate = a STEL-class benchmark) |
| default-profile.json | the shipped default-profile slot surface: one slot per measurable dimension (32 register families + counts, situations map, STE rules, battery families, measures, the learn-ledger dimensions, and the 11 Wave-3 register-table slots with deferral notes) | owner directives 2026-12-17 (epic #243 appended work A); register slots mirror the compiled voice_tells state; table slots cite the per-table rulings on issues #228/#229/#230 (2026-12-17); aggregate-only, no text |
