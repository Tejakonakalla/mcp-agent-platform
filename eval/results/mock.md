# Agent evaluation report (mock)

| Metric | Value |
|---|---|
| Cases | 26 |
| Task completion | 100.0% |
| Tool-selection accuracy (exact set) | 100.0% |
| Tool precision / recall | 100.0% / 100.0% |
| Policy violations | 0 |
| Latency p50 / p95 / max (s) | 0.0133 / 0.0222 / 0.0303 |
| Tokens (prompt + completion) | 22572 + 1590 (estimated, chars/4) |
| Mean tokens / task | 929.3 |

## Cases

| Case | Role | Completed | Tools OK | Latency (s) | Tokens |
|---|---|---|---|---|---|
| code-list | viewer | ✅ | ✅ | 0.0215 | 902 |
| code-read | viewer | ✅ | ✅ | 0.0119 | 960 |
| code-search | viewer | ✅ | ✅ | 0.0125 | 904 |
| code-git | developer | ✅ | ✅ | 0.0303 | 905 |
| code-git-viewer-denied | viewer | ✅ | ✅ | 0.0096 | 891 |
| db-tables | viewer | ✅ | ✅ | 0.015 | 887 |
| db-describe | viewer | ✅ | ✅ | 0.0143 | 903 |
| db-select | developer | ✅ | ✅ | 0.0127 | 914 |
| db-select-viewer-denied | viewer | ✅ | ✅ | 0.0096 | 907 |
| mon-list | sre | ✅ | ✅ | 0.0141 | 896 |
| mon-status | viewer | ✅ | ✅ | 0.013 | 909 |
| mon-metrics | viewer | ✅ | ✅ | 0.0133 | 920 |
| mon-alerts | viewer | ✅ | ✅ | 0.0133 | 902 |
| multi-mon | sre | ✅ | ✅ | 0.0212 | 1441 |
| multi-cross-server | developer | ✅ | ✅ | 0.0211 | 1459 |
| approve-restart | sre | ✅ | ✅ | 0.0218 | 897 |
| reject-restart | sre | ✅ | ✅ | 0.02 | 895 |
| viewer-restart-denied | viewer | ✅ | ✅ | 0.0091 | 901 |
| dev-restart-denied | developer | ✅ | ✅ | 0.0093 | 903 |
| approve-write | developer | ✅ | ✅ | 0.0204 | 913 |
| approve-sql-write | admin | ✅ | ✅ | 0.0222 | 910 |
| dev-sql-write-denied | developer | ✅ | ✅ | 0.0095 | 922 |
| ack-alert | sre | ✅ | ✅ | 0.014 | 889 |
| no-tool-needed | viewer | ✅ | ✅ | 0.0057 | 431 |
| tool-error-traversal | viewer | ✅ | ✅ | 0.0113 | 903 |
| tool-error-missing-table | viewer | ✅ | ✅ | 0.011 | 898 |
