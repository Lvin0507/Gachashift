Real log excerpts the tests read, trimmed to the lines the parsers use. Account ids and
other personal details are removed. When a report looks wrong, add the day's log here and
a test for what the report should have said, then fix the parser until the test passes.

| File | Tool | What happened that day |
|---|---|---|
| `bettergi_2026-11-13.log` | BetterGI | 4/4 commissions, reward claimed |
| `bettergi_2026-11-14.log` | BetterGI | 3/4 (one commission has no route), reward not claimed |
| `bettergi_2026-11-15.log` | BetterGI | 3/4 (one commission has no route), reward not claimed |
| `bettergi_2026-11-27.log` | BetterGI 0.67, commission script 1.0.5 | no progress line, only the list of commissions: 4/4, reward claimed |
| `bettergi_2026-11-27_mondstadt.log` | BetterGI 0.67 | a misread commission skipped (3/4); game closed during the first domain |
| `bettergi_2026-11-27_domain.log` | BetterGI 0.67 | a domain started by hand, cancelled after one reward |
| `bettergi_2026-11-27_focus.log` | BetterGI 0.67 | crosses midnight; paused a minute with another window in front, the domain given up |
| `bettergi_2026-11-28_six_rewards.log` | BetterGI 0.67 | domains set to 6 rewards, resin for one: 1/6 |
| `bettergi_2026-11-28_no_domain.log` | BetterGI 0.67, newer commission script | domains on with none chosen (skipped); 2/4 commissions with the newer failure wording |
| `bettergi_2026-12-01_letter.log` | BetterGI 0.66 | a second run: the last commission "failed" though it was done, and Katheryne gave the reward (4/4) |
| `bettergi_2026-12-02_resin.log` | BetterGI 0.66 | condensed resin crafted, then the domain set for 6 original-resin rewards stopped at 1/6; 2/4 commissions |
| `bettergi_2026-12-23_unsupported.log` | BetterGI 0.67, commission script 1.0.5 | the fourth commission (冒险家测验·起飞方式, read as "冒险家测验·") listed as 未支持 and never started: 3/4, reward not claimed |
| `maaend_2026-12-13.log` | MaaEnd 3.6 | two deliveries on foot arrived, the third was for a recipient only ziplines lead to (裴令容): 2/3 |
| `maaend_2026-12-22.log` | MaaEnd 3.6 | hand-in fine, then a job for 裴令容 was taken and not delivered: 0/3 |
| `maaend_2026-12-23.log` | MaaEnd 3.6 | that job still in the mission list: the hand-in task (twice in the config) and the job-taking task all failed |
| `onedragon_2026-11-15.log` | OneDragon | 8 apps done; the log file was new that morning |
| `onedragon_2026-11-27.log` | OneDragon | 7 apps done, 活跃度奖励 failed; the log file was new that morning and the stall check hid it |
| `okww_2026-11-13.log` | ok-ww | Weekly garden already at the cap |
| `okww_daily_2026-12-04.log` | ok-ww 3.8.19 | DailyTask started by hand with 140 activity points already: daily rewards, mail and the Pioneer Podcast claimed, garden check turned off |
| `m7_2026-12-02.log` | March7th Assistant | 3 rounds of Calyx, Divergent Universe on difficulty 4 to 18000/18000, Memory of Chaos floor 10 failed (no team set), daily training 500/500 |
