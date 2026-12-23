# Data dir provenance

Every file in this directory holds derived values, aggregate numbers, or
third-party licensed word lists. No corpus, pool, or post text ships here.
Build source: the phase-5 build (`build_plugin_data.py`, dev-side; one-time
build cost). Provenance also rides in-file (the `_provenance` keys and the
mattr line's comment). The Wave-3 register tables live in the `register/`
subdirectory (section below); each carries its own `_provenance` key.

| File | What it holds | Source and license |
|---|---|---|
| politeness-lexicon.json | 80 hedge words, 19 hedge phrases, Liu positive (2,006) and negative (4,783) term lists | released Stanford Politeness API cue lexicon, github.com/sudhof/politeness, Apache-2.0; the license text ships beside this file (politeness-lexicon-LICENSE.txt); repacked to JSON verbatim (parse semantics = the released-lexicon scan) |
| politeness-lexicon-LICENSE.txt | the Apache-2.0 license text of the politeness lexicon | same source |
| concreteness-derived.json | 6,510 single-word lemmas with concreteness ratings (parallel arrays) | Brysbaert, Warriner, Kuperman 2014, Behavior Research Methods 46:904-911 (doi 10.3758/s13428-013-0403-5); rows = the union of table keys hit by the default-voice corpus under the closed-form morphology pass; free-to-read source with no explicit reuse grant located - reuse approved as a derived table by owner ruling 2026-12-10 (REFERENCE-CORPUS.md) |
| aoa-derived.json | 31,105 single words with mean age-of-acquisition ratings in years (parallel arrays) | Kuperman, Stadthagen-Gonzalez & Brysbaert 2012, Behavior Research Methods 44:978-990 (doi 10.3758/s13428-012-0210-4); source OSF project d7x6q (unreachable 2026-12-22), read from the public mirror en.aoa.csv (HF StephanAkkerman/English-Age-of-Acquisition; source sha256 in-file); no explicit reuse grant located - reuse approved as a derived table by owner ruling D1 (issue #268, 2026-12-20); sidecar aoa-derived-LICENSE.txt |
| aoa-derived-LICENSE.txt | the AoA attribution and terms sidecar | same source |
| vad-derived.json | 13,802 single words with mean valence, arousal, dominance on the 1-9 scale (three parallel arrays) | Warriner, Kuperman & Brysbaert 2013, Behavior Research Methods 45:1191-1207 (doi 10.3758/s13428-012-0314-x); source = the journal supplementary BRM-emot-submit.csv (source sha256 in-file); no explicit reuse grant located - reuse approved as a derived table by owner ruling D1 (issue #268, 2026-12-20); sidecar vad-derived-LICENSE.txt |
| vad-derived-LICENSE.txt | the VAD attribution and terms sidecar | same source |
| rm-marker-derived.json | 96 single words in four RM categories: sensory-perceptual, spatial, temporal, cognitive-operations (parallel arrays) | Johnson & Raye 1981, Psychological Review 88(1):67-85; Sporer 1997; Vrij et al. 2000; criteria reviewed in Gancedo, Farina, Abad & Diez 2021, European Journal of Psychology Applied to Legal Context 13(2):99-110 (doi 10.5093/ejpalc2021a10); the checklist papers publish no word list, so word membership is our selection instantiating each criterion (owned selection, stated in-file); owner ruling D4 (issue #276, 2026-12-20); report-only, a measured FP bench and a separate ruling are required before any advisory use; sidecar rm-marker-derived-LICENSE.txt |
| rm-marker-derived-LICENSE.txt | the RM attribution and terms sidecar | same source |
| gamache-derived.json | the validated 52-word regulatory-focus list, 27 promotion + 25 prevention (parallel arrays) | Gamache, McNamara, Mannor & Johnson 2015, Academy of Management Journal 58(4):1261-1282 (doi 10.5465/amj.2013.0377); the English list read from S1 Table of Marszalek, Miazek & Roczniewska 2023, PLOS ONE 18(7):e0288726 (CC BY 4.0); owner ruling D4 (issue #276, 2026-12-20); sidecar gamache-derived-LICENSE.txt |
| gamache-derived-LICENSE.txt | the Gamache attribution and terms sidecar | same source |
| attribution-verb-derived.json | 16 head verbs in 65 word entries (with explicit inflected forms), groups speech, mental, speech-act, manner | Li, Zhao & Lou 2023, Frontiers in Psychology 14:1137382 (doi 10.3389/fpsyg.2023.1137382, CC BY 4.0), which adopts Xin & Gao 2019 and quotes Yamashita 1998; the mix is noted in-file; owner ruling D4 (issue #276, 2026-12-20); sidecar attribution-verb-derived-LICENSE.txt |
| attribution-verb-derived-LICENSE.txt | the attribution-verb attribution and terms sidecar | same source |
| lcm-derived.json | 7,477 verbs with one LCM class each: 2,794 DAV, 4,057 IAV, 626 SV (parallel arrays) | the LCM dictionary of github.com/ryanboyd/autoLIB (MIT, Copyright (c) 2025 Ryan L. Boyd); after Collins & Boyd 2025, Journal of Language and Social Psychology 44(3-4) (doi 10.1177/0261927X251318887), based on Seih et al. 2017 and the General Inquirer; owner rulings D3 (issue #275) and D4 (issue #276), 2026-12-20; sidecar lcm-derived-LICENSE.txt |
| lcm-derived-LICENSE.txt | the MIT license text plus the LCM attribution sidecar | same source |
| causal-lexicon-derived.json | 71 single words, one category each: 10 causal connectives + 61 causative verb forms (parallel arrays, plus the per-category lists) | our selection instantiating the causal categories of Halliday & Hasan 1976 (Cohesion in English); Sanders, Spooren & Noordman 1992, Discourse Processes 15(1):1-35; Kintsch 1998 (Comprehension); Trabasso & Sperry 1985, Journal of Memory and Language 24(5):595-611; Wolff 2003, Cognition 88(1):1-48; the sources publish no enumerated list, so word membership is our selection (owned selection, stated in-file); owner standing execution order 2026-12-23 chat ("you do everything") plus the W2 RM precedent accept it (issue #272; the RM row's ruling D4 on issue #276 is the precedent); sense-ambiguity caveat: single-token matches include non-causal uses of since/so/lead/drive/force/result, so promotion to advisory stays reserved; report-only battery row L5-15, never gates; sidecar causal-lexicon-derived-LICENSE.txt |
| causal-lexicon-derived-LICENSE.txt | the causal-lexicon attribution and terms sidecar | same source |
| mattr-pool-mean.txt | one aggregate number: the MATTR-50 pool mean over the 37 default-voice docs | computed once from the default-voice corpus (aggregate only; provenance comment in-file) |
| style-centroids.npz | 4 x 768 reference centroid vectors (one default-voice doc mean + three LinkedIn year buckets) | StyleDistance/styledistance embeddings aggregated offline (HF cardData license: MIT; attribution in style-reference-meta.json); derived means only - the 682 reference vectors stay dev-side, no text ships |
| style-reference-meta.json | the centroid build provenance (HF id, quant cosine 0.9174 n=3, build date, corpora note, license attribution, signal caveat) | same build; the signal caveat is recorded, not settled (adoption gate = a STEL-class benchmark) |
| default-profile.json | the shipped default-profile slot surface: one slot per measurable dimension (32 register families + counts, situations map, STE rules, battery families, measures, the learn-ledger dimensions, and the 11 Wave-3 register-table slots pointing at the landed tables) | owner directives 2026-12-17 (epic #243 appended work A); register slots mirror the compiled voice_tells state; table slots cite the per-table rulings on issues #228/#229/#230 (2026-12-17); aggregate-only, no text |

## register/ (Wave 3, 2026-12-18)

The 11 tables in `register/` are owner-granted aggregate register tables
(per-table rulings on issues #228/#229/#230, granted 2026-12-17; owner
license-posture ruling 2026-12-17). Build basis: the screened corpora only
(chat/interview/application screens, 2026-12-17); synthetic sources
contribute zero rows; rate rows are English-only where the ruling set that
default; rows cited from the wave-2 aggregates name that basis in
`_provenance`. Each file carries `_provenance` (ruling issue link, license
line, build date, aggregate_only: true); no corpus text ships.

| File | What it holds | Source and license |
|---|---|---|
| chat-burst-stats.json | messages-per-turn bins + chars-per-message percentiles + sender-alternation reference (521,559 docs / 1,862,393 messages) | slack-chats (admin-permissioned collection, anonymized IDs; license-posture ruling), ubuntu-dialogue (research release, citation Lowe et al. 2015), discord-openmicae (Apache-2.0), nus-sms (CC BY 4.0) |
| chat-latency-stats.json | sender-change response gaps (pooled n=413,514, buckets 5 s..24 h) + thread-revival shares at the >= 24 h rule; DM row `unavailable` | same 4 human sources; gaps are message-pair rows, not sender-verified turns (caveat in-file) |
| chat-disfluency-rates.json | contraction/lowercase/terminal-punct message + per-1k-words rates (1,859,901 rate-row messages / 26,439,379 words; 540 docs excluded by the non-ASCII-majority rule) | same 4 human sources; English-only rows (ruling build default) |
| chat-conventions.json | emoji/emoticon/ellipsis/greeting/closing rates + per-marker hedge rows (19-item fixed list; label-vs-enumeration note in-file) | same 4 human sources; English-only rows |
| interview-question-stats.json | 1,250 transcripts; 24,515 questions; q/turn 1.557; qtype shares; probe follow-up 0.0903 (cross-check vs wave-2 in-file) | anthropic-interviewer (CC-BY variant caveat; informed consent for public release stated on card) |
| interview-hedges-rates.json | 24-item inventory + 4 uncertainty markers; anthropic-participants 0.6212/100 (n=946,348); annomi strata rows; AMI/ICSI meeting rows cited (subsample basis noted) | anthropic-interviewer; annomi (openrail tag; analysis-only posture); AMI/ICSI CC BY 4.0 (cited) |
| verbatim-disfluency-rates.json | verbatim-only disfluency (AMI/ICSI spoken rows cited; anthropic typed rows recomputed, n=985,115); callcenter divergence reference with the CC BY-NC 4.0 line; ASR corpora excluded | AMI/ICSI CC BY 4.0; CallCenterEN CC BY-NC 4.0 (cited); anthropic-interviewer |
| interview-vocab-stats.json | 6 families per 1k words (anthropic + annomi strata rows); meeting rows + linkedin contrast rows cited | anthropic-interviewer; annomi; AMI/ICSI CC BY 4.0; li-corpus read-only cite |
| resume-bullet-stats.json | 210,250 CVs (3 excluded non-ASCII-majority); 910,113 bullets; length/quantification/first-person/opening rates; screened-composition basis note in-file | djinni-candidate-profiles, MIT (anonymized claim recorded, not row-audited - R3 condition) |
| jd-requirement-stats.json | 141,897 JDs; length + phrasing rates + keyword density; learn-side reference target only (never a gate target) | djinni-job-descriptions, MIT (same anonymized-claim caveat) |
| taxonomy-coverage.json | O*NET + SkillSpan + TechWolf vocabulary (17,877 words) vs 233,578 corpus unique words; coverage 0.0575 (full-corpus pass; wave-2 20% sample recorded beside it); capped top-50 word->count rows (Brysbaert-derived-table shape) | O*NET 31.1 CC BY 4.0; SkillSpan gold CC BY 4.0; TechWolf JobBERT MIT; corpus side djinni MIT; ESCO absent (deferred download, owner action) |

## W4 surprisal wave: no new data table (1.25.0, issue #270)

No data table lands with the 1.25.0 surprisal wave, so this ledger gains no
row. The six battery rows (L10-21 to L10-26) are computed at run time from
the user's own local causal LM by `learn/voice_surprisal.py`, and nothing
from that computation ships: the model-output cache under the learned-state
directory stores digest keys plus measures only (model name, snapshot id
and sha256, never text). The MIT-licensed minicons wrapper is a user-side
dependency, not vendored data, so it needs no LICENSE sidecar here; the
root `PROVENANCE.md` carries the tool row with the source chain and the
local-LM posture.
