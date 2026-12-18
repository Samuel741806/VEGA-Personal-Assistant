# VEGA evaluation — baseline

Generated: 2026-12-16T13:54:24 · Python 3.13.14 · 80 cases

Hermetic run: demo brain (no LLM), mocked weather/search/app-launch, temporary SQLite reset and reseeded before every case.

## Headline

| Metric | Result |
|---|---|
| Intent accuracy | 87.5% (70/80) |
| Content checks | 86.5% (45/52) |
| Response-language adherence | 98.8% (79/80) |
| Language ID (scripted EN/TA/mixed) | 95.4% (62/65) |
| Tanglish usable detection (TA or mixed) | 93.3% (14/15) |
| End-to-end (intent + content) | 83.8% (67/80) |
| Routing latency p50 / p95 | 24.18 ms / 34.12 ms |

## Accuracy by input style

| Style | Cases | Intent | Response language | Language ID |
|---|---|---|---|---|
| English | 29 | 100.0% (29/29) | 100.0% | 100.0% |
| Tamil script | 18 | 77.8% (14/18) | 100.0% | 100.0% |
| Mixed (Tamil + English) | 18 | 77.8% (14/18) | 100.0% | 83.3% |
| Tanglish (romanised) | 15 | 86.7% (13/15) | 93.3% | 93.3% (usable) |

## Intent breakdown

| Intent | Cases | Correct | Accuracy |
|---|---|---|---|
| `capabilities` | 5 | 4 | 80.0% |
| `coding` | 3 | 3 | 100.0% |
| `fallback` | 3 | 3 | 100.0% |
| `greeting` | 7 | 5 | 71.4% |
| `memory_query` | 4 | 3 | 75.0% |
| `memory_update` | 5 | 5 | 100.0% |
| `roadmap` | 5 | 5 | 100.0% |
| `search` | 5 | 5 | 100.0% |
| `system_open` | 8 | 8 | 100.0% |
| `task_add` | 5 | 3 | 60.0% |
| `task_complete` | 5 | 5 | 100.0% |
| `task_list` | 7 | 6 | 85.7% |
| `thanks` | 6 | 4 | 66.7% |
| `time` | 4 | 3 | 75.0% |
| `weather` | 8 | 8 | 100.0% |

## Language detection confusion (scripted styles)

| Expected ↓ / detected → | en | ta | mixed |
|---|---|---|---|
| en | 29 | 0 | 0 |
| ta | 0 | 18 | 0 |
| mixed | 0 | 3 | 15 |

Tanglish is scored separately because romanised Tamil is inherently ambiguous; both `ta` and `mixed` produce an acceptable Tamil-first response.

## Failures

| ID | Style | Utterance | Expected | Got | Issue |
|---|---|---|---|---|---|
| ta_greet_1 | ta | வணக்கம் வேகா | `greeting` | `fallback` | intent |
| ta_thanks_1 | ta | நன்றி வேகா | `thanks` | `fallback` | intent |
| ta_cap_1 | ta | உன்னைப் பற்றி சொல்லு | `capabilities` | `fallback` | intent |
| ta_task_add_1 | ta | நாளை மாலை 5 மணிக்கு அறிக்கை சமர்ப்பிக்கும் பணி சேர் | `task_add` | `fallback` | intent, content |
| ta_road_1 | ta | தரவு விஞ்ஞானி எப்படி ஆகலாம்? | `roadmap` | `roadmap` | content |
| mixed_greet_1 | mixed | வணக்கம் VEGA | `greeting` | `fallback` | intent |
| mixed_thanks_1 | mixed | நன்றி VEGA, super | `thanks` | `fallback` | intent |
| mixed_weather_2 | mixed | நாளை Madurai-ல rain வருமா? | `weather` | `weather` | content |
| mixed_task_add_1 | mixed | நாளை மாலை 5 மணிக்கு AI assignment submit task வை | `task_add` | `fallback` | intent, content |
| mixed_task_list_2 | mixed | இன்று என்ன task இருக்கு? | `task_list` | `search` | intent, content |
| tang_mem_1 | tanglish | en peru Karthik | `memory_update` | `memory_update` | response language |
| tang_mem_q_1 | tanglish | en peru enna | `memory_query` | `memory_update` | intent, content |
| tang_time_1 | tanglish | ippo time enna | `time` | `fallback` | intent |
| tang_weather_1 | tanglish | Chennai weather epdi irukku | `weather` | `weather` | content |

## Methodology

- The corpus contains English, Tamil-script, code-switched Tamil+English and romanised Tanglish utterances across greetings, weather, tasks, memory, roadmaps, time, app control, search, coding and fallback.
- Tools are mocked so results measure routing, planning and language policy rather than external API uptime.
- Every case runs against the same seeded state (Karthik / AI Engineer / Chennai, two open tasks, one completed task), which makes task completion and memory answers repeatable.
- Latency is in-process routing latency, excluding real network and speech recognition. It is a comparative signal, not an end-to-end SLA.
- `intent` is the agent's own route label; content checks assert that the reply actually contains the requested city, task, name or roadmap target.

Raw results: `results_baseline.json` · Dataset hash: `7255ea605494af48…`
