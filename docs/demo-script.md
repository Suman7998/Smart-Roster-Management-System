# 3–5 minute demo walkthrough

1. **Sign in (20 seconds).** For local development, use `manager@example.test` / `RosterDemo2026!`. Explain that hosted sign-in uses Supabase Auth once credentials are configured.
2. **Review the workspace (30 seconds).** Show database-backed employee, brand, process, pod, leave, and latest-roster figures. Open the brand directory to show fictional operational calendars.
3. **Inspect staffing (40 seconds).** Open Assignments and show the many-to-many employee/brand/process relationships and allocation limits. Point out UrbanWear's single employee assigned to three sequential windows, plus the shared-process example.
4. **Generate a roster (60 seconds).** Select a month and year, generate, and explain the solver status. Review the independent validator's coverage findings and recommendations.
5. **Change availability (40 seconds).** Add a mandatory unavailability date for a scheduled employee. Generate a fresh draft; compare the detected coverage gap and qualified back-up candidates.
6. **Review leave and reports (40 seconds).** Open Leave & comp-off to approve a pending request, then open Workload report to review hours from the persisted roster version.
7. **Export (20 seconds).** Download the current roster as CSV.
8. **Close (20 seconds).** Explain that submit/publish checks hard violations and preserve published versions; show the architecture and setup docs if the evaluator asks about deployment.

This walkthrough covers implemented flows only. Roster comparison UI, complete role-specific E2E, all export formats, and live hosting remain pending.
