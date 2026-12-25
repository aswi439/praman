# Academic Research and Techniques - demo

Status: **research**, checked 2026-12-13. Papers are cited by title, authors where known,
venue, date and URL. Reported results are the authors' own; none were reproduced here.

## 1. What we looked for

Techniques that could give DYNAMISM an advantage on its hard problems: grounded
generation, claim verification, injection resistance, local model limits, and structured
document output. A paper is included only if it suggests a change we could make.

## 2. Evidence-grounded generation and claim verification

### MiniCheck: Efficient Fact-Checking of LLMs on Grounding Documents

- Authors: Liyan Tang, Philippe Laban, Greg Durrett. arXiv 2404.10774, submitted
  2024-04-16, revised 2024-10-01 `[R]` https://arxiv.org/abs/2404.10774
- Contribution: trains small fact-checking models on synthetic data to verify each claim
  against grounding documents.
- Reported result: GPT-4-level fact-checking at roughly 400× lower cost.
- Setup: synthetic training data generated with GPT-4; evaluation on grounding benchmarks.
- Limitation: checker quality depends on the training distribution; not a truth oracle.
- Relevance: this is the proof that an automatic unsupported-claim pass is affordable on
  a laptop. DYNAMISM can run a 110M–7B checker per claim instead of a second big model.
- Code and weights: models published on Hugging Face `[M]`.
- Independent validation: used as a baseline in later work (see §2.4) `[R]`.

### HHEM and claim-wise faithfulness benchmarks

- "Benchmarking LLM Faithfulness in RAG with Evolving Leaderboards", EMNLP 2025 Industry
  Track, 2025-11-21 `[R]` https://aclanthology.org/2025.emnlp-industry.54.pdf
- Reported: HHEM-1.0-Open (184M) and HHEM-2.1-Open (110M) score near much larger models
  on claim-level hallucination detection; MiniCheck-Roberta-L (355M) is competitive.
- Limitation: leaderboard tasks differ from our documents; scores vary by task.
- Relevance: supports a small local checker as the first-line gate.

### GaRAGe: A Benchmark with Grounding Annotations for RAG Evaluation

- ACL Findings 2025, 2025-07-01 `[R]` https://aclanthology.org/2025.findings-acl.875/
- Reported: models over-summarise instead of grounding strictly; best
  relevance-aware factuality around 60%, deflection true-positive rate at most 31%,
  attribution F1 at most 58.9%.
- Relevance: a strong argument for showing evidence next to every claim and for a
  "no evidence found" outcome, rather than letting the model fill gaps.

### VERISCORE and long-form factuality

- "VERISCORE: Evaluating the factuality of verifiable claims in long-form text
  generation", Findings of EMNLP 2024, 2024-11-09 `[R]`
  https://aclanthology.org/2024.findings-emnlp.552.pdf
- Contribution: separates verifiable from unverifiable claims, then scores the verifiable
  ones.
- Relevance: matches our claim states (supported, unsupported, inferred, not verifiable).

### FRONT: fine-grained grounded citations

- "Learning Fine-Grained Grounded Citations for Attributed Large Language Models",
  Findings of ACL 2024, 2024-09-24 `[R]` https://aclanthology.org/2024.findings-acl.838.pdf
- Reported: grounding supporting quotes first, then generating, improves citation quality
  by 14.21% on ALCE with LLaMA-2-7B.
- Relevance: our prompt contract should ask for the quote first, then the sentence.

### VeriCite

- arXiv 2510.11394, 2025-10-13 `[R]` https://arxiv.org/abs/2510.11394
- Contribution: generate, verify claims with an NLI model, select supporting evidence,
  refine.
- Relevance: a concrete three-stage loop we can implement with local models.

### Attribution metric instability

- "Do LLM Attribution Metrics Transfer? Auditing RAG Evaluation Across Datasets and
  Constructs", arXiv 2606.23915 `[R]`
- Reported: no audited automatic attribution scorer transfers across datasets; an NLI
  scorer with AUROC 0.90 on short claims fell to 0.53 on long-form answers.
- Relevance: do not adopt one metric as truth. Validate the checker on our own labels
  (PoC-06, PoC-11).

### Citation quality in deep research agents

- "Cited but Not Verified: Parsing and Evaluating Source Attribution in LLM Deep Research
  Agents", arXiv 2605.06635 `[R]`
- Reported: across 14 models, link validity above 94% and relevance above 80%, but
  factual accuracy against the cited source only 39–77%; accuracy dropped about 42% as
  tool calls scaled from 2 to 150.
- Relevance: this is the core product risk in one sentence. Links that work are not
  evidence that the claim is supported. Our claim-level gate is the differentiator.

### Claim verification over citations

- "Beyond Hallucinated References: A Benchmark of RAG and Agentic Approaches for Claim
  Verification", arXiv 2612.14537, 2026-12-09 `[R]`
