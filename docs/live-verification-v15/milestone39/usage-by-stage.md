# Model usage by stage

Seconds are summed request durations, including parallel requests.

| Stage | Tier | Requests | Succeeded | Failed | Seconds | Models that answered |
| --- | --- | --- | --- | --- | --- | --- |
| coherence-check | capable | 171 | 94 | 77 | 826 | gemini-helium 52, gemini-3-flash-preview 36, gemini-3.5-flash 5, gemini-3.8-flash 1 |
| entailment-check | capable | 120 | 64 | 56 | 538 | gemini-3-flash-preview 32, gemini-helium 29, gemini-3.5-flash 3 |
| repair | capable | 113 | 60 | 53 | 579 | gemini-3-flash-preview 29, gemini-helium 28, gemini-3.5-flash 2, gemini-3.8-flash 1 |
| review | capable | 113 | 44 | 69 | 903 | gemini-helium 27, gemini-3-flash-preview 16, gemini-3.5-flash 1 |
| writing | capable | 94 | 44 | 50 | 1003 | gemini-3-flash-preview 21, gemini-helium 17, gemini-3.5-flash 3, gemini-3.8-flash 3 |
| technical-check | capable | 60 | 40 | 20 | 270 | gemini-helium 29, gemini-3-flash-preview 9, gemini-3.5-flash 2 |
| analysis-check | capable | 40 | 22 | 18 | 292 | gemini-3-flash-preview 9, gemini-helium 9, gemini-3.5-flash 4 |
| source-screen | capable | 33 | 16 | 17 | 497 | gemini-helium 8, gemini-3-flash-preview 5, gemini-3.5-flash 3 |
| page-balance | capable | 31 | 13 | 18 | 129 | gemini-helium 7, gemini-3-flash-preview 6 |
| layout-repair | capable | 23 | 12 | 11 | 65 | gemini-3-flash-preview 8, gemini-helium 4 |
| planning | capable | 17 | 8 | 9 | 227 | gemini-helium 5, gemini-3-flash-preview 2, gemini-3.5-flash 1 |
| outline | capable | 10 | 8 | 2 | 95 | gemini-helium 4, gemini-3-flash-preview 2, gemini-3.8-flash 1, gemini-3.5-flash 1 |
| research-plan | light | 8 | 7 | 1 | 24 | gemini-3.5-flash-lite 6, gemini-3.1-flash-lite 1 |
| claim-recovery | capable | 6 | 3 | 3 | 97 | gemini-helium 2, gemini-3-flash-preview 1 |
| summary | capable | 6 | 3 | 3 | 21 | gemini-helium 2, gemini-3-flash-preview 1 |
| figure-repair | capable | 5 | 3 | 2 | 6 | gemini-3-flash-preview 2, gemini-helium 1 |
| indicator-choice | light | 2 | 1 | 1 | 25 | gemini-3.1-flash-lite 1 |
| classification | light | 1 | 1 | 0 | 1 | gemini-3.1-flash-lite 1 |
| **Total** | | 853 | 443 | 410 | 5598 | |

| Run | Case | Requests | Succeeded | Seconds |
| --- | --- | --- | --- | --- |
| run133 | h03-green-revolution | 139 | 79 | 871 |
| run134 | h07-rc-beam | 111 | 91 | 278 |
| run135 | h07-rc-beam | 29 | 19 | 121 |
| run136 | h03-green-revolution | 37 | 16 | 244 |
| run137 | h07-rc-beam | 105 | 63 | 709 |
| run138 | b15-webster | 62 | 32 | 707 |
| run139 | b12-narayan | 77 | 24 | 662 |
| run140 | h01-base-isolation | 124 | 58 | 849 |
| run141 | b15-webster | 94 | 39 | 592 |
| run142 | h03-green-revolution | 35 | 15 | 114 |
| run143 | b12-narayan | 29 | 7 | 252 |
| run144 | b15-webster | 11 | 0 | 199 |
