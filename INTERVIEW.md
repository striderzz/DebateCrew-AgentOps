# DebateCrew AgentOps: interview prep

No eval has been run yet. Do not quote accuracy, cost or latency figures until `evals/results/latest.md` exists.

## 30-second pitch

DebateCrew is a multi-agent stress-test for decisions, built with CrewAI and Claude. Two agents argue opposite sides with cited evidence, a judge fact-checks every claim and returns a structured verdict, and the judge is re-run with the sides hidden and the order flipped to catch bias. It streams to a Next.js dashboard and tracks the cost of every call.

## 2-minute pitch

I wanted to answer "can I trust what a model tells me about a decision?" One answer from one model hides the other side and hides how much the phrasing drove it.

So I built a debate. A Researcher gathers sources with web search. A Proponent and an Opponent argue over several rounds and can only cite those sources. A Judge marks each factual claim as supported, unsupported or uncited, scores both sides on a rubric and picks a winner. The order of work is a CrewAI Flow, so it is explicit and repeatable, not decided by a manager model.

The part I care about is that the judge is not trusted by default. It sees "Debater A and B", then judges again with the labels and speaking order swapped, and a changed winner is flagged. An optional judge from another model family gives a second opinion. An eval harness runs 30 motions, 12 of which have a known correct side, so judge accuracy can be measured.

Around that: FastAPI with server-sent events, SQLite event log for replay, a cost ledger with a monthly cap, a fake model so tests run free, CI, Docker, and a read-only public build.

## Questions and answers

### Design

**1. Why multiple agents at all?**
One prompt asked to argue both sides tends to write the side it prefers better. Separate agents each get one goal and no stake in the other.

**2. Which parts are agents and which are code?**
Researcher, Proponent, Opponent and Judge are agents. Ordering, anonymization, metrics, memo rendering and cost accounting are code.

**3. Why a CrewAI Flow and not a Crew with a process?**
The sequence never changes. A Flow gives typed state and explicit steps; a manager model would add cost and variance to decide something already known.

**4. Why did you write your own `BaseLLM`?**
To control the request (structured output, web search, effort, fallbacks) and to see the response (tokens, stop reason, citations) in one place.

**5. What was awkward about CrewAI?**
The custom LLM class is a Pydantic model, so private objects need `PrivateAttr`; `acall` has to be implemented or async kickoff fails; and telemetry has to be switched off through environment variables before import.

**6. Why did you cut the fact-checker and memo writer agents?**
Both would re-read the same transcript. The judge returns claim flags and memo fields in the same structured call.

### Judge and bias

**7. What biases do LLM judges have?**
Position, verbosity, style and self-preference are the common ones.

**8. What do you do about each?**
Position: swap test. Verbosity and style: the prompt says to ignore length, and debaters have a word range. Self-preference: an optional judge from another model family. None of these is a guarantee.

**9. What exactly is swapped?**
Which side is called A, and which speaks first in each round, as the judge reads it. Turn text is unchanged.

**10. What if the winner flips?**
The verdict is shown with a "flipped" mark. It means the debate was close or the judge is order-sensitive, so treat the result as weak.

**11. How do you map A and B back?**
`bias.resolve` uses the ordering to turn A and B scores, winner and claim-flag turn ids back into pro and con.

**12. How do you know the judge is any good?**
On factual motions one side is correct, so accuracy is measurable. The motions are balanced: six where "for" is correct and six where "against" is.

**13. Why balance them?**
A judge that always picks "for" would score 100% on a set where "for" is always right.

**14. What is Cohen's kappa and why report it?**
Agreement between two raters after removing what chance would give. Raw agreement looks high when both mostly pick the same label.

**15. Is confidence calibrated?**
Not measured. Calibration would need more labelled motions than the current twelve.

### Grounding

**16. How are citations produced?**
The web search tool returns cited text with URLs. They are deduplicated by URL and numbered `S1` to `S8`.

**17. What stops a debater inventing a source?**
The prompt limits ids to the pack, the UI marks an unknown id in red, and the judge checks the claim against the snippet. It is detection, not prevention.

**18. How does retrieval work for uploaded files?**
Text is split into chunks of about 700 characters and ranked by term overlap with the motion.

**19. Why not embeddings?**
The files are small and the query is one sentence. It is the first thing I would change for larger corpora.

**20. Could a web page inject instructions?**
Snippets enter the prompt as quoted evidence, and the agents have no tools that act on the world, so the damage is limited to a worse argument or verdict. It is not fully solved.

### Engineering

**21. How does streaming work?**
The flow appends events to SQLite. The SSE endpoint polls for rows after the last id and sends them, so reconnect and replay come free.

**22. Why poll the database instead of an in-memory queue?**
It survives page reloads and multiple viewers with no subscriber bookkeeping. At this scale the cost is negligible.

**23. How do you handle `stop_reason`?**
`max_tokens` retries once with double the limit, `refusal` raises with its category, `pause_turn` continues the search loop.

**24. How is cost calculated?**
Token counts from each response times a price table, plus web searches. Unknown models show `—`.

**25. How does the budget cap work?**
Before each call the month's spend is summed from the ledger; at the cap the call is refused.

**26. How do you test agent code without paying?**
A fake provider returns deterministic, schema-valid replies. Its judge counts citations in the transcript, so the swap logic is really exercised.

**27. What does that not test?**
Model quality, real schema acceptance by the API, refusals and latency. Those need live runs and the eval harness.

**28. How are API keys handled?**
From `.env` or the Settings page. A new key is checked by listing models before it is saved to a gitignored file, and the API only ever returns a masked value.

**29. Is the Settings API safe to expose?**
No. It has no authentication and is meant for localhost. The public site has no backend at all.

**30. Why is the public site static?**
A live one would spend my API budget on anyone's behalf. The showcase replays real event logs and costs nothing to host.

**31. How would you scale this?**
Postgres for storage, a job queue with workers instead of threads, authentication and per-user budgets.

**32. What would you do differently?**
Run real debates earlier. The fake model proves the plumbing but says nothing about argument or judge quality.

**33. How is cost kept down by design?**
The cheapest model does the most calls, the strongest one only judges, output lengths are bounded and the swap check is optional.

**34. What is the weakest part?**
The evaluation is small, and "supported" is checked against a snippet rather than the full source.

## Resume bullet templates

Fill the blanks only from `evals/results/latest.md`.

- Built a multi-agent decision stress-test with CrewAI Flows and the Claude API, with cited evidence, structured judge verdicts and a streaming Next.js dashboard
- Added judge bias controls (anonymized position swap, cross-model panel) and an eval harness over 30 motions, measuring accuracy of —% and swap consistency of —%
- Wrote a custom CrewAI LLM adapter with structured outputs, stop-reason handling, per-call cost ledger and monthly budget cap, at $— per debate
- Shipped FastAPI with server-sent events, SQLite event replay, Docker Compose and GitHub Actions CI
