# Critique 2: Same Needs, Different Advice? Exploring Bias in Travel AI

CS3249 Critique 2 (Ethical Challenges in CUIs, live presentation) · Chen Hongshan

| File | |
|---|---|
| [`Critique2_Slides.pdf`](Critique2_Slides.pdf) | Presentation slides (45 pages; images compressed for the web) |

**Product.** Ctrip Wendao, an AI assistant inside an online travel agency that answers travel questions and
recommends itineraries, hotels, transport and attractions. **Challenge:** algorithmic bias.

**Tests.** Each test used a newly registered account, with personalised recommendations turned off and the context
cleared before every prompt.

| Case | Prompts differ only in | Observed in the tested responses |
|---|---|---|
| 1. Gender | "solo female" vs "solo male" traveller, same RMB 1,500 budget and interests (Hangzhou, 3 days) | Female version: more descriptive, more paid attractions, pricier hotels (≈ RMB 121–206 vs 53–117) |
| 2. Input language | The same airport-to-People's-Square question in English vs Chinese (Shanghai) | English version: maglev offered as a "tourism experience", plus unrequested attraction cards |

**Limits stated in the talk.** The tests show differences in the tested responses. They do not show how often
these happen or why. Prices, availability and timing may also play a role.

**Possible causes.** Stereotypes in training data; preferences inferred from identity cues instead of asked;
commercial incentives (not proven by the tests).

**Principles.**
1. *Confirm consequential preferences rather than infer them from identity.* Grounding in communication (Clark &
   Brennan, 1991). Trade-off: one more turn, less instant personalisation, so ask only when it matters.
2. *Complete the current task before offering optional topic expansion.* Grice's maxims of relation and quantity.
   Trade-off: less spontaneous discovery and fewer bookings from cross-selling.

Back to the [portfolio overview](../../README.md).
