# Voice corpus licences (phase 1B)

Checked 2026-12-08 from the Hugging Face dataset cards, the generator repos and the providers' current terms. This is an engineering record, not legal advice.

## Status

| Source | Language | Dataset licence | Generator | Commercial training | Decision |
|---|---|---|---|---|---|
| SimpleStories/SimpleStories | EN | MIT | OpenAI gpt-4o-mini-2024-07-18 (Batch API) | Unclear: upstream terms | BLOCKED pending decision |
| MaxLSB/LeCarnet | FR | ODC-By 1.0 | Mistral-Large-Instruct-2411 (Mistral API) | Likely allowed | Allowed with attribution, open points below |

## SimpleStories (English)

- Card: https://huggingface.co/datasets/SimpleStories/SimpleStories. Licence field `mit`. Train 2,115,696 stories, test 21,371. Parquet, text in column `story`; a `model` column holds the generator id.
- Every story is gpt-4o-mini output. OpenAI's terms list under "What you cannot do": "Use Output to develop models that compete with OpenAI." "Compete" is not defined. The MIT licence comes from the dataset authors and cannot lift restrictions that OpenAI's terms put on its outputs.
- Our voice model is a 20M to 150M child-voice model, not a general assistant. Whether that counts as "competing" is a judgement for the team or counsel, not for engineering.
- Not yet read: the OpenAI Services Agreement (API/business terms) in force in 2024, when the stories were generated.
- Attribution if used: MIT notice (copyright and licence text) kept with any redistributed copy. The README asks users to cite: Finke et al., "Parameterized Synthetic Text Generation with SimpleStories", arXiv:2504.09184 (2025).

## LeCarnet (French)

- Card: https://huggingface.co/datasets/MaxLSB/LeCarnet. Licence field `odc-by` (Open Data Commons Attribution 1.0). Train 2,006,397, validation 20,542, test 50. Parquet, one column `text`. Code repo https://github.com/MaxLSB/le-carnet is MIT (code only).
- Generated with Mistral-Large-Instruct-2411 through the Mistral API. Mistral's Commercial Terms of Service, section 3.1: the customer "owns all Output". The only training restriction found applies to image outputs (3.3). The Mistral Research License (non-commercial) covers the model weights, not API outputs.
- ODC-By permits commercial use. Attribution terms: any public use of the database, or of works produced from it, must carry a notice naming the database and its licence. Our notice: "Trained in part on LeCarnet (MaxLSB, jddqd), available under the Open Data Commons Attribution License 1.0, https://huggingface.co/datasets/MaxLSB/LeCarnet." This notice goes in the model card and in the in-app credits.
- Open points: (a) the Mistral terms in force when the data was generated were not read, only the 2026 version; (b) confirm that generation used the API and not self-hosted weights under the research licence. The repo's `make generate-mistral` uses the API.

## Recording

Both sources and their decisions go into models/voice/data/manifest.yaml when the corpus pipeline is built.
