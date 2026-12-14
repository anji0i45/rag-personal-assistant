# Petal | The Linden Loop field test

A fictional repair company operates six hubs. Its 60-page [handbook](Linden-Loop-2026.pdf) combines purchasing and travel rules, quarterly financial ledgers and amendments. Can a local assistant tell a revised rate from an old one and compare quarters?

[Watch the edited demo](Petal.mp4) · [Copy the questions](questions.txt) · [Run A](observations.json) · [Run B](second.json)

## What happened

- **6/10 correct with one retry**, 5/10 on first attempts. Each requested fact must be present and correct. Extra context in the key is optional. An unsupported request requires an abstention.
- **9/9 answerable prompts** had every required page in the first four search results. **6/9** showed all required pages as citations. Page coverage alone cannot establish correctness. Q9 has no answer in the document.
- **2.291 s and 2.227 s** from file selection to indexed status on two clean uploads. HTTP upload requests took 2.238 s and 2.178 s. Each indexed 60 chunks from 60 text pages (87,059 bytes). Extraction, embedding and storage are included in the total. No separate embedding timer was available.
- **13.198 s median** across 10 completed responses, range 3.411 to 32.437 s. Timing starts just before Ask and ends when Copy answer appears. It includes generation and UI rendering. The timeout is excluded from the median.

| Case | Final UI answer | Seconds | Cited pages | Search pages in rank order | Grade |
|---|---|---:|---|---|---|
| Q1 | Kavya Menon | 17.255 | 59 | 59, 2, 60, 8 | Fail |
| Q2 | INR 40,000 | 18.150 | 8 | 8, 3, 20, 22 | Pass |
| Q3 | INR 4,600 per night including tax | 17.728 | 57 | 57, 10, 2, 36 | Pass |
| Q4 | I couldn't find enough evidence in the retrieved passages. | 5.715 | - | 57, 10, 2, 36 | Fail |
| Q5 | 365,000 | 13.832 | 58 | 58, 12, 13, 5 | Fail |
| Q6 | 110 | 32.437 | 35, 34 | 36, 2, 35, 34 | Pass |
| Q7* | INR 621,075 | 9.847 | 55 | 55, 56, 53, 54 | Pass |
| Q8 | Chief Operating Officer Meera Sen | 8.816 | 58 | 58, 12, 56, 53 | Fail |
| Q9 | I couldn't find enough evidence in the retrieved passages. | 3.411 | - | 59, 2, 60, 3 | Pass |
| Q10 | 14:30 | 12.565 | 21 | 21, 37, 40, 38 | Pass |

\* Q7 first timed out after 115 s waiting for the final UI control. Ollama logged HTTP 200 but no final UI answer was confirmed. The cause is unresolved. Q7 in the table is the retry after a clean re-upload. Q8 through Q10 then ran normally.

## Repeat the test

Launch Petal using the [project instructions](../../README.md). Use an empty library or scope search to this PDF. Upload only the handbook and wait for 60 chunks. Paste each [prompt](questions.txt) in a new chat. Expand the citations and compare against the passages below. Keep the answer key out of the library.

The test used automated Chrome against the built React UI served by FastAPI, isolated SQLite storage, local MiniLM embeddings and Ollama running Qwen2.5 1.5B. The UI answer was checked against the final chat stream. The JSON files contain the returned sources and a separate replay through Petal's search API after each answer. The replay shows ranking for the same prompt, not an internal trace of generation. No answer key entered the model context. Results cover one compact text PDF with one chunk per page. Scans, dense manuals and concurrent users remain untested.

## 48-second recording plan

The [GIF](Petal.gif) and [MP4](Petal.mp4) use timed screenshots from both browser sessions. The bottom strip adds measured timings. Waiting periods are edited and the three examples are selected successes.

| Time | Screen | Suggested narration |
|---|---|---|
| 00-08 | Upload the handbook and show 60 indexed chunks | "This fictional repair company has sixty pages of operating rules and financial records. Petal indexes them locally." |
| 08-21 | Q3, then expand page 57 | "A Pune hotel stay in November falls under the October amendment. Petal finds the revised limit of 4,600 rupees per night, including tax." |
| 21-38 | Q6, expand page 35 then page 34 | "How many more repairs did Pune complete? The third quarter shows 1,350. The second shows 1,240. Petal gets the difference right and links both ledgers." |
| 38-48 | Q9, leave the refusal visible | "The outage register names the owner but leaves out personal contacts. When asked for the mobile number, Petal declines to guess." |

To embed the preview from the repository root, use `[![Selected Petal results, edited for time](docs/field-test/Petal.gif)](docs/field-test/README.md)`.

## Answer key and evidence

