# {{STUDY_TITLE}}

## Ticket

- Ticket: {{TICKET_KEY}}
- Status: {{STATUS}}
- Research type: {{RESEARCH_TYPE}}
- Level of investment: {{INVESTMENT}}
- Link: {{TICKET_URL}}

## Team

- UXR: {{UXR_NAME}}
- Product manager: {{PM_NAME}}
- Product designer: {{DESIGNER_NAME}}
- Engineering manager: {{EM_NAME}}
- Group / pod: {{POD}}
- Slack channel: {{SLACK_CHANNEL}}

## JTBD & Personas

{{JTBD_REFS}}

{{PERSONA_REFS}}

## Background

{{HISTORY}}

## Key decision

{{DECISION}}

## Hypotheses

{{HYPOTHESES_BLOCK}}

## Assumptions

{{ASSUMPTIONS_BLOCK}}

## RQs

{{RESEARCH_QUESTIONS_BLOCK}}

## Resources

{{RESOURCES_BLOCK}}

## Method

- Method: {{METHOD}}
- Method key: {{METHOD_KEY}}
- Channel: {{CHANNEL}}
- Sample: {{SAMPLE}}
- Persona: {{PERSONA}}
- Session length: {{SESSION_LENGTH}}

Method notes (dated; newest first, one line per change):

- (none yet; append as `method-note YYYY-MM-DD: <change>`)

## Evidence streams

| Stream | Count | Status |
|---|---|---|
| Resources indexed | 0 | pending |
| Session summaries | 0 | pending |
| Codes defined | 0 | pending |
| Themes graduated | 0 | pending |
| Deliverables shipped | 0 | pending |

## Recruitment

- Participant tracker: `recruitment/participants.md`
- Outreach log: `recruitment/outreach-log.md` (newest first)

## Contents

- `Resources/` - indexed evidence: `INDEX.md` lists every item;
  `sessions/` (session summaries; raw transcripts stay gitignored),
  `documents/` (provided docs and first-party non-session inputs),
  `References/` (merged reference notes), `External/` (third-party:
  `desk-research/`, `market-research/`, `analytics/`, `media/`)
- `analysis/` - codebook (`codes.md`), themes (`themes.md`), and the
  needs matrix (`needs-matrix.md`)
- `scripts/` - discussion guides and survey instruments
- `recruitment/` - participants and outreach log
- `deliverables/` - reports, decks, and other outputs
- `.sessions/` - session journals and provenance files

## Provenance

- Provenance log: `.sessions/provenance.jsonl` (written automatically during research sessions)
- Resources index: `Resources/INDEX.md`; cite evidence inline as `[S:<slug>]`