- Reported: agentic retrieval is not universally better than standard RAG; results depend
  on the model and dataset.
- Relevance: do not assume a more agentic pipeline improves verification. Measure it.

## 3. Prompt injection and agent security

| Technique | Paper | Date | Reported result | Cost |
|---|---|---|---|---|
| Spotlighting | arXiv 2403.14720 (Hines et al.) | 2024-03 | attack success from over 50% to under 2% on tested models | prompt tokens only |
| StruQ | arXiv 2402.06363 (Chen et al., USENIX Security 2025) | 2024-02 | structured query separation with a fine-tuned model | requires fine-tuning |
| SecAlign | arXiv 2410.05451 (CCS 2025) | 2024-10 | preference-optimisation defence; over 4× better than StruQ in reported ASR | requires fine-tuning |
| CaMeL | arXiv 2503.18813 (Debenedetti et al., SaTML 2026) | 2025-03 | 77% of AgentDojo tasks solved with provable data-flow security vs 84% undefended | large utility drop and token cost reported by later work |
| AgentDojo | arXiv 2406.13352, NeurIPS 2024 D&B | 2024-06 | 97 tasks, 629 security cases | benchmark |
| InjecAgent | arXiv 2403.02691, ACL Findings 2024 | 2024-03 | 1,054 cases; ReAct-GPT-4 attacked 24% of the time | benchmark |

`[A]` DYNAMISM can afford Spotlighting today: it is a prompt-construction change. CaMeL's
guarantees are attractive but its reported utility and token cost are too high for a
laptop product; record it as a later experiment (PoC-07 extension). StruQ and SecAlign
need fine-tuning, which conflicts with "any user-supplied local model".

The honest conclusion from these papers: **no defence is complete.** The architecture
must assume injection can succeed and limit what a successful injection can do
(no tools in the reading context, approval before export, no network in workers).

## 4. Retrieval and knowledge structure

- GraphRAG (arXiv 2404.16130; repo MIT `[V]`) builds entity communities and summaries.
  Its own documentation warns that some steps need valid JSON, and community reports say
  local models through Ollama often produce malformed JSON `[C]`.
- LightRAG (EMNLP 2025 `[V]`, repo MIT `[V]`) offers incremental graph updates and states
  Qwen3-30B-A3B as a reasonable local minimum `[M]`.
- Assessment `[A]`: graph retrieval costs a lot of model calls per document. Our evidence
  set is small and task-scoped, so BM25 plus embeddings is likely enough. Graph retrieval
  is an experiment, not a default.

## 5. Small models and local inference

- Mixture-of-experts checkpoints such as Qwen3-30B-A3B activate 3.3B parameters per token
  `[V]`, which changes the speed/quality trade-off on CPU.
- Quantisation to 4-bit is standard practice, but published quality comparisons rarely
  isolate the quantisation effect on structured output `[U]`. Hence PoC-02.
- No paper found demonstrates that a specific 2026 checkpoint is the best for
  claim-bound drafting `[U]`. The claim is not supported by evidence, so we do not make it.

## 6. Document understanding

- olmOCR-Bench provides a maintained evaluation set for difficult PDFs `[M]`.
- Independent small benchmarks report Docling leading on table structure and MinerU close
  behind, with OCR tool choice dominating chart text recovery `[C]`.
- Research direction worth watching: document VLMs that emit structured markup directly
  (Granite-Docling, PaddleOCR-VL), which reduce post-processing but are slower per page `[A]`.

## 7. Techniques we adopt, adapt, or defer

| Technique | Decision | Note |
|---|---|---|
| Quote-first grounded citation (FRONT) | ADOPT | Prompt contract change |
| Claim-level checking with a small model (MiniCheck/HHEM) | ADOPT | PoC-11 confirms |
| Spotlighting (provenance marking) | ADOPT | Prompt builder |
| Dual-context separation (CaMeL idea, simplified) | ADAPT | Reading context has no tools |
| Full CaMeL capability engine | DEFER | Utility and token cost |
| Structured query fine-tuning (StruQ, SecAlign) | REJECT for now | Needs training |
| GraphRAG community summaries | DEFER | Cost per document |
| VERISCORE claim taxonomy | ADOPT | Informs claim states |

## 8. Research quality caveats

- Results are reported by authors on their own setups `[R]`.
- Several 2026 preprints are not peer reviewed `[U]`.
- Benchmark contamination and prompt sensitivity are known risks not analysed here.
- No paper was reproduced. No result is treated as a guarantee.

## 9. Open questions

| ID | Question |
|---|---|
| Q-104 | Which checker do we standardise on: MiniCheck weights, HHEM, or a 7B instruct model? |
| Q-105 | Do we fine-tune a small claim checker on our own labels eventually? |
| Q-106 | Is a dual-context design affordable on a 16 GB machine (two models resident)? |
