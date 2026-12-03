Thanks for posting this, it's a very useful reference. We checked your lists against our own attempt database (every graded attempt we ran, deduplicated: about 1,200 with Gemma 4 31B and 25,000 with E4B). Rates below only count tasks where we have at least 5 attempts.

**Gemma 4 31B: your classes vs our per-task solve rates**

| Your class | Tasks we have data for | Our mean solve rate | Always / sometimes / never solved |
| --- | --- | --- | --- |
| Easy (37) | 23 | 0.91 | 12 / 10 / 1 |
| Intermediate (34) | 22 | 0.43 | 2 / 17 / 3 |
| Impossible (52) | 36 | 0.01 | 0 / 2 / 34 |
| Gold patch fails (6) | 4 | 0.00 | 0 / 0 / 4 |

So your grading matches ours well. The only disagreements:

| Task | Your class | Our 31B solve rate | Attempts | Note |
| --- | --- | --- | --- | --- |
| rich_3296 | easy | 0.00 | 12 | the gold patch also fails in our environment, so this is our setup, not the model |
| rich_3882 | easy | 0.76 | 17 | |
| rich_3521 | impossible | 0.31 | 51 | we used an 8-10 min cap vs your 7-7.5 min; may be the reason (not checked) |
| rich_3063 | impossible | 0.18 | 33 | same |

Your 6 gold-fail tasks fail our gold check too.

**The surprise for us: our environment could not grade 30 of the tasks you solve**

Our gold check (gold patch + the task's tests in a plain Kaggle notebook) passed only 74 of 129 tasks, 105 after some environment fixes. You grade 123. Of the tasks on your easy and intermediate lists, 30 were outside our working set, 15 of them on your easy list, and 17 of the 30 fail the gold check even with our fixes:

| Group | Tasks |
| --- | --- |
| fail even with our env fixes | requests_6589, requests_6592, requests_6629, requests_7205, requests_7309, requests_7315, requests_7328, requests_7427, requests_7433, requests_7502, requests_7505, httpx_3672, fastapi_14356, rich_3064, rich_3130, rich_3296, rich_3782 |
| pass only with our env fixes | fastapi_12942, fastapi_13207, fastapi_14297, fastapi_14303, fastapi_14349, fastapi_14360, fastapi_14361, fastapi_14430, fastapi_14459, fastapi_14482, fastapi_14485, fastapi_14605, fastapi_14791 |

So in practice we tuned almost only on fastapi and rich and never had working requests/httpx tasks locally. How did you set up grading? Docker images per repo, or extra pip installs in the notebook?

**Gemma 4 E4B on your classes** (in case it helps people in the small-model track)

| Your class | Our E4B mean solve rate | Always / sometimes / never solved |
| --- | --- | --- |
| Easy (37) | 0.29 | 1 / 21 / 15 |
| Intermediate (34) | 0.05 | 0 / 10 / 24 |
| Impossible (52) | 0.004 | 0 / 4 / 48 |
| Gold patch fails (6) | 0.00 | 0 / 0 / 6 |

Most of the 15 "never" easy tasks are the environment problem above. These easy tasks are hard for E4B itself, since our 31B solves them 90%+ of the time:

| Task | E4B solve rate | E4B attempts | 31B solve rate |
| --- | --- | --- | --- |
| rich_3043 | 0.00 | 355 | 0.93 |
| rich_3718 | 0.00 | 374 | 0.92 |
| fastapi_14372 | 0.03 | 377 | 1.00 |
| fastapi_14794 | 0.04 | 393 | 0.92 |
| fastapi_14458 | 0.11 | 843 | 1.00 |
| fastapi_13537 | 0.15 | 795 | 1.00 |
| rich_2943 | 0.16 | 830 | 0.92 |
| rich_3518 | 0.24 | 839 | 1.00 |

E4B did solve 4 of your impossible tasks a few times: rich_3052, rich_3063, rich_3521 and rich_3772 (2.9-3.8% each).

@Andrey Kulakov, your union result matches what we saw with E4B: different attempts solve different tasks. We got our best E4B gain by running three attempts per task in parallel (ParallelAgent, each fixer in its own git worktree), checking each with the existing tests, and submitting the fix most of them agree on. Locally that was +2 tasks per 39-task round over the same agent run once; on the public board it is one draw so far (0.06), so not confirmed there.
