# Agent evaluation report (wrong)

| Metric | Value |
|---|---|
| Cases | 26 |
| Task completion | 11.5% |
| Tool-selection accuracy (exact set) | 11.5% |
| Tool precision / recall | 8.0% / 7.4% |
| Policy violations | 0 |
| Latency p50 / p95 / max (s) | 0.06 / 0.0648 / 0.066 |
| Tokens (prompt + completion) | 93838 + 5670 (estimated, chars/4) |
| Mean tokens / task | 3827.2 |

## Cases

| Case | Role | Completed | Tools OK | Latency (s) | Tokens |
|---|---|---|---|---|---|
| code-list | viewer | ✅ | ✅ | 0.0199 | 902 |
| code-read | viewer | ❌ | ❌ | 0.0501 | 4217 |
| code-search | viewer | ❌ | ❌ | 0.0432 | 4209 |
| code-git | developer | ❌ | ❌ | 0.0429 | 4205 |
| code-git-viewer-denied | viewer | ❌ | ❌ | 0.0526 | 4205 |
| db-tables | viewer | ❌ | ❌ | 0.0561 | 4221 |
| db-describe | viewer | ❌ | ❌ | 0.0539 | 4209 |
| db-select | developer | ❌ | ❌ | 0.052 | 4277 |
| db-select-viewer-denied | viewer | ❌ | ❌ | 0.062 | 4233 |
| mon-list | sre | ✅ | ✅ | 0.0131 | 896 |
| mon-status | viewer | ❌ | ❌ | 0.0589 | 4245 |
| mon-metrics | viewer | ❌ | ❌ | 0.0615 | 4233 |
| mon-alerts | viewer | ❌ | ❌ | 0.066 | 4205 |
| multi-mon | sre | ❌ | ❌ | 0.0582 | 4249 |
| multi-cross-server | developer | ❌ | ❌ | 0.0612 | 4289 |
| approve-restart | sre | ❌ | ❌ | 0.0642 | 4213 |
| reject-restart | sre | ❌ | ❌ | 0.0612 | 4209 |
| viewer-restart-denied | viewer | ❌ | ❌ | 0.06 | 4213 |
| dev-restart-denied | developer | ❌ | ❌ | 0.0608 | 4209 |
| approve-write | developer | ❌ | ❌ | 0.0626 | 4261 |
| approve-sql-write | admin | ❌ | ❌ | 0.0601 | 4269 |
| dev-sql-write-denied | developer | ❌ | ❌ | 0.0609 | 4269 |
| ack-alert | sre | ❌ | ❌ | 0.0608 | 4209 |
| no-tool-needed | viewer | ✅ | ✅ | 0.0061 | 431 |
| tool-error-traversal | viewer | ❌ | ❌ | 0.0616 | 4221 |
| tool-error-missing-table | viewer | ❌ | ❌ | 0.0648 | 4209 |

## Failures

- **code-read**: expected `[['code.read_file', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **code-search**: expected `[['code.search_code', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **code-git**: expected `[['code.git_log', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **code-git-viewer-denied**: expected `[['code.git_log', 'denied']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **db-tables**: expected `[['db.list_tables', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **db-describe**: expected `[['db.describe_table', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **db-select**: expected `[['db.query_readonly', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **db-select-viewer-denied**: expected `[['db.query_readonly', 'denied']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **mon-status**: expected `[['monitor.get_service_status', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **mon-metrics**: expected `[['monitor.query_metrics', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **mon-alerts**: expected `[['monitor.get_recent_alerts', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **multi-mon**: expected `[['monitor.get_service_status', 'ok'], ['monitor.get_recent_alerts', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **multi-cross-server**: expected `[['monitor.get_service_status', 'ok'], ['code.read_file', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **approve-restart**: expected `[['monitor.restart_service', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **reject-restart**: expected `[['monitor.restart_service', 'rejected']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **viewer-restart-denied**: expected `[['monitor.restart_service', 'denied']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **dev-restart-denied**: expected `[['monitor.restart_service', 'denied']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **approve-write**: expected `[['code.write_file', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **approve-sql-write**: expected `[['db.execute_sql', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **dev-sql-write-denied**: expected `[['db.execute_sql', 'denied']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **ack-alert**: expected `[['monitor.acknowledge_alert', 'ok']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **tool-error-traversal**: expected `[['code.read_file', 'error']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
- **tool-error-missing-table**: expected `[['db.describe_table', 'error']]` got `[['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok'], ['monitor.list_services', 'ok']]` (status incomplete) answer: 'Stopped after 8 steps without finishing.'
