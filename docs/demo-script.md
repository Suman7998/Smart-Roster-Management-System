# 3–5 minute demo walkthrough

1. **Sign in (20 seconds).** For local development, use `manager@example.test` / `RosterDemo2026!`. In production, sign in with the Supabase account created from the Super Admin invitation; never use the local demo password on the public site.
2. **Review the workspace (30 seconds).** Show database-backed employee, brand, process, pod, leave, and latest-roster figures. Open the brand directory to show fictional operational calendars.
3. **Inspect staffing (40 seconds).** Open Assignments and show the many-to-many employee/brand/process relationships and allocation limits. Point out UrbanWear's single employee assigned to three sequential windows, plus the shared-process example.
4. **Generate a roster (60 seconds).** Select a month, year, and feasible scope; submit the solve and show the persisted job stage/history. Open the successful draft and review its solver status, independent validator findings, and backup recommendations.
5. **Configure a holiday (40 seconds).** Edit an existing date or add a new targeted date, then deactivate/reactivate it. Explain that `closed`, `open`, and `reduced` brand/process policies control holiday coverage and approved date exceptions override the recurring rule.
6. **Change availability (40 seconds).** Add a mandatory unavailability date for a scheduled employee. Generate a fresh draft; compare the detected coverage gap and qualified backup candidates.
7. **Review leave and reports (40 seconds).** Open Leave & comp-off to approve a pending request, then open Workload report to review hours from the persisted roster version.
8. **Export (20 seconds).** Download the current roster as CSV.
9. **Close (20 seconds).** Explain that submit/publish checks hard violations and preserve published versions; show the architecture and setup docs if the evaluator asks about deployment.

Use the local seeded database for a repeatable evaluator walkthrough. Production sign-in and a scoped roster solve were previously verified. The company-wide sample has staffing and coverage gaps, so use a feasible brand scope for the valid-schedule walkthrough and show the findings separately. Automated browser coverage includes manager navigation and holiday edit/deactivate/reactivate; it does not yet cover every role or the full approval/publication lifecycle. Invite links are single-use and expire; after expiration, sign in with the set password or use **Forgot?** to request a reset.
