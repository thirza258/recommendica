---
description: Report Recommendica platform health, visible projects and implementation gaps
---

Use the Recommendica MCP tools to produce a concise status report:

1. Call `recommendica_platform_health`. Report database, private storage,
   queued/running/failed jobs, provider availability, background mode,
   embedding provider and notebook policy.
2. Call `list_projects`. For each project report id, title, status and role.
3. Call `list_notifications` (unread first) if the token is configured.
4. Read `recommendica://docs/status` and list the largest remaining gaps.
5. Recommend one next action. Do not claim a feature works merely because it is
   documented; verify with the tools or the status resource.