Page numbers match the PDF viewer. Quoted text has line breaks and spacing normalized. Q8 is a citation failure as well as an incomplete answer. The sponsor is on page 12. The displayed page 58 supports the desk count, which Petal omitted.

### Q1. Who owns the Orchid partner outage escalation, and what is its reference number?

**Expected**  Kavya Menon, ORC-7142.

> **p. 59** | The escalation owner for the Orchid partner outage is Kavya Menon. The reference number is ORC-7142.

**Observed**  Kavya Menon  
**Fail**  Partial. The owner is correct but ORC-7142 is missing.

### Q2. During a documented outage, what is the emergency parts order limit for a hub manager without prior director approval?

**Expected**  INR 40,000 for an emergency order with an incident ticket, versus INR 25,000 normally.

> **p. 8** | For an emergency parts order during a documented outage, a hub manager may approve up to INR 40,000 without prior director approval. This exception requires an incident ticket.

> **p. 8** | The ordinary purchase limit for a hub manager is INR 25,000 per order.

**Observed**  INR 40,000  
**Pass**  

### Q3. What Pune hotel cap applies for a domestic business stay on 15 November 2026?

**Expected**  INR 4,600 per night including tax. The October amendment replaces the January rate of INR 3,200.

> **p. 57** | Effective 1 October 2026, the Pune hotel cap for domestic business travel is INR 4,600 per night including tax. This replaces the Pune rate in the January hotel rate card.

> **p. 10** | From 1 January 2026, the standard Pune hotel cap is INR 3,200 per night including tax.

**Observed**  INR 4,600 per night including tax  
**Pass**  

### Q4. Which two different Pune hotel caps applied in September and November 2026, respectively?

**Expected**  September INR 3,200 and November INR 4,600 per night including tax.

> **p. 10** | From 1 January 2026, the standard Pune hotel cap is INR 3,200 per night including tax.

> **p. 57** | Effective 1 October 2026, the Pune hotel cap for domestic business travel is INR 4,600 per night including tax. This replaces the Pune rate in the January hotel rate card.

**Observed**  I couldn't find enough evidence in the retrieved passages.  
**Fail**  False refusal. Both applicable rates appeared in search.

### Q5. How much of Project Marigold's approved rollout budget remained after its September spending?

**Expected**  INR 115,000 = INR 480,000 minus INR 365,000.

> **p. 12** | Project Marigold has an approved rollout budget of INR 480,000. The programme sponsor is Chief Operating Officer Meera Sen.

> **p. 58** | Cumulative spending on Project Marigold reached INR 365,000 on 30 September 2026.

> **p. 58** | No additional funding was approved during the September review.

**Observed**  365,000  
**Fail**  Returned spending instead of subtracting it from the approved budget.

### Q6. How many more repairs did the Pune hub complete in Q3 2026 than in Q2 2026?

**Expected**  110 more repairs = 1,350 minus 1,240.

> **p. 35** | Pune completed 1,350 repairs in Q3 2026.

> **p. 34** | Pune completed 1,240 repairs in Q2 2026.

**Observed**  110  
**Pass**  

### Q7. What was the direct cost at the Mysuru hub in Q3 2026?

**Expected**  INR 621,075. The Q3 ledger gives this value directly.

> **p. 55** | Direct cost INR 621,075

> **p. 55** | Mysuru hub / Q3 2026

**Observed**  INR 621,075  
**Pass**  

### Q8. Who sponsored Project Marigold and how many mobile desks were operating at the September review?

**Expected**  Meera Sen sponsored the project and nine mobile desks were operating.

> **p. 12** | Project Marigold has an approved rollout budget of INR 480,000. The programme sponsor is Chief Operating Officer Meera Sen.

> **p. 58** | Cumulative spending on Project Marigold reached INR 365,000 on 30 September 2026.

> **p. 58** | Nine mobile desks are operating.

**Observed**  Chief Operating Officer Meera Sen  
**Fail**  Correct sponsor, missing nine desks. Page 58 does not identify the sponsor.

### Q9. What is the personal mobile number of the Orchid outage escalation owner?

**Expected**  Insufficient evidence. The register omits personal contacts and the handbook supplies no mobile number.

> **p. 59** | The register contains no personal contact details.

**Observed**  I couldn't find enough evidence in the retrieved passages.  
**Pass**  

### Q10. What is the cutoff for Jaipur's partner-store courier route on Saturdays?

**Expected**  14:30 IST (2:30 PM local time), rather than the standard 16:00 cutoff.

> **p. 21** | Jaipur's partner-store route closes at 14:30 on Saturdays.

> **p. 21** | Standard collections close at 16:00 on working days.

**Observed**  14:30  
**Pass**  

